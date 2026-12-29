#!/usr/bin/env python3
"""Take the pictures out of old Claude Code chats. The words, the code and the order of messages stay.

    python3 shrink_chats.py                    only counts, changes nothing
    python3 shrink_chats.py --days 30          the same for chats nobody touched for 30 days
    python3 shrink_chats.py --write            replaces the pictures; they cannot be brought back

Every picture in a chat becomes the line "[picture removed]". A chat that was changed within --days is left alone,
and so is a chat that is open right now. Links to files are not followed.
Old chats on disk do not slow Claude down. This only frees space.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

NOTE = {"type": "text", "text": "[picture removed]"}
TEMP = ".shrink-chats-"


def without_pictures(node):
    """(the same node with pictures replaced, how many were there)."""
    if isinstance(node, list):
        parts = [without_pictures(x) for x in node]
        return [p for p, _ in parts], sum(n for _, n in parts)
    if not isinstance(node, dict):
        return node, 0
    source = node.get("source")
    if node.get("type") == "image" and isinstance(source, dict) and source.get("type") == "base64":
        return dict(NOTE), 1
    file = node.get("file")
    if node.get("type") == "image" and isinstance(file, dict) and file.get("base64"):
        return {**node, "file": {**file, "base64": ""}}, 1
    parts = {k: without_pictures(v) for k, v in node.items()}
    return {k: p for k, (p, _) in parts.items()}, sum(n for _, n in parts.values())


def lines_of(chat: Path):
    """(the line to keep, pictures taken out of it). A line that is not JSON goes through as it is."""
    with chat.open("rb") as file:
        for raw in file:
            if b'"image"' not in raw or b"base64" not in raw:
                yield raw, 0
                continue
            try:
                clean, n = without_pictures(json.loads(raw))
                # An emoji cut in half is legal in a chat and not in UTF-8: it goes back as the \uXXXX it was.
                line = json.dumps(clean, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "backslashreplace") + b"\n" if n else raw
            except (ValueError, RecursionError):
                line, n = raw, 0
            yield line, n


def rewrite(chat: Path, before: os.stat_result) -> bool:
    """Writes the new chat next to the old one and swaps them when it is complete and the old one has not changed."""
    handle, name = tempfile.mkstemp(dir=chat.parent, prefix=TEMP)
    temp = Path(name)
    try:
        with open(handle, "wb") as out:
            for line, _ in lines_of(chat):
                out.write(line)
            out.flush()
            os.fsync(out.fileno())
        now = chat.stat()
        if (now.st_size, now.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            return False
        os.chmod(temp, stat.S_IMODE(before.st_mode))
        os.utime(temp, ns=(before.st_atime_ns, before.st_mtime_ns))
        os.replace(temp, chat)
        return True
    finally:
        temp.unlink(missing_ok=True)


def shrink(chat: Path, write: bool) -> tuple[int, int, int, str]:
    """(bytes before, bytes after, pictures, why it was not changed). The date of the file stays: Claude Code deletes old chats by it."""
    size_before = 0
    try:
        before = chat.stat()
        size_before = before.st_size
        size = pictures = 0
        for line, n in lines_of(chat):
            size, pictures = size + len(line), pictures + n
        if write and pictures and not rewrite(chat, before):
            return size_before, size_before, 0, "it changed while being read"
    except OSError as error:
        return size_before, size_before, 0, error.strerror or type(error).__name__
    return size_before, size, pictures, ""


def config() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def running(pid: int) -> bool:
    if os.name != "posix":  # on Windows os.kill would signal the process, so every listed chat counts as open
        return True
    try:
        os.kill(pid, 0)  # signal 0 only asks whether the process exists
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def open_chats(sessions: Path) -> set[str]:
    """Ids of the chats Claude Code has open now. It keeps one small file for every running process."""
    found = set()
    for file in sessions.glob("*.json"):
        try:
            row = json.loads(file.read_bytes())
            if running(int(row["pid"])):
                found.add(str(row["sessionId"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return found


def chat_files(root: Path):
    """(file, its stat). Links are left out: replacing one would leave the real file as large as it was."""
    for file in sorted(root.rglob("*.jsonl")):
        try:
            info = file.lstat()
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            yield file, info


def drop_leftovers(root: Path) -> None:
    """A run that was killed can leave a half-written copy. It is ours by name and safe to delete after an hour."""
    for file in root.rglob(TEMP + "*"):
        try:
            if time.time() - file.lstat().st_mtime > 3600:
                file.unlink()
        except OSError:
            continue


def gb(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=config() / "projects")
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    every = list(chat_files(a.dir))
    if not every:
        print(f"No chats in {a.dir}")
        return 1
    if a.write:
        drop_leftovers(a.dir)
    edge = time.time() - a.days * 86400
    now_open = open_chats(config() / "sessions")
    # A chat's id is its file name; files of its helpers sit in a folder with the same name.
    is_open = [not now_open.isdisjoint(p.removesuffix(".jsonl") for p in f.relative_to(a.dir).parts) for f, _ in every]
    old = [f for (f, info), opened in zip(every, is_open) if info.st_mtime < edge and not opened]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        rows = list(pool.map(shrink, old, [a.write] * len(old), chunksize=8))
    before, after, pictures = (sum(r[i] for r in rows) for i in range(3))
    print(f"Chat files:             {len(every)}, {gb(sum(info.st_size for _, info in every))}")
    if any(is_open):
        print(f"Open now, left alone:   {sum(is_open)}")
    print(f"Untouched for {a.days:g} days:  {len(old)}, {gb(before)}")
    print(f"Pictures in them:       {pictures}")
    print(f"{'Freed' if a.write else 'Can be freed'}:           {gb(before - after)}")
    failed = Counter(r[3] for r in rows if r[3])
    for why, n in failed.items():
        print(f"Not changed:            {n} ({why})")
    if not a.write:
        print("Nothing was changed. Add --write to do it.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

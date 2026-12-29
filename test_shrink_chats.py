"""Pictures go, every word, line and date stays. Run: python3 -m pytest"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().with_name("shrink_chats.py")
sys.path.insert(0, str(TOOL.parent))
import shrink_chats as s  # noqa: E402

PNG = "iVBOR" + "A" * 5000
SHOT = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": PNG}}
READ = {"type": "user", "uuid": "2", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": [SHOT]}]},
        "toolUseResult": {"type": "image", "file": {"base64": PNG, "type": "image/png", "originalSize": 9}}}
TALK = {"type": "user", "uuid": "1", "message": {"role": "user", "content": "why is there \"image\" and base64 here?"}}
DAY = 86400


@pytest.fixture(autouse=True)
def no_real_claude(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("claude")
    (home / "sessions").mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home))
    return home


def chat(folder: Path, name: str = "a.jsonl", days: float = 40, tail: bytes = b"") -> Path:
    file = folder / "project" / name
    file.parent.mkdir(exist_ok=True)
    file.write_bytes(b"".join(json.dumps(r, ensure_ascii=False).encode() + b"\n" for r in (TALK, READ)) + tail)
    os.utime(file, (time.time() - days * DAY,) * 2)
    return file


def run(folder: Path, *args: str) -> str:
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        assert s.main(["--dir", str(folder), *args]) == 0
    return said.getvalue()


def test_it_starts_as_a_command_and_says_when_there_are_no_chats(tmp_path):
    done = subprocess.run([sys.executable, str(TOOL), "--dir", str(tmp_path)], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 1 and "No chats in" in done.stdout
    assert (s.gb(290_000_000), s.gb(15_900_000_000), s.gb(1_600_000)) == ("0.3 GB", "15.9 GB", "1.6 MB")


def test_without_write_nothing_changes(tmp_path):
    file = chat(tmp_path)
    before = file.read_bytes()
    assert "Pictures in them:       2" in run(tmp_path) and "Nothing was changed" in run(tmp_path)
    assert file.read_bytes() == before


def test_both_copies_of_a_picture_go_and_everything_else_stays(tmp_path):
    file = chat(tmp_path)
    line, date, size = file.read_bytes().splitlines()[0], file.stat().st_mtime_ns, file.stat().st_size
    assert "Freed" in run(tmp_path, "--write")
    first, second = file.read_bytes().splitlines()
    row = json.loads(second)
    assert first == line and row["message"]["content"][0] == {"type": "tool_result", "tool_use_id": "t", "content": [s.NOTE]}
    assert row["toolUseResult"] == {"type": "image", "file": {"base64": "", "type": "image/png", "originalSize": 9}} and row["uuid"] == "2"
    assert file.stat().st_mtime_ns == date and file.stat().st_size < size - 2 * len(PNG) + 100
    assert [f.name for f in file.parent.iterdir()] == ["a.jsonl"]
    assert "Pictures in them:       0" in run(tmp_path, "--write")


def test_a_fresh_chat_is_left_alone(tmp_path):
    file = chat(tmp_path, days=1)
    before = file.read_bytes()
    run(tmp_path, "--write")
    assert file.read_bytes() == before


@pytest.mark.parametrize("tail", [b'{"type":"image","base64": broken', b"\n", '{"text":"last line, no newline: é"}'.encode()])
def test_a_broken_line_goes_through_as_it_is(tmp_path, tail):
    file = chat(tmp_path, tail=tail)
    run(tmp_path, "--write")
    assert file.read_bytes().endswith(tail) and PNG.encode() not in file.read_bytes()


def test_a_chat_that_grows_meanwhile_is_not_replaced(tmp_path, monkeypatch):
    file, real = chat(tmp_path), s.lines_of

    def growing(path):
        yield from real(path)
        with path.open("ab") as f:
            f.write(b'{"new":1}\n')
    monkeypatch.setattr(s, "lines_of", growing)
    before, after, pictures, why = s.shrink(file, True)
    assert pictures == 0 and before == after and why == "it changed while being read" and PNG.encode() in file.read_bytes() and file.read_bytes().endswith(b'{"new":1}\n')
    assert len(list(file.parent.iterdir())) == 1


def test_half_an_emoji_next_to_a_picture_survives(tmp_path):
    line = '{"c":[{"type":"text","text":"cut \\ud83d"},%s]}\n' % json.dumps(SHOT)
    file = chat(tmp_path)
    file.write_bytes(line.encode())
    os.utime(file, (1, 1))
    run(tmp_path, "--write")
    assert json.loads(file.read_bytes())["c"] == [{"type": "text", "text": "cut \ud83d"}, s.NOTE]
    assert b"\\ud83d" in file.read_bytes()


def test_an_open_chat_and_its_helpers_are_left_alone(tmp_path, no_real_claude):
    mine, helper, other = chat(tmp_path, "live.jsonl"), tmp_path / "project" / "live" / "subagents" / "agent-1.jsonl", chat(tmp_path, "b.jsonl")
    helper.parent.mkdir(parents=True)
    helper.write_bytes(mine.read_bytes())
    os.utime(helper, (1, 1))
    (no_real_claude / "sessions" / "1.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": "live"}))
    (no_real_claude / "sessions" / "2.json").write_text("half written")
    assert "Open now, left alone:   2" in run(tmp_path, "--write", "--days", "0")
    assert PNG.encode() in mine.read_bytes() and PNG.encode() in helper.read_bytes() and PNG.encode() not in other.read_bytes()


def test_a_chat_of_a_finished_process_is_cleaned(tmp_path, no_real_claude):
    file = chat(tmp_path, "gone.jsonl")
    done = subprocess.Popen([sys.executable, "-c", ""])
    done.wait()
    (no_real_claude / "sessions" / "1.json").write_text(json.dumps({"pid": done.pid, "sessionId": "gone"}))
    run(tmp_path, "--write")
    assert PNG.encode() not in file.read_bytes()


def test_links_are_not_touched(tmp_path):
    elsewhere, inside = tmp_path / "elsewhere", tmp_path / "inside"
    elsewhere.mkdir()
    inside.mkdir()
    real = chat(elsewhere)
    chat(inside)
    (inside / "project" / "link.jsonl").symlink_to(real)
    (inside / "project" / "broken.jsonl").symlink_to(tmp_path / "nowhere")
    run(inside, "--write")
    assert (inside / "project" / "link.jsonl").is_symlink() and PNG.encode() in real.read_bytes()


def test_a_failed_write_keeps_the_chat_and_goes_on(tmp_path, monkeypatch):
    file = chat(tmp_path)
    before = file.read_bytes()

    def full(_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(s.os, "fsync", full)
    size, after, pictures, why = s.shrink(file, True)
    assert (size, after, pictures, why) == (len(before), len(before), 0, "No space left on device")
    assert file.read_bytes() == before and [f.name for f in file.parent.iterdir()] == ["a.jsonl"]


def test_a_folder_that_cannot_be_written_does_not_stop_the_rest(tmp_path):
    locked, free = chat(tmp_path, "a.jsonl"), tmp_path / "other"
    free.mkdir()
    free = chat(free)
    os.chmod(locked.parent, 0o555)
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            assert s.main(["--dir", str(tmp_path), "--write"]) == 1
    finally:
        os.chmod(locked.parent, 0o755)
    assert "Not changed:            1 (Permission denied)" in said.getvalue() and PNG.encode() not in free.read_bytes()


def test_the_mode_of_the_file_stays_and_a_chat_without_pictures_is_not_rewritten(tmp_path):
    file, plain = chat(tmp_path), tmp_path / "project" / "plain.jsonl"
    os.chmod(file, 0o640)
    plain.write_bytes(json.dumps(TALK).encode() + b"\n")
    os.utime(plain, (1, 1))
    inode = plain.stat().st_ino
    run(tmp_path, "--write")
    assert file.stat().st_mode & 0o777 == 0o640 and plain.stat().st_ino == inode


def test_an_old_leftover_of_a_killed_run_is_removed(tmp_path):
    file = chat(tmp_path)
    old, new = file.parent / (s.TEMP + "old"), file.parent / (s.TEMP + "new")
    old.write_bytes(b"half")
    new.write_bytes(b"half")
    os.utime(old, (1, 1))
    run(tmp_path, "--write")
    assert not old.exists() and new.exists()

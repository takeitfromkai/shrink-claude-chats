# shrink-claude-chats

Claude Code saves every screenshot it opens inside the chat file, often two or three times. This script takes the pictures out of old chats. Your words, the code and the order of messages stay.

It frees disk space. It does not make Claude any faster.

**The pictures cannot be brought back.** Count first, copy your chats, then write.

## Use it

You need Python 3.9 or newer. Tested on a Mac. Windows and Linux are not tested.

```bash
git clone https://github.com/takeitfromkai/shrink-claude-chats
cd shrink-claude-chats
```

**1. Count.** This changes nothing:

```bash
python3 shrink_chats.py
```

**2. Copy your chats**, to another drive if this one is nearly full. `-p` keeps the dates, and Claude Code uses the date to decide when to delete a chat:

```bash
cp -Rp ~/.claude/projects ~/claude-chats-backup
```

**3. Remove the pictures.** Closing Claude Code first is safest:

```bash
python3 shrink_chats.py --write
```

The space is only free once you delete the copy. Open a few old chats first and check they are fine.

## Not much to free?

By default the script touches only chats that nobody has changed for 14 days. Lower it to reach newer ones:

```bash
python3 shrink_chats.py --days 3
```

On my folder of 21.5 GB, 14 days would free 0.3 GB and 3 days would free 10.1 GB. Most of my pictures were in recent chats. Keep the same `--days` when you add `--write`.

## What happens to a chat

Each picture becomes the line `[picture removed]`. You can still resume the chat. Claude remembers what it wrote about a picture, but it cannot look at it again.

## What it leaves alone

- Chats changed within `--days`.
- Chats that are open right now, going by the list Claude Code keeps in `~/.claude/sessions`.
- Links to files.
- Lines it cannot read as JSON. They are copied as they are.
- A chat it cannot rewrite (full disk, no permission). That chat stays as it was and the run says so.

The new file is written next to the old one and swapped in only when it is complete, with the same date and permissions.

## Limits

The chat format belongs to Claude Code and can change with any release. I checked a cleaned chat with Claude Code 2.1.358: it resumed and answered. If your version is much newer, try it first on a separate test copy, not on your backup:

```bash
cp -Rp ~/.claude/projects ~/claude-chats-test
python3 shrink_chats.py --dir ~/claude-chats-test --write
```

Tests: `python3 -m pytest` (needs pytest).

## Licence

MIT

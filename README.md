![Shrink Claude Code chats. Removing embedded images from copies of 60 chats took them from 638 MB to 290 MB.](assets/chats.png)

Claude Code saved most of my screenshots twice, some three times. [This Python script](shrink_chats.py) removes embedded images from old chats and keeps the text, code and message order. It frees disk space. It won't speed up Claude.

![A read-only run on five fictional chats. Four are old enough to clean. No files changed.](assets/count.gif)

**Images are gone for good unless you keep a backup.** Claude can still read its descriptions, but it can't see the pictures again.

## Count first

Python 3.9+ on macOS. No packages to install. The script runs offline. I haven't tested Windows or Linux.

```bash
git clone https://github.com/takeitfromkai/shrink-claude-chats
cd shrink-claude-chats
python3 shrink_chats.py
```

This only counts. The default skips chats changed in the last 14 days. Claude Code normally deletes chats after 30 days unless you change `cleanupPeriodDays`.

**Small estimate?** Try `python3 shrink_chats.py --days 3`. On a separate count of my 21.5 GB folder, the estimate rose from 0.3 GB at 14 days to 10.1 GB at 3 days. If you choose a different cutoff, use it again with `--write`.

## Back up your chats

Close Claude Code first. Choose **one** new destination, preferably on another drive if space is tight. The `-p` preserves dates, which Claude Code uses for cleanup.

```bash
cp -Rp ~/.claude/projects ~/claude-chats-backup
# Or replace MyDrive with the name of your other drive:
cp -Rp ~/.claude/projects "/Volumes/MyDrive/claude-chats-backup"
```

## Remove images

Check the backup before running this. The command below uses the 14-day cutoff.

```bash
python3 shrink_chats.py --write
```

Reopen a few old chats. A backup on the same disk still takes up space until you move or delete it.

**Restore one chat** by copying its `.jsonl` file back to the same relative path. This overwrites any messages added since the backup.

## What changes

- Image blocks become `[picture removed]`. For image files in tool results, the script clears the embedded base64 data.
- It skips recent chats, open sessions listed in `~/.claude/sessions` and linked files. Unreadable JSON lines pass through untouched.
- It writes a temporary file beside the original, preserves dates and permissions, then swaps it in. If the file changes during the check or a write fails, the original stays in place and the script reports it.

## What I checked

On copies of 60 chats, I compared 72,833 lines and found no changes outside the images. In a separate check on 120 copies with Claude Code 2.1.358, only images changed. I resumed one cleaned chat and got a reply.

The format can change. With a newer version, try a separate test copy first. Keep your backup intact.

```bash
cp -Rp ~/.claude/projects ~/claude-chats-test
python3 shrink_chats.py --dir ~/claude-chats-test --days 3 --write
```

Tests require pytest. Run `python3 -m pytest`. · [MIT](LICENSE)

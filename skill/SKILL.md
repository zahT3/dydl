---
name: douyin-dl
metadata:
  version: "1.2.0"
  requires:
    bins: ["dydl"]
description: >-
  Download Douyin (抖音) videos from a share link: watermark-free original MP4, plus image posts,
  cover and original audio. Triggers: 抖音链接、v.douyin.com、复制打开抖音、【某某的作品】、
  下载抖音视频、去水印、存素材、douyin download、douyin video、dydl. Handles multi-resolver
  fallback (bugpk → xingzhige → recursive JSON harvest), quality caps, ffprobe validation and a
  dedupe index. Use it whenever the user posts a Douyin link and wants the video saved; do not
  switch to yt-dlp (Douyin's web detail API needs an a_bogus signature and yt-dlp fails with
  "Fresh cookies are needed") and do not open the video page in a browser.
---

# Douyin downloader (dydl)

One command turns a Douyin share link into a watermark-free MP4. **When the user pastes a share
blob, run it — do not ask which video they mean.**

## 30-second start

```bash
# Most common: paste the whole share blob, the URL is extracted for you
dydl "把这个1.79 复制打开抖音，看看【栗学剪辑的作品】粗剪一下 https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11"

# Short link / long link / bare id all work
dydl "https://v.douyin.com/qZtfMugyXRQ/"
dydl "https://www.douyin.com/video/7685338828194882789"
dydl 7685338828194882789
```

stdout is **only** the final absolute path; stderr carries progress. So:

```bash
out="$(dydl "$LINK")" && echo "saved: $out" && open -R "$out"
```

Install if the command is missing:

```bash
pipx install git+https://github.com/zahT3/dydl    # or
uv tool install git+https://github.com/zahT3/dydl
```

## Options

| Option | Meaning |
|---|---|
| `-o, --out DIR` | Output directory (default `./downloads`) |
| `-n, --name NAME` | Custom filename without extension |
| `-q, --quality` | Quality cap: `best` (default) / `1080` / `720` / `540` |
| `--json` | Metadata JSON on stdout (author, title, likes, duration, streams) |
| `--dry-run` | Resolve only, list candidate streams, download nothing |
| `--cover` / `--music` | Also download cover image / original audio MP3 |
| `--overwrite` | Re-download even if the index already has it |
| `--list` | List previous downloads (combine with `-o`) |
| `--api bugpk,xingzhige` | Pin the resolver(s) |
| `--lang auto\|en\|zh` | Output language (default `auto`, follows the locale) |
| `--retries N` | Download retries (default 3) |
| `-v` | Verbose resolution details |

Exit codes: `0` success · `1` resolve failure · `2` download failure · `3` bad arguments.
**Branch on the exit code, do not parse the text.**

## Decision table

| User wants | Command |
|---|---|
| Download this video | `dydl "$LINK"` |
| Smaller file / specific quality | `dydl "$LINK" -q 720` |
| Batch into a fixed folder | `dydl "$LINK" -o ~/Movies/clips` |
| Only cover / only the audio | `dydl "$LINK" --cover --music -q 540` |
| Metadata, no file | `dydl "$LINK" --json` or `--dry-run` |
| Check what was downloaded before | `dydl --list -o ~/Movies/clips` |
| Re-download (rotated URL, broken file) | add `--overwrite` |

Batch loop:

```bash
for u in "https://v.douyin.com/aaa/" "https://v.douyin.com/bbb/"; do
  dydl "$u" -o ~/Movies/clips || echo "FAILED: $u" >&2
done
```

## How it works (for debugging)

```
share text → extract URL → follow 302 for aweme_id
           → resolvers bugpk → xingzhige → (fallback: recursive scan for douyinvod/*.mp4)
           → rank: quality label → resolution → CDN br= bitrate → size
           → stream with Referer to .part → ffprobe validate → rename → index
```

Constraints that matter if you touch the code:

- Resolver `bit_rate` is sometimes the file **size** in bytes (observed); rank with the `quality`
  label plus the CDN `br=` parameter (kbps). `original` wins; `backup/fallback/ury` lose 5000.
- CDN play URLs are signed and expire in **1–2 hours**. A failed download must re-resolve, not
  just report an error.
- HTTP 200 does not mean a valid file (captcha pages are 200). `ffprobe` must show a video stream
  with duration > 0.
- Downloads need `Referer: https://www.douyin.com/` and a mobile UA, otherwise the CDN returns 403.
- Filenames are `author_title_aweme_id.mp4`, sanitised, capped at 120 chars.

## When it fails

| Symptom | Cause | Action |
|---|---|---|
| exit 1, `resolve failure: bugpk…; xingzhige…` | both free resolvers down / rate-limited | retry later; `--api xingzhige` to switch |
| exit 2, every candidate rejected | work deleted, private, or app-only | tell the user it is unavailable; stop retrying |
| `424` / `403` on one candidate | expired signature / edge block | handled: next candidate, then re-resolve |
| 0-byte or HTML file | captcha page with status 200 | handled by validation; re-run if all fail |
| image post | no video stream, images present | images are downloaded into a folder automatically |

## Boundaries

- Private / friends-only / deleted works expose no play URL: exit code `1`. Not a bug.
- Live streams and replays are out of scope.
- Scraping the Douyin web page (yt-dlp, Playwright) is verified not to work on these machines:
  slider captcha plus an empty `_ROUTER_DATA` shell. Do not spend time on that path.
- Use it for the user's own material; downloads are public works' original streams.

## Verified

```text
2026-12-11  v.douyin.com/qZtfMugyXRQ  → 1620×1080 30fps h264 14.03s 1.78MB ✅
2026-12-11  v.douyin.com/aAQgycBvBp0  → main stream 424, auto-fallback 576p 94.02s 4.97MB ✅
2026-12-11  --list / --dry-run / -q 720,540 / bad input exit 3 ✅
```

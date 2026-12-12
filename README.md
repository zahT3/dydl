# dydl

[English](README.md) · [简体中文](README.zh-CN.md)

**A share link in, a watermark-free original MP4 out.**

[![CI](https://github.com/zahT3/dydl/actions/workflows/ci.yml/badge.svg)](https://github.com/zahT3/dydl/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%20%E2%80%933.13-blue.svg)](pyproject.toml)
[![Release](https://img.shields.io/github/v/release/zahT3/dydl)](https://github.com/zahT3/dydl/releases)

`dydl` turns a Douyin (抖音) share link into a watermark-free MP4. Paste the whole
share blob — links, Chinese copy, emoji, trailing junk — and it extracts the URL, resolves
the video, picks the best stream and downloads it. Short links, long links and bare
19-digit `aweme_id`s all work.

```console
$ dydl "把这个1.79 复制打开抖音，看看【栗学剪辑的作品】粗剪一下 https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11"
📌 aweme_id: 7685338828194882789
📝 栗学剪辑  粗剪一下 #剪辑 #卡点 #剪映 #抖加小助手 #热门
⏱  14.03s   源: bugpk
⬇ 下载 ?p [bugpk:main]
✅ 完成  /Users/you/downloads/栗学剪辑_粗剪一下_7685338828194882789.mp4
   1620x1080 @ 30/1fps  h264  14.03s  1.78MB
```

stdout carries **only** the final absolute path (or `--json` metadata); progress goes to stderr.

## Why another downloader

| Approach | Result |
|---|---|
| `yt-dlp <douyin-url>` | ❌ `ERROR: Fresh cookies (not necessarily logged in)` — the web detail API wants an `a_bogus` signature |
| Playwright / Selenium on the video page | ❌ Slider captcha; the SSR `_ROUTER_DATA` is an empty shell and the client never fires the detail request |
| Scraping `play_addr.uri` from the `iesdouyin` share page | ❌ Stopped rendering in 2026-08 (shell page + `captcha`/`slardar` markers only) |
| **Third-party resolver + direct CDN link (this project)** | ✅ No login, no signature, no browser |

Douyin's web APIs are behind a signature wall, but public resolvers still expose CDN play
URLs. `dydl` fetches one, downloads with the right `Referer`, and validates the file with
`ffprobe` so you never end up with a 200-OK HTML error page saved as `.mp4`.

## Install

```bash
pipx install git+https://github.com/zahT3/dydl     # recommended: isolated env + global command
uv tool install git+https://github.com/zahT3/dydl  # or uv
pip install git+https://github.com/zahT3/dydl      # or pip
```

Requirements: Python ≥ 3.9 and `requests`. `ffprobe` (from ffmpeg) adds file validation and
media info; the tool still works without it.

Run from source, no install:

```bash
git clone https://github.com/zahT3/dydl && cd dydl
python3 src/dydl/cli.py "https://v.douyin.com/qZtfMugyXRQ/"
```

## Usage

```bash
# Share text / short link / long link / bare id
dydl "把这段分享文本整段粘进来 https://v.douyin.com/qZtfMugyXRQ/"
dydl "https://www.douyin.com/video/7685338828194882789"
dydl 7685338828194882789

# Choose the output directory or filename
dydl "$LINK" -o ~/Movies/clips
dydl "$LINK" -n "beat-cut-01"

# Cap the quality
dydl "$LINK" -q 720

# Resolve only: show candidate streams, download nothing
dydl "$LINK" --dry-run

# Also grab the cover and the original audio
dydl "$LINK" --cover --music

# Machine-readable metadata
dydl "$LINK" --json

# History and de-duplication
dydl --list
dydl --list -o ~/Movies/clips
```

Pipe-friendly:

```bash
path="$(dydl "$LINK")" && open -R "$path"
```

### Options

| Option | Description |
|---|---|
| `-o, --out DIR` | Output directory (default `./downloads`) |
| `-n, --name NAME` | Custom filename without extension |
| `-q, --quality` | Quality cap: `best` (default), `1080`, `720`, `540` |
| `--api` | Restrict resolvers: `bugpk,xingzhige` |
| `--json` | Print metadata JSON to stdout |
| `--dry-run` | Resolve only, print candidate streams |
| `--cover` / `--music` | Also download cover image / original audio (MP3) |
| `--overwrite` | Re-download even if already in the index |
| `--no-index` | Do not write the download index |
| `--list` | List previous downloads from the index |
| `--retries N` | Download retries (default 3) |
| `--lang` | Output language: `auto` (default), `en`, `zh` |
| `-v, --verbose` | Verbose resolution details |
| `-V, --version` | Print version |

Exit codes: `0` success · `1` resolve failure · `2` download failure · `3` bad arguments.

### Language

Docs: English is the default; [`README.zh-CN.md`](README.zh-CN.md) is the full Chinese mirror.
CLI: `--lang` defaults to `auto`, which follows `DYDK_LANG` → `LC_ALL` → `LANG` (a `zh*` locale
gives Chinese, everything else English). Force it with `--lang en` / `--lang zh`.

## How it works

```
share text ──► extract URL ──► follow 302 for aweme_id
           ──► resolvers: bugpk → xingzhige → recursive JSON fallback
           ──► rank streams: quality label → resolution → CDN br= bitrate → size
           ──► stream to .part with Referer ──► ffprobe validate ──► rename ──► index
```

Deliberate design choices:

- **Resolver fallback.** If `bugpk` fails, `xingzhige` is tried; if both change shape, a
  generic recursive walker harvests every `douyinvod/*.mp4` URL from any JSON response.
- **No single-field trust.** Resolver `bit_rate` is frequently `size` in disguise (observed
  in production), so streams are ranked by quality label → resolution → the CDN's own `br=`
  parameter → size. `original` wins; `backup/fallback/ury` streams are de-prioritised.
- **Validate after download.** HTTP 200 ≠ valid file (captcha pages are 200 too), so
  `ffprobe` must report a video stream and duration > 0; otherwise the next candidate is
  tried, and the URL is re-resolved when all candidates fail (CDN signatures expire in 1–2 h).
- **Filenames.** `author_title_aweme_id.mp4`, with hashtags, emoji and `/\:*?"<>|` stripped,
  truncated to 120 chars.
- **Image posts.** When a work has images instead of a video stream, they are downloaded into
  a folder named after the work.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the module map and failure taxonomy.

## Agent skill

[`skill/SKILL.md`](skill/SKILL.md) (English) and [`skill/SKILL.zh-CN.md`](skill/SKILL.zh-CN.md)
(Chinese) teach an AI agent when and how to call `dydl`. Install one into an agent's skills
directory and requests like "download this Douyin link" work automatically:

```bash
# Claude Code
mkdir -p ~/.claude/skills/douyin-dl && cp skill/SKILL.md ~/.claude/skills/douyin-dl/
# Codex CLI
mkdir -p ~/.codex/skills/douyin-dl  && cp skill/SKILL.md ~/.codex/skills/douyin-dl/
# Gemini CLI
mkdir -p ~/.gemini/skills/douyin-dl && cp skill/SKILL.md ~/.gemini/skills/douyin-dl/
# Cursor
mkdir -p ~/.cursor/skills/douyin-dl && cp skill/SKILL.md ~/.cursor/skills/douyin-dl/
```

`make skill-install LANG=zh` does the same for all four directories with the Chinese skill.

## Limitations

- CDN play URLs carry a signed timestamp and expire in ~1–2 hours; the tool re-resolves when a
  download fails.
- Private, friends-only or deleted works expose no play URL — exit code `1`.
- Live streams and replays are not supported.
- Resolvers are free community endpoints; they can rate-limit or break. Retry later or switch
  with `--api`.
- Scraping the Douyin web app directly (yt-dlp / Playwright) is known not to work; don't.

## Development

```bash
make test        # unit tests (30, pure logic, offline)
make lint        # syntax check
make dev         # .venv + editable install
make install     # uv tool install --force .
make docs-check  # verify README <-> README.zh-CN.md heading parity
```

CI runs the test suite plus a CLI smoke test on Python 3.9–3.13.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Bug reports and resolver fixes are welcome.
Please report security issues privately per [`SECURITY.md`](SECURITY.md).

## License

MIT — see [`LICENSE`](LICENSE).

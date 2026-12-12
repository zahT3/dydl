# Architecture

A single-module CLI wrapped in a package, with one deliberately boring data flow:

```
input text ──► extract ──► resolve id ──► resolver chain ──► rank ──► download ──► validate ──► persist
```

Nothing runs concurrently, nothing is cached across runs except the download index, and every
failure has a defined exit code.

## Module map

| Path | Responsibility |
|---|---|
| `src/dydl/__init__.py` | `__version__` only |
| `src/dydl/i18n.py` | message catalogue (`en`/`zh`), language resolution, `t()` / `help_text()` |
| `src/dydl/cli.py` | everything else: input parsing, resolvers, ranking, download, validation, index, argparse |
| `tests/test_dydl.py` | offline unit tests for the pure functions |
| `skill/SKILL*.md` | agent-facing operating instructions |

`cli.py` is intentionally one file: the tool is small, and a single file keeps the resolver
contract and the ranking rules next to the code that uses them. If it grows past ~1200 lines,
split `resolvers.py` and `downloader.py` out.

## Stage 1 — extract the target

`find_target(text)` tries, in order: short link (`v.douyin.com/...`), long video URL
(`douyin.com/video/<id>`), share-page URL (`iesdouyin.com/share/video/<id>`), note URL, and
finally a bare 19-digit id starting with `7`. Trailing CJK punctuation is stripped. This is why
the whole share blob can be pasted unchanged.

## Stage 2 — resolve the numeric id

`resolve_to_id()` follows the short-link redirect (mobile UA first, desktop UA second) and
extracts `/video/<digits>` or `/note/<digits>` from the final URL. Long links and bare ids skip
the network entirely.

## Stage 3 — resolver chain

`PARSERS` is an ordered list of `(name, url_template, parse_fn)`. Each `parse_fn` receives raw
JSON and returns the normalised shape:

```python
{
  "item_id": str, "author": str, "title": str, "desc": str,
  "duration": float, "cover": str,
  "music": {"title": str, "author": str, "url": str},
  "type": "video" | "image", "images": [str],
  "candidates": [ {url, quality, height, width, bitrate, size, codec, source, rank} ],
  "statistics": {...}, "raw": dict,
}
```

Rules:

- every candidate is built with `cand(...)`, which normalises height, parses bitrate (including
  the `991.22kbps` form and the CDN's `br=` parameter, in kbps) and assigns a `rank`;
- if a resolver returns no candidates, `parse_generic()` walks the whole response and harvests
  every URL matching `MEDIA_RE` — this is the anti-rot layer for third-party schemas;
- resolvers are tried at most twice each with a 1.2 s backoff; errors accumulate and are reported
  together in the `1` exit path.

## Stage 4 — rank streams

`rank(candidates, prefer)`:

1. de-duplicate by URL;
2. each candidate has `rank = qrank(quality, height, source)`:
   `original` → 4000, `1080p` → 1080, `720p` → 720, `576p` → 576, `540p` → 540, otherwise the
   height; streams whose `source` contains `backup` / `fallback` / `ury` lose 5000 points;
3. sort by `(rank, height, bitrate, size)` descending;
4. with a quality cap, keep everything whose effective height fits — unknown height counts as 1080
   for `original` streams; if nothing fits, take the *smallest* stream rather than the largest so a
   cap never silently downloads a 4K file.

## Stage 5 — download

`download()` streams to `<name>.mp4.part` with `Referer: https://www.douyin.com/`, a mobile UA and
a progress line on stderr. The `Referer` is required by the CDN; without it the response is 403.
Bytes are written incrementally so a 500 MB file never sits in memory.

## Stage 6 — validate and fall back

`ffprobe_ok()` accepts a file only when ffprobe reports a video stream with duration > 0 (and
returns width/height/fps/codec/duration/size for the summary line). Without ffprobe installed the
check degrades to a size threshold. On rejection the candidate is discarded and the next one is
tried; when every candidate fails, the resolver chain is re-run for fresh URLs — CDN signatures
expire in roughly 1–2 hours.

## Stage 7 — persist

Files are named `author_title_aweme_id.mp4`, sanitised (hashtags, emoji, `/\:*?"<>|`, 120 char
cap). `downloads/.dydl-index.json` maps `aweme_id → {ts, file, author, title, duration, height,
size, source}`, which powers `--list` and the "already downloaded" skip. The index is advisory:
if it is missing or corrupt, the tool still works.

## Invariants

| Invariant | Why it matters |
|---|---|
| stdout = final path only | enables `path="$(dydl ...)"` |
| exit codes 0/1/2/3 | callers can branch without parsing text |
| logs on stderr | progress never pollutes pipelines |
| no writes outside `--out` | safe to run in a sandbox; filename sanitisation blocks traversal |
| every string translatable | `i18n.t()` must have `en` and `zh`, enforced by review |

## Failure taxonomy

| Symptom | Cause | Handling |
|---|---|---|
| exit 1, resolver errors | both public resolvers down or rate-limited | retry later, or `--api` to pick one |
| exit 1, no candidates but images | image post | images downloaded into a folder |
| exit 2, all candidates rejected | work deleted/private, or CDN blocked | report; do not loop forever |
| HTTP 424/403 on one candidate | expired signature / edge block | next candidate, then re-resolve |
| file is HTML but status 200 | captcha page | caught by `ffprobe` validation |

## i18n

`i18n.set_lang()` resolves `--lang auto` against `DYDK_LANG`, `LC_ALL`, `LANG`. `t(key, **kw)`
formats from the catalogue. Chinese strings are the historical output and are never reworded;
English strings are the default for new users. Both are tested by review, and `make docs-check`
keeps the two READMEs structurally in sync.

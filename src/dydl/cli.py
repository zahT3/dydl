#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dydl — Douyin share-link video downloader (no watermark / original quality preferred)

Usage:
    dydl <douyin share link or share text or video ID> [options]

Examples:
    dydl "https://v.douyin.com/qZtfMugyXRQ/"
    dydl "copy this 1.79 ... https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11"
    dydl 7685338828194882789 -o ~/Movies
    dydl "https://v.douyin.com/xxxx/" -q 1080 --json
    dydl --list

Exit codes: 0 success / 1 parse failure / 2 download failure / 3 bad arguments
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    from .i18n import help_text, set_lang, t
except ImportError:  # when this file is executed directly as a script
    from i18n import help_text, set_lang, t  # type: ignore[no-redef]

try:
    import requests
except ImportError:
    set_lang(None)
    sys.exit(t("missing_dep"))

try:
    from . import __version__ as VERSION
except ImportError:  # when this file is executed directly as a script
    VERSION = "1.3.0"

UA_MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
UA_DESKTOP = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REFERER = "https://www.douyin.com/"

DEFAULT_OUT = Path.cwd() / "downloads"
INDEX_NAME = ".dydl-index.json"

MEDIA_RE = re.compile(
    r"https?://[^\s\"'<>\\]+?(?:douyinvod\.com|douyinvod\.cn|amemv\.com/aweme/v1/play|\.mp4)[^\s\"'<>\\]*"
)
URL_RES = [
    re.compile(r"https?://v\.douyin\.com/[A-Za-z0-9_\-]+/?[^\s\"'<>，。]*"),
    re.compile(r"https?://(?:www\.)?douyin\.com/video/\d+[^\s\"'<>，。]*"),
    re.compile(r"https?://(?:www\.)?iesdouyin\.com/share/(?:video|note)/\d+[^\s\"'<>，。]*"),
    re.compile(r"https?://(?:www\.)?douyin\.com/note/\d+[^\s\"'<>，。]*"),
]
ID_RE = re.compile(r"(?<!\d)(7\d{18})(?!\d)")


# ── small helpers ─────────────────────────────────────────────────────────
class C:
    R = "\033[0m"; B = "\033[1m"; DIM = "\033[2m"
    G = "\033[32m"; Y = "\033[33m"; RE = "\033[31m"; CY = "\033[36m"; M = "\033[35m"


if not sys.stderr.isatty() or os.environ.get("NO_COLOR"):
    for _k in ("R", "B", "DIM", "G", "Y", "RE", "CY", "M"):
        setattr(C, _k, "")


def log(msg: str, color: str = "") -> None:
    if not color:
        print(msg, file=sys.stderr, flush=True)
        return
    body = msg if msg.endswith(C.R) else msg + C.R
    print(f"{color}{body}", file=sys.stderr, flush=True)


def die(msg: str, code: int = 1) -> None:
    log(f"✗ {msg}", C.RE)
    sys.exit(code)


def human_size(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "-"
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.2f}{u}" if u != "B" else f"{int(n)}B"
        n /= 1024
    return "-"


def sanitize(name: str, limit: int = 80) -> str:
    """Sanitize a file name: drop control chars/path separators/emoji, collapse whitespace."""
    if not name:
        return "douyin"
    name = re.sub(r"[\x00-\x1f\x7f]", "", name)
    name = re.sub(r"[/\\:*?\"<>|]", "_", name)
    name = re.sub(r"[#＃]\S*", "", name)                       # hashtags
    name = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", name)  # emoji
    name = re.sub(r"\s+", " ", name).strip(" ._-")
    return name[:limit] or "douyin"


def find_target(text: str) -> tuple[str, str]:
    """Extract (link or ID, kind) from arbitrary share text. Returns ('', '') when nothing is found."""
    for rx in URL_RES:
        m = rx.search(text)
        if m:
            return m.group(0).rstrip("，。,.!！)）]】"), "url"
    m = ID_RE.search(text)
    if m:
        return m.group(1), "id"
    return "", ""


def norm_url(u: str) -> str:
    u = u.strip()
    if u.startswith("//"):
        return "https:" + u
    return u


# ── HTTP ─────────────────────────────────────────────────────────────────
def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA_MOBILE, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"})
    return s


def resolve_to_id(sess: requests.Session, target: str, kind: str) -> tuple[str, str]:
    """Normalize a short link / long link / bare ID to (aweme_id, canonical_share_url)."""
    if kind == "id":
        return target, f"https://www.douyin.com/video/{target}"

    m = re.search(r"/(?:video|note)/(\d+)", target)
    if m:
        return m.group(1), target

    # short link: follow 302 redirects (retry: the redirect host is flaky)
    last = ""
    for attempt in range(3):
        for ua in (UA_MOBILE, UA_DESKTOP):
            try:
                r = sess.get(target, headers={"User-Agent": ua}, allow_redirects=True, timeout=20)
                final = r.url
                last = final
                m = re.search(r"/(?:video|note)/(\d+)", final)
                if m:
                    return m.group(1), final
            except requests.RequestException:
                continue
        if attempt < 2:
            time.sleep(1.2)
    return "", last or target


# ── parsing sources (multi-source automatic fallback) ─────────────────────
def walk_media(obj, out: list, depth: int = 0) -> None:
    """Recursively collect every media direct link in the JSON (fallback for API shape changes)."""
    if depth > 12:
        return
    if isinstance(obj, dict):
        for v in obj.values():
            walk_media(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            walk_media(v, out, depth + 1)
    elif isinstance(obj, str):
        for m in MEDIA_RE.finditer(obj):
            out.append(m.group(0))


def pick(d, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, "", []):
            return d[k]
    return default


def qrank(quality: str, height: int, source: str = "") -> int:
    """Fold a quality label into a comparable score (API fields are often missing/misaligned, so cross-check signals)."""
    q = str(quality or "").lower()
    if "origin" in q or "原始" in q or "原画" in q:
        score = 4000
    elif "1080" in q:
        score = 1080
    elif "720" in q:
        score = 720
    elif "576" in q:
        score = 576
    elif "540" in q:
        score = 540
    else:
        score = int(height or 0)
    if "backup" in source or "fallback" in source or "ury" in source:
        score -= 5000       # prefer the main source; fallbacks always rank last
    return score


def cand(url, quality="", height=0, width=0, bitrate=0, size=0, codec="", source=""):
    try:
        height = int(height or 0)
    except (TypeError, ValueError):
        height = 0
    s = str(bitrate or "")
    try:
        bitrate = int(float(s.replace("kbps", "").strip() or 0) * 1000) if "kbps" in s else int(float(s or 0))
    except (TypeError, ValueError):
        bitrate = 0
    if not bitrate:  # API gave no bitrate: pull the br= param (kbps) from the CDN link
        mm = re.search(r"[?&]br=(\d+)", url)
        if mm:
            bitrate = int(mm.group(1)) * 1000
    try:
        size = int(size or 0)
    except (TypeError, ValueError):
        size = 0
    q = str(quality or "")
    if not height:
        mm = re.search(r"(\d{3,4})[pP]", q)
        if mm:
            height = int(mm.group(1))
    return {"url": url, "quality": q, "height": height, "width": width,
            "bitrate": bitrate, "size": size, "codec": codec, "source": source,
            "rank": qrank(q, height, source)}


def parse_bugpk(data: dict) -> dict:
    """api.bugpk.com response shape."""
    d = data.get("data") or {}
    title = pick(d, "title", "desc", default="")
    cands = []
    if d.get("url"):
        cands.append(cand(d["url"], d.get("quality"), 0, 0, 0, 0, "", "bugpk:main"))
    for v in d.get("video_backup") or []:
        if isinstance(v, dict) and v.get("url"):
            cands.append(cand(v["url"], v.get("quality"), v.get("height"), v.get("width"),
                              v.get("bit_rate"), v.get("size"), v.get("codec"), "bugpk:backup"))
    md = d.get("music") or {}
    return {
        "item_id": str(pick(d, "extra", default={}).get("aweme_id", "") if isinstance(d.get("extra"), dict) else ""),
        "author": (d.get("author") or {}).get("name", ""),
        "title": title,
        "desc": pick(d, "desc", "title", default=""),
        "duration": d.get("duration") or 0,
        "cover": d.get("cover", ""),
        "music": {"title": md.get("title", ""), "author": md.get("author", ""), "url": md.get("url", "")},
        "type": d.get("type", "video"),
        "images": d.get("images") or [],
        "candidates": cands,
        "statistics": (d.get("extra") or {}).get("statistics") or {},
        "raw": data,
    }


def parse_xingzhige(data: dict) -> dict:
    """api.xingzhige.com response shape."""
    d = data.get("data") or {}
    item = d.get("item") or {}
    cands = []
    if item.get("url"):
        cands.append(cand(item["url"], item.get("quality"), item.get("height"), item.get("width"),
                          item.get("bitrate"), item.get("size"), item.get("codec"), "xzg:main"))
    for k in ("FALLBACK", "fallback", "url2", "backup"):
        v = item.get(k)
        if isinstance(v, str) and MEDIA_RE.match(v):
            cands.append(cand(v, item.get("quality"), item.get("height"), item.get("width"),
                              item.get("bitrate"), item.get("size"), item.get("codec"), f"xzg:{k}"))
        elif isinstance(v, dict) and v.get("url"):
            cands.append(cand(v["url"], v.get("quality"), v.get("height"), v.get("width"),
                              v.get("bitrate"), v.get("size"), v.get("codec"), f"xzg:{k}"))
    if item.get("ury"):  # legacy App direct-link endpoint, last-resort fallback
        cands.append(cand(item["ury"], "540p", 540, 0, 0, 0, "", "xzg:ury"))
    stat = d.get("stat") or {}
    return {
        "item_id": str(stat.get("aweme_id") or (d.get("jx") or {}).get("item_id") or ""),
        "author": (d.get("author") or {}).get("name", ""),
        "title": item.get("title", ""),
        "desc": item.get("title", ""),
        "duration": item.get("duration") or 0,
        "cover": item.get("cover", ""),
        "music": {"title": "", "author": "", "url": item.get("muisic", "")},
        "type": "image" if (d.get("jx") or {}).get("type") in ("图文", "image") else "video",
        "images": d.get("images") or [],
        "candidates": cands,
        "statistics": {"digg_count": stat.get("like"), "comment_count": stat.get("comment"),
                       "collect_count": stat.get("collect"), "share_count": stat.get("share")},
        "raw": data,
    }


def parse_generic(data: dict, source: str) -> dict:
    """Fallback for unknown shapes: walk for direct links, heuristically find title/author."""
    urls: list = []
    walk_media(data, urls)
    d = data.get("data") if isinstance(data.get("data"), dict) else data
    author = ""
    for k in ("author", "author_info", "nickname", "name"):
        v = d.get(k) if isinstance(d, dict) else None
        if isinstance(v, dict):
            author = v.get("name") or v.get("nickname") or ""
            if author:
                break
        elif isinstance(v, str) and v:
            author = v
            break
    title = ""
    for k in ("title", "desc", "caption"):
        if isinstance(d, dict) and isinstance(d.get(k), str) and d[k]:
            title = d[k]
            break
    return {"item_id": "", "author": author, "title": title, "desc": title,
            "duration": 0, "cover": "", "music": {}, "type": "video", "images": [],
            "candidates": [cand(u, "", 0, 0, 0, 0, "", f"{source}:walk") for u in dict.fromkeys(urls)],
            "statistics": {}, "raw": data}


# ── built-in resolver: mobile share page + play API ──────────────────────
# No third-party dependency. The mobile share page still renders its SSR
# `_ROUTER_DATA` blob, which exposes `video.play_addr.uri`; that id can be
# exchanged at the legacy App play endpoint for a signed CDN link.
# The play endpoint caps quality at 1080p; third-party resolvers are kept as
# fallbacks because they can expose higher gears when they are healthy.
SHARE_PAGE_TMPLS = (
    "https://www.iesdouyin.com/share/video/{item_id}/",
    "https://www.iesdouyin.com/share/note/{item_id}/",
)
PLAY_API = "https://aweme.snssdk.com/aweme/v1/play/?video_id={uri}&ratio={ratio}&line=0"
PLAY_RATIOS = (("1080p", "1080p", 1080), ("720p", "720p", 720), ("540p", "540p", 540))
SHARE_ROUTER_RE = re.compile(r"_ROUTER_DATA\s*=\s*(\{.*?\})\s*;?\s*</script>", re.S)


def parse_share_html(html: str) -> dict:
    """Parse the SSR `_ROUTER_DATA` blob of an iesdouyin share page."""
    m = SHARE_ROUTER_RE.search(html or "")
    if not m:
        raise ValueError("no _ROUTER_DATA")
    obj, _ = json.JSONDecoder().raw_decode(m.group(1))
    pages = [v for v in (obj.get("loaderData") or {}).values()
             if isinstance(v, dict) and "videoInfoRes" in v]
    items = []
    for p in pages:
        items += (p.get("videoInfoRes") or {}).get("item_list") or []
    if not items:
        raise ValueError("no item_list")

    it = items[0]
    v = it.get("video") or {}
    uri = ((v.get("play_addr") or {}).get("uri")) or ""
    images = it.get("images") or []
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    try:
        dur = float(v.get("duration") or it.get("duration") or 0) / 1000.0
    except (TypeError, ValueError):
        dur = 0.0

    music = it.get("music") or {}
    music_url = ""
    pu = music.get("play_url")
    if isinstance(pu, dict) and pu.get("url_list"):
        music_url = pu["url_list"][0]
    cover = ""
    for c in (v.get("cover") or {}, it.get("cover") or {}):
        if isinstance(c, dict) and c.get("url_list"):
            cover = c["url_list"][0]
            break

    cands = []
    if uri:
        # Pick the smallest bucket that still covers the source height: asking
        # for a bucket above the source can return a SMALLER transcode (a 720p
        # square upload yields 576x576 at ratio=1080p but 720x720 at ratio=720p).
        caps = [cap for _, _, cap in PLAY_RATIOS]
        try:
            primary = min(cap for cap in caps if cap >= h) if h else max(caps)
        except ValueError:
            primary = max(caps)
        ordered = [r for r in PLAY_RATIOS if r[2] == primary]
        ordered += [r for r in PLAY_RATIOS if r[2] != primary and r[2] > primary]
        ordered += [r for r in PLAY_RATIOS if r[2] < primary]
        for idx, (ratio, label, cap) in enumerate(ordered):
            height = min(cap, h) if h else cap
            c = cand(PLAY_API.format(uri=uri, ratio=ratio), label, height, 0, 0, 0, "",
                     f"share:{ratio}")
            c["referer"] = ""   # the play-API CDN rejects a Referer header
            c["rank"] = 2000 - idx * 10   # enforce bucket order; below an API "original" (4000)
            cands.append(c)

    return {
        "item_id": str(it.get("aweme_id") or ""),
        "author": (it.get("author") or {}).get("nickname", ""),
        "title": it.get("desc", ""),
        "desc": it.get("desc", ""),
        "duration": dur,
        "cover": cover,
        "music": {"title": music.get("title", ""), "author": music.get("author", ""),
                  "url": music_url},
        "type": "image" if (images and not uri) else "video",
        "images": images,
        "candidates": cands,
        "statistics": it.get("statistics") or {},
        "raw": it,
    }


def resolve_share(sess: requests.Session, item_id: str, verbose: bool) -> dict:
    """Resolve via the mobile share page; raises RuntimeError with all errors."""
    errors = []
    for tpl in SHARE_PAGE_TMPLS:
        url = tpl.format(item_id=item_id)
        if verbose:
            log(t("parse_source", name=f"share {url}"), C.DIM)
        try:
            r = sess.get(url, headers={"User-Agent": UA_MOBILE}, timeout=25)
            r.raise_for_status()
            info = parse_share_html(r.text)
            if info.get("candidates") or info.get("images"):
                info["source"] = "share"
                info["item_id"] = info.get("item_id") or item_id
                return info
            errors.append(f"share: empty ({url})")
        except Exception as e:  # noqa: BLE001
            errors.append(f"share: {type(e).__name__} {str(e)[:80]}")
    raise RuntimeError(t("list_sep").join(errors) or "share: no data")


PARSERS = [
    ("bugpk", "https://api.bugpk.com/api/douyin?url={q}", parse_bugpk),
    ("xingzhige", "https://api.xingzhige.com/API/douyin/?url={q}", parse_xingzhige),
]


def api_parse(sess: requests.Session, share_url: str, only: list[str] | None, verbose: bool) -> dict:
    from urllib.parse import quote
    q = quote(share_url, safe="")
    errors = []
    for name, tpl, fn in PARSERS:
        if only and name not in only:
            continue
        url = tpl.format(q=q)
        if verbose:
            log(t("parse_source", name=name), C.DIM)
        for attempt in range(2):
            try:
                r = sess.get(url, timeout=30)
                r.raise_for_status()
                data = r.json()
                info = fn(data)
                if info.get("candidates"):
                    info["source"] = name
                    return info
                # shape changed: use the fallback extractor
                g = parse_generic(data, name)
                if g["candidates"]:
                    g["source"] = name
                    if verbose:
                        log(t("structure_changed", name=name, n=len(g["candidates"])), C.Y)
                    return g
                errors.append(t("no_direct_links", name=name, data=str(data)[:120]))
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 0:
                    time.sleep(1.2)
                    continue
                errors.append(t("source_error", name=name, etype=type(e).__name__, err=str(e)[:100]))
    raise RuntimeError(t("list_sep").join(errors) or t("no_parsers"))


def resolve_any(sess: requests.Session, item_id: str, share_url: str,
                only: list[str] | None, verbose: bool) -> dict:
    """Resolver chain: built-in share page first, then the third-party APIs."""
    errors = []
    if item_id and (only is None or "share" in only):
        try:
            return resolve_share(sess, item_id, verbose)
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
    try:
        return api_parse(sess, share_url, only, verbose)
    except Exception as e:  # noqa: BLE001
        errors.append(str(e))
    raise RuntimeError(t("list_sep").join(errors) or t("no_parsers"))


# ── stream selection / download ──────────────────────────────────────────
def rank(cands: list[dict], prefer: str) -> list[dict]:
    seen, uniq = set(), []
    for c in cands:
        if not c.get("url") or c["url"] in seen:
            continue
        seen.add(c["url"])
        if "rank" not in c:
            c["rank"] = qrank(c.get("quality", ""), c.get("height", 0), c.get("source", ""))
        uniq.append(c)

    def key(c):
        return (c["rank"], c["height"], c["bitrate"], c["size"])

    uniq.sort(key=key, reverse=True)
    if prefer in ("best", "auto", "original", ""):
        return uniq
    want = int(re.sub(r"\D", "", prefer) or 1080)

    def eff_h(c):  # estimate height from the quality label when unknown: original counts as 1080
        return c["height"] or (1080 if c["rank"] >= 4000 else 0)

    ok = [c for c in uniq if 0 < eff_h(c) <= want]
    if not ok:  # nothing fits the cap: take the smallest instead of the largest
        ok = sorted(uniq, key=key)[:1]
    ok.sort(key=key, reverse=True)
    return ok


def download(sess: requests.Session, url: str, dest: Path, verbose: bool,
             referer: str | None = REFERER) -> int:
    """Stream to a .part file, then rename; return the byte count.

    `referer`: value for the Referer header; pass "" or None to omit it (the
    play-API CDN rejects a Referer, while third-party CDN links require it).
    """
    tmp = dest.with_suffix(dest.suffix + ".part")
    headers = {"User-Agent": UA_MOBILE, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    with sess.get(url, headers=headers, stream=True, timeout=(15, 120), allow_redirects=True) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        got = 0
        t0 = time.time()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(256 * 1024):
                if not chunk:
                    continue
                f.write(chunk)
                got += len(chunk)
                if sys.stderr.isatty():
                    if total:
                        pct = got * 100 / total
                        bar = "█" * int(pct / 3) + "░" * (33 - int(pct / 3))
                        sys.stderr.write(f"\r  {bar} {pct:5.1f}%  {human_size(got)}/{human_size(total)}")
                    else:
                        sys.stderr.write(f"\r  {human_size(got)}")
                    sys.stderr.flush()
        if sys.stderr.isatty():
            sys.stderr.write("\r" + " " * 72 + "\r")
        dt = max(time.time() - t0, 0.001)
        if verbose:
            log(f"  ↓ {human_size(got)} @ {human_size(got / dt)}/s", C.DIM)
    tmp.replace(dest)
    return got


def ffprobe_ok(path: Path) -> tuple[bool, dict]:
    """Validate the media file with ffprobe; without ffprobe, fall back to a size check."""
    if not shutil.which("ffprobe"):
        return path.stat().st_size > 50_000, {}
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        j = json.loads(out.stdout or "{}")
        streams = j.get("streams") or []
        has_v = any(s.get("codec_type") == "video" for s in streams)
        dur = float((j.get("format") or {}).get("duration") or 0)
        v = next((s for s in streams if s.get("codec_type") == "video"), {})
        return (has_v and dur > 0), {
            "duration": dur,
            "width": v.get("width"),
            "height": v.get("height"),
            "fps": v.get("r_frame_rate"),
            "codec": v.get("codec_name"),
            "size": int((j.get("format") or {}).get("size") or path.stat().st_size),
        }
    except Exception:  # noqa: BLE001
        return path.stat().st_size > 50_000, {}


# ── index (dedupe / --list) ──────────────────────────────────────────────
def load_index(out_dir: Path) -> dict:
    p = out_dir / INDEX_NAME
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def save_index(out_dir: Path, idx: dict) -> None:
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / INDEX_NAME).write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


# ── main flow ────────────────────────────────────────────────────────────
def build_name(info: dict, item_id: str, override: str | None) -> str:
    if override:
        return sanitize(override, 120)
    author = sanitize(info.get("author") or "抖音", 30)
    title = sanitize(info.get("title") or info.get("desc") or "", 60)
    parts = [p for p in (author, title, item_id) if p]
    return sanitize("_".join(parts), 120)


def _lang_from_argv(argv: list[str]) -> str | None:
    """Pre-scan --lang so --help is localized before argparse actually runs."""
    value = None
    for i, item in enumerate(argv):
        if item == "--lang" and i + 1 < len(argv):
            value = argv[i + 1]
        elif item.startswith("--lang="):
            value = item.split("=", 1)[1]
    return value


def main() -> int:
    # Localize --help/--version even though argparse exits before parsing finishes.
    set_lang(_lang_from_argv(sys.argv[1:]))

    ap = argparse.ArgumentParser(
        prog="dydl", description=help_text("app_description"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=help_text("epilog"),
        add_help=False,
    )
    ap.add_argument("-h", "--help", action="help", default=argparse.SUPPRESS,
                    help=help_text("help_help"))
    ap.add_argument("target", nargs="?", default="", help=help_text("help_target"))
    ap.add_argument("-o", "--out", default=str(DEFAULT_OUT), help=help_text("help_out", default=DEFAULT_OUT))
    ap.add_argument("-n", "--name", help=help_text("help_name"))
    ap.add_argument("-q", "--quality", default="best", help=help_text("help_quality"))
    ap.add_argument("--api", help=help_text("help_api"))
    ap.add_argument("--json", action="store_true", help=help_text("help_json"))
    ap.add_argument("--dry-run", action="store_true", help=help_text("help_dry_run"))
    ap.add_argument("--cover", action="store_true", help=help_text("help_cover"))
    ap.add_argument("--music", action="store_true", help=help_text("help_music"))
    ap.add_argument("--overwrite", action="store_true", help=help_text("help_overwrite"))
    ap.add_argument("--no-index", action="store_true", help=help_text("help_no_index"))
    ap.add_argument("--list", action="store_true", help=help_text("help_list"))
    ap.add_argument("--retries", type=int, default=3, help=help_text("help_retries"))
    ap.add_argument("-v", "--verbose", action="store_true", help=help_text("help_verbose"))
    ap.add_argument("--lang", choices=("auto", "en", "zh"), default="auto", help=help_text("help_lang"))
    ap.add_argument("-V", "--version", action="version", version=f"dydl {VERSION}",
                    help=help_text("help_version"))
    args = ap.parse_args()

    # Resolve the final language before any output that depends on it.
    set_lang(args.lang)

    out_dir = Path(os.path.expanduser(args.out)).resolve()

    if args.list:
        idx = load_index(out_dir)
        if not idx:
            log(t("index_empty", dir=out_dir), C.Y)
            return 0
        rows = sorted(idx.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)
        log(t("index_list_header", n=len(rows), dir=out_dir), C.B)
        for iid, rec in rows:
            log(t("index_row", iid=f"{C.CY}{iid}{C.R}", author=rec.get("author", ""),
                  title=rec.get("title", "")[:40], file=rec.get("file", "")))
        return 0

    if not args.target:
        ap.print_help()
        return 3

    sess = make_session()
    raw, kind = find_target(args.target)
    if not raw:
        die(t("no_target_input"), 3)
    if args.verbose:
        log(t("target", raw=raw, kind=kind), C.DIM)

    item_id, share_url = resolve_to_id(sess, norm_url(raw), kind)
    if not item_id:
        item_id = ID_RE.search(share_url or "") and ID_RE.search(share_url).group(1) or ""
    if item_id:
        log(t("aweme_id", id=f"{C.CY}{item_id}{C.R}"))
    else:
        log(t("aweme_id_missing"), C.Y)

    only = [x.strip() for x in args.api.split(",")] if args.api else None
    try:
        info = resolve_any(sess, item_id, share_url, only, args.verbose)
    except Exception as e:  # noqa: BLE001
        die(t("parse_failed", err=e), 1)

    if not info.get("item_id") and item_id:
        info["item_id"] = item_id
    item_id = info.get("item_id") or item_id
    info["aweme_id"] = item_id

    log(t("info_header", author=f"{C.B}{info.get('author') or '-'}{C.R}",
          title=info.get("title") or info.get("desc") or "-"))
    if info.get("duration"):
        log(t("info_duration", duration=float(info["duration"]), source=info.get("source")), C.DIM)

    images = info.get("images") or []
    if not info.get("candidates") and images:
        log(t("image_post"), C.Y)
        name = build_name(info, item_id, args.name)
        d = out_dir / name
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for i, src in enumerate(images, 1):
            u = src if isinstance(src, str) else (src.get("url") or src.get("url_list", [""])[0] if isinstance(src, dict) else "")
            if not u:
                continue
            u = norm_url(u)
            ext = ".jpg" if ".jpeg" not in u else ".jpeg"
            dst = d / f"{i:02d}{ext}"
            try:
                download(sess, u, dst, args.verbose)
                files.append(str(dst))
            except Exception as e:  # noqa: BLE001
                log(t("image_failed", i=i, err=e), C.RE)
        log(t("images_done", dir=f"{C.G}{d}{C.R}", n=len(files)))
        return 0 if files else 2

    if not info.get("candidates"):
        die(t("no_video_link"), 2)

    cands = rank(info["candidates"], args.quality)
    if args.dry_run:
        log(t("dry_run_header", n=len(cands)), C.B)
        for c in cands:
            log(t("dry_run_row", height=c["height"] or "?", quality=c["quality"] or "?",
                  bitrate=c["bitrate"] or "?", source=c["source"], url=c["url"][:110]))
        print(json.dumps({**{k: info.get(k) for k in
                             ("aweme_id", "author", "title", "duration", "source", "statistics")},
                          "candidates": [{k: v for k, v in c.items() if k != "url"} | {"url_head": c["url"][:120]}
                                         for c in cands]}, ensure_ascii=False, indent=1))
        return 0

    name = build_name(info, item_id, args.name)
    out_dir.mkdir(parents=True, exist_ok=True)

    idx = {} if args.no_index else load_index(out_dir)
    if not args.overwrite and item_id and item_id in idx:
        old = out_dir / idx[item_id].get("file", "")
        if old.exists():
            log(t("already_downloaded", file=f"{C.G}{old}{C.R}"))
            if args.json:
                print(json.dumps({**info, "file": str(old), "cached": True}, ensure_ascii=False, indent=1, default=str))
            return 0

    final: Path | None = None
    meta: dict = {}
    last_err = ""
    for attempt in range(max(1, args.retries)):
        pool = cands if attempt == 0 else rank(info["candidates"], args.quality)
        if attempt > 0:
            log(t("retry_reparse"), C.Y)
            try:
                info2 = resolve_any(sess, item_id, share_url, only, False)
                info.update({k: v for k, v in info2.items() if k != "raw"})
                pool = rank(info["candidates"], args.quality)
            except Exception as e:  # noqa: BLE001
                last_err = str(e)
        for c in pool:
            dest = out_dir / f"{name}.mp4"
            # Retry the SAME stream once before dropping to a lower quality.
            for _cand_try in range(2):
                try:
                    log(t("downloading", height=c["height"] or "?", source=c["source"],
                          size=human_size(c["size"]) if c["size"] else "").rstrip(), C.CY)
                    n = download(sess, c["url"], dest, args.verbose, c.get("referer", REFERER))
                    ok, meta = ffprobe_ok(dest)
                    if not ok:
                        last_err = t("verify_failed", size=human_size(n))
                        dest.unlink(missing_ok=True)
                        log(t("try_next_candidate", err=last_err), C.Y)
                        break
                    final = dest
                    break
                except Exception as e:  # noqa: BLE001
                    last_err = f"{type(e).__name__}: {str(e)[:120]}"
                    log(t("candidate_error", err=last_err), C.Y)
                    (out_dir / f"{name}.mp4.part").unlink(missing_ok=True)
            if final:
                break
        if final:
            break
        time.sleep(1.5)

    if not final:
        die(t("download_failed", err=last_err or t("all_candidates_unavailable")), 2)

    if args.cover and info.get("cover"):
        try:
            cpath = out_dir / f"{name}.cover.jpg"
            download(sess, info["cover"], cpath, False)
            log(t("cover_saved", name=cpath.name), C.DIM)
        except Exception as e:  # noqa: BLE001
            log(t("cover_failed", err=e), C.Y)

    if args.music:
        mu = (info.get("music") or {}).get("url") if isinstance(info.get("music"), dict) else ""
        if mu:
            try:
                mpath = out_dir / f"{name}.mp3"
                download(sess, norm_url(mu), mpath, False)
                log(t("music_saved", name=mpath.name), C.DIM)
            except Exception as e:  # noqa: BLE001
                log(t("music_failed", err=e), C.Y)

    if not args.no_index:
        idx[item_id or name] = {
            "ts": int(time.time()), "file": final.name, "author": info.get("author"),
            "title": info.get("title"), "duration": meta.get("duration"),
            "height": meta.get("height"), "size": meta.get("size"), "source": info.get("source"),
        }
        save_index(out_dir, idx)

    log(t("done", file=final), C.G)
    log(t("media_info", width=meta.get("width"), height=meta.get("height"), fps=meta.get("fps"),
          codec=meta.get("codec"), duration=float(meta.get("duration") or 0),
          size=human_size(meta.get("size") or final.stat().st_size)), C.DIM)

    if args.json:
        print(json.dumps({**info, "file": str(final), "media": meta, "cached": False},
                         ensure_ascii=False, indent=1, default=str))
    else:
        print(str(final))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log(t("interrupted"), C.Y)
        sys.exit(130)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dydl — 抖音分享链接视频下载器（无水印 / 原画优先）

用法:
    dydl <抖音分享链接或分享文本或视频ID> [选项]

示例:
    dydl "https://v.douyin.com/qZtfMugyXRQ/"
    dydl "把这个1.79 复制打开抖音，看看【栗学剪辑的作品】粗剪一下 https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11"
    dydl 7685338828194882789 -o ~/Movies
    dydl "https://v.douyin.com/xxxx/" -q 1080 --json
    dydl --list

退出码: 0 成功 / 1 解析失败 / 2 下载失败 / 3 参数错误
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
    import requests
except ImportError:
    sys.exit("缺少依赖: pip install requests")

try:
    from . import __version__ as VERSION
except ImportError:  # 直接以脚本方式执行本文件时
    VERSION = "1.1.0"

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
    re.compile(r"https?://(?:www\.)?iesdouyin\.com/share/video/\d+[^\s\"'<>，。]*"),
    re.compile(r"https?://(?:www\.)?douyin\.com/note/\d+[^\s\"'<>，。]*"),
]
ID_RE = re.compile(r"(?<!\d)(7\d{18})(?!\d)")


# ── 小工具 ────────────────────────────────────────────────────────────────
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
    """文件名净化：去掉控制字符/路径符/表情，压缩空白。"""
    if not name:
        return "douyin"
    name = re.sub(r"[\x00-\x1f\x7f]", "", name)
    name = re.sub(r"[/\\:*?\"<>|]", "_", name)
    name = re.sub(r"[#＃]\S*", "", name)                       # 话题标签
    name = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", name)  # emoji
    name = re.sub(r"\s+", " ", name).strip(" ._-")
    return name[:limit] or "douyin"


def find_target(text: str) -> tuple[str, str]:
    """从任意分享文本中提取 (链接或ID, 类型)。返回 ('', '') 表示没找到。"""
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
    """把短链/长链/裸ID 归一到 (aweme_id, canonical_share_url)。"""
    if kind == "id":
        return target, f"https://www.douyin.com/video/{target}"

    m = re.search(r"/(?:video|note)/(\d+)", target)
    if m:
        return m.group(1), target

    # 短链：跟随 302
    for ua in (UA_MOBILE, UA_DESKTOP):
        try:
            r = sess.get(target, headers={"User-Agent": ua}, allow_redirects=True, timeout=20)
            final = r.url
            m = re.search(r"/(?:video|note)/(\d+)", final)
            if m:
                return m.group(1), final
        except requests.RequestException:
            continue
    return "", target


# ── 解析源（多源自动降级）─────────────────────────────────────────────────
def walk_media(obj, out: list, depth: int = 0) -> None:
    """递归抓取 JSON 里所有媒体直链（接口换皮时的兜底）。"""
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
    """把画质标签折算成可比较的分值（接口字段常缺失/错位，靠多信号交叉）。"""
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
        score -= 5000       # 主档优先，兜底档永远排后面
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
    if not bitrate:  # 接口没给码率时从 CDN 直链的 br= 参数里捞（单位 kbps）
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
    """api.bugpk.com 结构。"""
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
    """api.xingzhige.com 结构。"""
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
    if item.get("ury"):  # App 旧版直链接口，作末位兜底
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
    """未知结构兜底：递归找直链 + 启发式找标题/作者。"""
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
            log(f"… 解析源 {name}", C.DIM)
        for attempt in range(2):
            try:
                r = sess.get(url, timeout=30)
                r.raise_for_status()
                data = r.json()
                info = fn(data)
                if info.get("candidates"):
                    info["source"] = name
                    return info
                # 结构变了就走兜底提取
                g = parse_generic(data, name)
                if g["candidates"]:
                    g["source"] = name
                    if verbose:
                        log(f"   {name} 结构变更，已用递归兜底提取 {len(g['candidates'])} 条直链", C.Y)
                    return g
                errors.append(f"{name}: 无可用直链 ({str(data)[:120]})")
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 0:
                    time.sleep(1.2)
                    continue
                errors.append(f"{name}: {type(e).__name__} {str(e)[:100]}")
    raise RuntimeError("；".join(errors) or "没有可用的解析源")


# ── 选流 / 下载 ──────────────────────────────────────────────────────────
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

    def eff_h(c):  # 分辨率未知时按画质标签估：original 档按 1080 算
        return c["height"] or (1080 if c["rank"] >= 4000 else 0)

    ok = [c for c in uniq if 0 < eff_h(c) <= want]
    if not ok:  # 没有一档达标：取最小的一档而不是最大的
        ok = sorted(uniq, key=key)[:1]
    ok.sort(key=key, reverse=True)
    return ok


def download(sess: requests.Session, url: str, dest: Path, verbose: bool) -> int:
    """流式下载到 .part 再改名，返回字节数。"""
    tmp = dest.with_suffix(dest.suffix + ".part")
    headers = {"User-Agent": UA_MOBILE, "Referer": REFERER, "Accept": "*/*"}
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
    """用 ffprobe 校验是有效媒体文件；没有 ffprobe 就按大小粗判。"""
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


# ── 索引（去重 / --list）──────────────────────────────────────────────────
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


# ── 主流程 ───────────────────────────────────────────────────────────────
def build_name(info: dict, item_id: str, override: str | None) -> str:
    if override:
        return sanitize(override, 120)
    author = sanitize(info.get("author") or "抖音", 30)
    title = sanitize(info.get("title") or info.get("desc") or "", 60)
    parts = [p for p in (author, title, item_id) if p]
    return sanitize("_".join(parts), 120)


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="dydl", description="抖音分享链接视频下载器（无水印 / 原画优先）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n  dydl 'https://v.douyin.com/qZtfMugyXRQ/'\n  dydl '分享文本... https://v.douyin.com/xxx/' -o ~/Movies\n  dydl 7685338828194882789 --json\n  dydl --list",
    )
    ap.add_argument("target", nargs="?", default="", help="分享链接 / 分享文本 / 视频ID")
    ap.add_argument("-o", "--out", default=str(DEFAULT_OUT), help=f"输出目录（默认 {DEFAULT_OUT}）")
    ap.add_argument("-n", "--name", help="自定义文件名（不含扩展名）")
    ap.add_argument("-q", "--quality", default="best",
                    help="画质上限: best|1080|720|540（默认 best）")
    ap.add_argument("--api", help="只用指定解析源，逗号分隔: bugpk,xingzhige")
    ap.add_argument("--json", action="store_true", help="输出元数据 JSON 到 stdout")
    ap.add_argument("--dry-run", action="store_true", help="只解析，打印选中直链，不下载")
    ap.add_argument("--cover", action="store_true", help="额外下载封面图")
    ap.add_argument("--music", action="store_true", help="额外下载原声 MP3")
    ap.add_argument("--overwrite", action="store_true", help="同名文件已存在时重新下载")
    ap.add_argument("--no-index", action="store_true", help="不写下载索引")
    ap.add_argument("--list", action="store_true", help="列出本目录索引里的已下载记录")
    ap.add_argument("--retries", type=int, default=3, help="下载失败重试次数（默认 3）")
    ap.add_argument("-v", "--verbose", action="store_true", help="显示解析细节")
    ap.add_argument("-V", "--version", action="version", version=f"dydl {VERSION}")
    args = ap.parse_args()

    out_dir = Path(os.path.expanduser(args.out)).resolve()

    if args.list:
        idx = load_index(out_dir)
        if not idx:
            log(f"{out_dir} 里没有下载记录", C.Y)
            return 0
        rows = sorted(idx.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)
        log(f"{C.B}已下载 {len(rows)} 条  ({out_dir}){C.R}")
        for iid, rec in rows:
            log(f"  {C.CY}{iid}{C.R}  {rec.get('author','')} | {rec.get('title','')[:40]}  →  {rec.get('file','')}")
        return 0

    if not args.target:
        ap.print_help()
        return 3

    sess = make_session()
    raw, kind = find_target(args.target)
    if not raw:
        die("没从输入里找到抖音链接或视频ID", 3)
    if args.verbose:
        log(f"目标: {raw}  ({kind})", C.DIM)

    item_id, share_url = resolve_to_id(sess, norm_url(raw), kind)
    if not item_id:
        item_id = ID_RE.search(share_url or "") and ID_RE.search(share_url).group(1) or ""
    if item_id:
        log(f"📌 aweme_id: {C.CY}{item_id}{C.R}")
    else:
        log("⚠ 没解析出 aweme_id，继续尝试", C.Y)

    only = [x.strip() for x in args.api.split(",")] if args.api else None
    try:
        info = api_parse(sess, share_url, only, args.verbose)
    except Exception as e:  # noqa: BLE001
        die(f"解析失败：{e}", 1)

    if not info.get("item_id") and item_id:
        info["item_id"] = item_id
    item_id = info.get("item_id") or item_id
    info["aweme_id"] = item_id

    log(f"📝 {C.B}{info.get('author') or '-'}{C.R}  {info.get('title') or info.get('desc') or '-'}")
    if info.get("duration"):
        log(f"⏱  {float(info['duration']):.2f}s   源: {info.get('source')}", C.DIM)

    images = info.get("images") or []
    if not info.get("candidates") and images:
        log("🖼 这是图文作品，开始下载图片", C.Y)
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
                log(f"  图片 {i} 失败: {e}", C.RE)
        log(f"✅ 图文下载完成: {C.G}{d}{C.R} ({len(files)} 张)")
        return 0 if files else 2

    if not info.get("candidates"):
        die("没拿到任何视频直链（可能视频已删除/私密/仅App可见）", 2)

    cands = rank(info["candidates"], args.quality)
    if args.dry_run:
        log(f"{C.B}候选直链 {len(cands)} 条:{C.R}")
        for c in cands:
            log(f"  h={c['height'] or '?'} q={c['quality'] or '?'} br={c['bitrate'] or '?'} "
                f"[{c['source']}] {c['url'][:110]}…")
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
            log(f"✓ 已下载过，跳过（--overwrite 可重下）: {C.G}{old}{C.R}")
            if args.json:
                print(json.dumps({**info, "file": str(old), "cached": True}, ensure_ascii=False, indent=1, default=str))
            return 0

    final: Path | None = None
    meta: dict = {}
    last_err = ""
    for attempt in range(max(1, args.retries)):
        pool = cands if attempt == 0 else rank(info["candidates"], args.quality)
        if attempt > 0:
            log("↻ 重新解析直链后重试…", C.Y)
            try:
                info2 = api_parse(sess, share_url, only, False)
                info.update({k: v for k, v in info2.items() if k != "raw"})
                pool = rank(info["candidates"], args.quality)
            except Exception as e:  # noqa: BLE001
                last_err = str(e)
        for c in pool:
            dest = out_dir / f"{name}.mp4"
            try:
                log(f"⬇ 下载 {c['height'] or '?'}p [{c['source']}] {human_size(c['size']) if c['size'] else ''}".rstrip(), C.CY)
                n = download(sess, c["url"], dest, args.verbose)
                ok, meta = ffprobe_ok(dest)
                if not ok:
                    last_err = f"校验失败({human_size(n)})"
                    dest.unlink(missing_ok=True)
                    log(f"  ✗ {last_err}，换下一条候选", C.Y)
                    continue
                final = dest
                break
            except Exception as e:  # noqa: BLE001
                last_err = f"{type(e).__name__}: {str(e)[:120]}"
                log(f"  ✗ {last_err}", C.Y)
                (out_dir / f"{name}.mp4.part").unlink(missing_ok=True)
        if final:
            break
        time.sleep(1.5)

    if not final:
        die(f"下载失败：{last_err or '所有候选直链均不可用'}", 2)

    if args.cover and info.get("cover"):
        try:
            cpath = out_dir / f"{name}.cover.jpg"
            download(sess, info["cover"], cpath, False)
            log(f"🖼 封面: {cpath.name}", C.DIM)
        except Exception as e:  # noqa: BLE001
            log(f"封面下载失败: {e}", C.Y)

    if args.music:
        mu = (info.get("music") or {}).get("url") if isinstance(info.get("music"), dict) else ""
        if mu:
            try:
                mpath = out_dir / f"{name}.mp3"
                download(sess, norm_url(mu), mpath, False)
                log(f"🎵 原声: {mpath.name}", C.DIM)
            except Exception as e:  # noqa: BLE001
                log(f"原声下载失败: {e}", C.Y)

    if not args.no_index:
        idx[item_id or name] = {
            "ts": int(time.time()), "file": final.name, "author": info.get("author"),
            "title": info.get("title"), "duration": meta.get("duration"),
            "height": meta.get("height"), "size": meta.get("size"), "source": info.get("source"),
        }
        save_index(out_dir, idx)

    log(f"{C.G}✅ 完成{C.R}  {final}")
    log(f"   {meta.get('width')}x{meta.get('height')} @ {meta.get('fps')}fps  "
        f"{meta.get('codec')}  {float(meta.get('duration') or 0):.2f}s  "
        f"{human_size(meta.get('size') or final.stat().st_size)}", C.DIM)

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
        log("中断", C.Y)
        sys.exit(130)

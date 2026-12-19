#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal i18n layer for the dydl CLI.

Messages live in :data:`MESSAGES` as ``key -> {"en": ..., "zh": ...}``.
:func:`set_lang` resolves the current language (explicit choice or environment
detection) and stores it in a module global; :func:`t` and :func:`help_text`
render messages in that language.
"""

from __future__ import annotations

import os

DEFAULT_LANG = "en"
LANGS = ("en", "zh")
ENV_ORDER = ("DYDK_LANG", "LC_ALL", "LANG")

# Current language; resolved from the environment on first use unless set_lang()
# is called explicitly.
_CURRENT = DEFAULT_LANG

MESSAGES: dict[str, dict[str, str]] = {
    # ── dependencies ──────────────────────────────────────────────────────
    "missing_dep": {
        "en": "Missing dependency: pip install requests",
        "zh": "缺少依赖: pip install requests",
    },
    # ── parsing ───────────────────────────────────────────────────────────
    "parse_source": {
        "en": "… parsing source {name}",
        "zh": "… 解析源 {name}",
    },
    "structure_changed": {
        "en": "   {name} structure changed; extracted {n} direct links via recursive fallback",
        "zh": "   {name} 结构变更，已用递归兜底提取 {n} 条直链",
    },
    "no_direct_links": {
        "en": "{name}: no usable direct link ({data})",
        "zh": "{name}: 无可用直链 ({data})",
    },
    "source_error": {
        "en": "{name}: {etype} {err}",
        "zh": "{name}: {etype} {err}",
    },
    "no_parsers": {
        "en": "no usable parsing source",
        "zh": "没有可用的解析源",
    },
    "list_sep": {
        "en": "; ",
        "zh": "；",
    },
    "parse_failed": {
        "en": "Parse failed: {err}",
        "zh": "解析失败：{err}",
    },
    # ── target resolution ─────────────────────────────────────────────────
    "no_target_input": {
        "en": "No Douyin link or video ID found in the input",
        "zh": "没从输入里找到抖音链接或视频ID",
    },
    "target": {
        "en": "Target: {raw}  ({kind})",
        "zh": "目标: {raw}  ({kind})",
    },
    "aweme_id": {
        "en": "📌 aweme_id: {id}",
        "zh": "📌 aweme_id: {id}",
    },
    "aweme_id_missing": {
        "en": "⚠ Could not resolve aweme_id, continuing",
        "zh": "⚠ 没解析出 aweme_id，继续尝试",
    },
    # ── work info ─────────────────────────────────────────────────────────
    "info_header": {
        "en": "📝 {author}  {title}",
        "zh": "📝 {author}  {title}",
    },
    "info_duration": {
        "en": "⏱  {duration:.2f}s   source: {source}",
        "zh": "⏱  {duration:.2f}s   源: {source}",
    },
    # ── image posts ───────────────────────────────────────────────────────
    "image_post": {
        "en": "🖼 Image post detected, downloading images",
        "zh": "🖼 这是图文作品，开始下载图片",
    },
    "image_failed": {
        "en": "  Image {i} failed: {err}",
        "zh": "  图片 {i} 失败: {err}",
    },
    "images_done": {
        "en": "✅ Image post downloaded: {dir} ({n} images)",
        "zh": "✅ 图文下载完成: {dir} ({n} 张)",
    },
    # ── index / --list ────────────────────────────────────────────────────
    "index_empty": {
        "en": "No download records in {dir}",
        "zh": "{dir} 里没有下载记录",
    },
    "index_list_header": {
        "en": "Downloaded {n} item(s)  ({dir})",
        "zh": "已下载 {n} 条  ({dir})",
    },
    "index_row": {
        "en": "  {iid}  {author} | {title}  →  {file}",
        "zh": "  {iid}  {author} | {title}  →  {file}",
    },
    "already_downloaded": {
        "en": "✓ Already downloaded, skipping (use --overwrite to download again): {file}",
        "zh": "✓ 已下载过，跳过（--overwrite 可重下）: {file}",
    },
    # ── dry run ───────────────────────────────────────────────────────────
    "dry_run_header": {
        "en": "Candidate direct links ({n}):",
        "zh": "候选直链 {n} 条:",
    },
    "dry_run_row": {
        "en": "  h={height} q={quality} br={bitrate} [{source}] {url}…",
        "zh": "  h={height} q={quality} br={bitrate} [{source}] {url}…",
    },
    "no_video_link": {
        "en": "No video direct link obtained (the video may be deleted, private, or visible only in the app)",
        "zh": "没拿到任何视频直链（可能视频已删除/私密/仅App可见）",
    },
    # ── download ──────────────────────────────────────────────────────────
    "retry_reparse": {
        "en": "↻ Re-parsed the direct links, retrying…",
        "zh": "↻ 重新解析直链后重试…",
    },
    "downloading": {
        "en": "⬇ Downloading {height}p [{source}] {size}",
        "zh": "⬇ 下载 {height}p [{source}] {size}",
    },
    "verify_failed": {
        "en": "verification failed ({size})",
        "zh": "校验失败({size})",
    },
    "try_next_candidate": {
        "en": "  ✗ {err}, trying the next candidate",
        "zh": "  ✗ {err}，换下一条候选",
    },
    "candidate_error": {
        "en": "  ✗ {err}",
        "zh": "  ✗ {err}",
    },
    "download_failed": {
        "en": "Download failed: {err}",
        "zh": "下载失败：{err}",
    },
    "all_candidates_unavailable": {
        "en": "all candidate direct links are unavailable",
        "zh": "所有候选直链均不可用",
    },
    "cover_saved": {
        "en": "🖼 Cover: {name}",
        "zh": "🖼 封面: {name}",
    },
    "cover_failed": {
        "en": "Cover download failed: {err}",
        "zh": "封面下载失败: {err}",
    },
    "music_saved": {
        "en": "🎵 Soundtrack: {name}",
        "zh": "🎵 原声: {name}",
    },
    "music_failed": {
        "en": "Soundtrack download failed: {err}",
        "zh": "原声下载失败: {err}",
    },
    # ── completion ────────────────────────────────────────────────────────
    "done": {
        "en": "✅ Done  {file}",
        "zh": "✅ 完成  {file}",
    },
    "media_info": {
        "en": "   {width}x{height} @ {fps}fps  {codec}  {duration:.2f}s  {size}",
        "zh": "   {width}x{height} @ {fps}fps  {codec}  {duration:.2f}s  {size}",
    },
    "interrupted": {
        "en": "Interrupted",
        "zh": "中断",
    },
    # ── help: parser ──────────────────────────────────────────────────────
    "app_description": {
        "en": "Douyin share-link video downloader (no watermark / original quality preferred)",
        "zh": "抖音分享链接视频下载器（无水印 / 原画优先）",
    },
    "epilog": {
        "en": (
            "Examples:\n"
            "  dydl 'https://v.douyin.com/qZtfMugyXRQ/'\n"
            "  dydl 'share text... https://v.douyin.com/xxx/' -o ~/Movies\n"
            "  dydl 7685338828194882789 --json\n"
            "  dydl --list"
        ),
        "zh": (
            "示例:\n"
            "  dydl 'https://v.douyin.com/qZtfMugyXRQ/'\n"
            "  dydl '分享文本... https://v.douyin.com/xxx/' -o ~/Movies\n"
            "  dydl 7685338828194882789 --json\n"
            "  dydl --list"
        ),
    },
    # ── help: options ─────────────────────────────────────────────────────
    "help_help": {
        "en": "show this help message and exit",
        "zh": "显示帮助信息并退出",
    },
    "help_target": {
        "en": "Share link / share text / video ID",
        "zh": "分享链接 / 分享文本 / 视频ID",
    },
    "help_out": {
        "en": "Output directory (default {default})",
        "zh": "输出目录（默认 {default}）",
    },
    "help_name": {
        "en": "Custom file name (without extension)",
        "zh": "自定义文件名（不含扩展名）",
    },
    "help_quality": {
        "en": "Quality cap: best|1080|720|540 (default best)",
        "zh": "画质上限: best|1080|720|540（默认 best）",
    },
    "help_api": {
        "en": "Use only the given parsing sources, comma-separated: share,bugpk,xingzhige",
        "zh": "只用指定解析源，逗号分隔: share,bugpk,xingzhige",
    },
    "help_json": {
        "en": "Print metadata JSON to stdout",
        "zh": "输出元数据 JSON 到 stdout",
    },
    "help_dry_run": {
        "en": "Parse only, print the selected direct links, do not download",
        "zh": "只解析，打印选中直链，不下载",
    },
    "help_cover": {
        "en": "Also download the cover image",
        "zh": "额外下载封面图",
    },
    "help_music": {
        "en": "Also download the soundtrack MP3",
        "zh": "额外下载原声 MP3",
    },
    "help_overwrite": {
        "en": "Download again when a file with the same name already exists",
        "zh": "同名文件已存在时重新下载",
    },
    "help_no_index": {
        "en": "Do not write the download index",
        "zh": "不写下载索引",
    },
    "help_list": {
        "en": "List downloaded records from this directory's index",
        "zh": "列出本目录索引里的已下载记录",
    },
    "help_retries": {
        "en": "Number of download retries (default 3)",
        "zh": "下载失败重试次数（默认 3）",
    },
    "help_verbose": {
        "en": "Show parsing details",
        "zh": "显示解析细节",
    },
    "help_lang": {
        "en": "Output language: auto|en|zh (default auto)",
        "zh": "输出语言: auto|en|zh（默认 auto）",
    },
    "help_version": {
        "en": "show program's version number and exit",
        "zh": "显示版本号并退出",
    },
}


def _detect_from_env() -> str:
    """Return the language implied by the environment, English by default."""
    for var in ENV_ORDER:
        raw = os.environ.get(var, "")
        value = raw.strip().lower()
        if not value:
            continue
        return "zh" if value.startswith("zh") else "en"
    return DEFAULT_LANG


def set_lang(value: str | None = None) -> str:
    """Resolve and store the current language; return the language code.

    An explicit ``en`` or ``zh`` wins. ``auto``, ``None`` and unknown values
    fall back to the environment (``DYDK_LANG``, ``LC_ALL``, ``LANG``): a value
    starting with ``zh`` selects Chinese, anything else selects English.
    """
    global _CURRENT
    if value in LANGS:
        _CURRENT = value
    else:
        _CURRENT = _detect_from_env()
    return _CURRENT


def lang() -> str:
    """Return the current language code."""
    return _CURRENT


def t(key: str, **kw) -> str:
    """Render ``MESSAGES[key]`` in the current language.

    A missing key returns the key itself instead of raising.
    """
    entry = MESSAGES.get(key)
    if not entry:
        return key
    text = entry.get(_CURRENT) or entry.get(DEFAULT_LANG)
    if text is None:
        return key
    try:
        return text.format(**kw)
    except (KeyError, IndexError, ValueError):
        return text


def help_text(key: str, **kw) -> str:
    """Render an argparse help string; same semantics as :func:`t`."""
    return t(key, **kw)

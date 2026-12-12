# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.2.0] - 2026-12-12

### Added
- CLI localization: `--lang auto|en|zh`, backed by `src/dydl/i18n.py`. `auto` follows
  `DYDK_LANG` → `LC_ALL` → `LANG`; a `zh*` locale selects Chinese, everything else English.
- English-primary documentation plus a complete Chinese mirror (`README.zh-CN.md`),
  with a language switcher on both.
- Community files: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue forms,
  pull-request template, Dependabot config, and `docs/ARCHITECTURE.md`.
- Bilingual agent skill: `skill/SKILL.md` (English) and `skill/SKILL.zh-CN.md` (Chinese).
- `make skill-install` and `make docs-check` targets.

### Changed
- Code comments, docstrings and commit messages are English.
- Default terminal language is English unless the locale is Chinese.

## [1.1.0] - 2026-12-11

### Added
- Installable Python package (`src` layout, `dydl` console entry point) — installable with
  `pipx`, `uv tool`, or `pip`.
- Agent skill (`skill/SKILL.md`) for Claude Code / Codex CLI / Gemini CLI / Cursor.
- 24 offline unit tests and a GitHub Actions CI matrix.

## [1.0.0] - 2026-12-11

### Added
- Input from share text, short links, long links, or a bare `aweme_id`.
- Two-stage resolver fallback (`bugpk` → `xingzhige`) plus a recursive JSON URL harvester.
- Stream ranking by quality label, resolution, CDN `br=` bitrate and size; `original`
  streams first, `backup/fallback/ury` streams de-prioritised.
- Streaming download to `.part`, `Referer` spoofing, `ffprobe` validation, candidate fallback
  and URL re-resolution.
- `-q` quality cap, `--dry-run`, `--json`, `--cover`, `--music`, download index, `--list`.

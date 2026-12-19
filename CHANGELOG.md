# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.3.0] - 2026-12-19

### Added
- Built-in resolver: mobile share page (SSR `_ROUTER_DATA`) + legacy play API. No third-party
  dependency, no login, no signature. Tries `/share/video/<id>/` then `/share/note/<id>/`.
- Per-candidate `Referer` policy: the play-API CDN returns 403 with a Referer, third-party CDN
  links require one.
- Bucket-aware stream selection: pick the smallest `ratio` that covers the source height
  (a 720x720 upload returns 576x576 at `ratio=1080p` but 720x720 at `ratio=720p`).
- Retry the same stream once before dropping to a lower quality; retry short-link resolution.
- `share/note` URLs are now recognized by the extractor.

### Changed
- Resolver chain order: built-in share page → `bugpk` → `xingzhige` → recursive JSON harvest.
- `--api` accepts `share` alongside `bugpk,xingzhige`.
- Docs: DSH reads skills from `~/.agents/skills`, not `~/.claude/skills` — installation
  instructions updated.

### Fixed
- Third-party resolvers `bugpk` (500) and `xingzhige` (-404) went down on 2026-12-19; downloads
  no longer depend on them.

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

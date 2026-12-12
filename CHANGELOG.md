# Changelog

## [1.1.0] - 2026-12-11

- 工程化：拆成可安装的 Python 包（`src` 布局 + `dydl` 入口命令），支持 `pipx` / `uv tool` / `pip` 安装。
- 新增 agent skill（`skill/SKILL.md`），Claude Code / Codex CLI / Gemini CLI / Cursor 通用。
- 新增单元测试（解析、排序、文件名净化、接口结构兼容）与 GitHub Actions CI。
- 新增 `CHANGELOG.md`、`LICENSE`（MIT）、`Makefile`。

## [1.0.0] - 2026-12-11

- 首个可用版本：分享文本/短链/长链/裸 `aweme_id` 输入。
- 双解析源自动降级（bugpk → xingzhige）+ JSON 递归直链兜底。
- 候选直链综合排序（画质标签 → 分辨率 → 码率 → 体积），`original` 优先、兜底档降权。
- 流式下载到 `.part`、`Referer` 伪装、`ffprobe` 校验、失败换候选并重新解析。
- 画质上限 `-q`、`--dry-run`、`--json`、`--cover`、`--music`、去重索引、`--list`。

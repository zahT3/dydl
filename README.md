# dydl

**抖音分享链接 → 无水印原画 MP4，一条命令。**

[![CI](https://github.com/zahT3/dydl/actions/workflows/ci.yml/badge.svg)](https://github.com/zahT3/dydl/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml)

把抖音的分享文本整段粘进去就行，链接自己抠。短链、长链、19 位 `aweme_id` 都认。

```bash
dydl "把这个1.79 复制打开抖音，看看【栗学剪辑的作品】粗剪一下 https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11"
# → /Users/you/downloads/栗学剪辑_粗剪一下_7685338828194882789.mp4
```

## 为什么再造一个

| 方案 | 结果 |
|---|---|
| `yt-dlp <douyin-url>` | ❌ 报 `Fresh cookies (not necessarily logged in)`：Web 详情接口要 `a_bogus` 签名 |
| Playwright / Selenium 打开视频页 | ❌ 撞验证中心滑块，SSR 的 `_ROUTER_DATA` 是空壳，客户端连详情请求都不发 |
| `iesdouyin` SSR 页提 `play_addr.uri` | ❌ 2026-08 起接口不再渲染（只剩壳页 + `captcha`/`slardar` 标记） |
| **第三方解析源 + 直链下载（本项目）** | ✅ 不登录、不签名、不装浏览器 |

核心思路：抖音 Web 端 API 有签名墙，但分享链接的解析是公开能力——用第三方解析源拿 CDN 直链，
带 `Referer` 流式下载，再用 `ffprobe` 校验文件真的能播。

## 安装

```bash
# 推荐：pipx（隔离环境 + 全局命令）
pipx install git+https://github.com/zahT3/dydl

# 或 uv
uv tool install git+https://github.com/zahT3/dydl

# 或 pip
pip install git+https://github.com/zahT3/dydl
```

依赖：Python ≥ 3.9、`requests`。装了 `ffprobe`（ffmpeg）会多一层文件校验和媒体信息，
没有也能跑。

零安装直接跑源码：

```bash
git clone https://github.com/zahT3/dydl && cd dydl
python3 src/dydl/cli.py "https://v.douyin.com/qZtfMugyXRQ/"
```

## 用法

```bash
# 分享文本 / 短链 / 长链 / 裸 ID
dydl "把这段分享文本整段粘进来 https://v.douyin.com/qZtfMugyXRQ/"
dydl "https://www.douyin.com/video/7685338828194882789"
dydl 7685338828194882789

# 指定目录 / 文件名
dydl "$LINK" -o ~/Movies/素材
dydl "$LINK" -n "卡点素材01"

# 画质上限（best 默认）
dydl "$LINK" -q 720          # 不超过 720p

# 只解析不下载，看候选直链
dydl "$LINK" --dry-run

# 顺手把封面、原声也扒了
dydl "$LINK" --cover --music

# 机器可读（接脚本用）
dydl "$LINK" --json

# 查历史下载 / 去重
dydl --list
dydl --list -o ~/Movies/素材
```

### 参数

| 参数 | 说明 |
|---|---|
| `-o, --out DIR` | 输出目录，默认 `./downloads` |
| `-n, --name NAME` | 自定义文件名（不含扩展名） |
| `-q, --quality` | 画质上限：`best`（默认）/ `1080` / `720` / `540` |
| `--api` | 只用指定解析源：`bugpk,xingzhige` |
| `--json` | 元数据 JSON 到 stdout |
| `--dry-run` | 只解析，打印候选直链 |
| `--cover` / `--music` | 额外下载封面 / 原声 MP3 |
| `--overwrite` | 已下载过也重下 |
| `--no-index` | 不写下载索引 |
| `--list` | 列出索引里的历史下载 |
| `--retries N` | 下载重试次数，默认 3 |
| `-v, --verbose` | 调试信息 |
| `-V, --version` | 版本号 |

退出码：`0` 成功 · `1` 解析失败 · `2` 下载失败 · `3` 参数错误。

stdout 只输出最终文件绝对路径（`--json` 时输出 JSON），进度和日志走 stderr，方便管道。

```bash
p="$(dydl "$LINK")" && open -R "$p"
```

## 工作原理

```
分享文本 → 抠链接 → 跟随 302 拿 aweme_id
        → 解析源 bugpk → xingzhige →（都挂则递归扫 JSON 里所有 douyinvod/*.mp4）
        → 候选排序：画质标签 → 分辨率 → 码率（CDN br= 参数）→ 体积
        → 带 Referer 流式下载到 .part → ffprobe 校验 → 改名落盘 → 写索引
```

几个刻意的设计：

- **多源降级**：`bugpk` 挂了自动换 `xingzhige`；结构再变还有递归扫 JSON 直链的兜底，接口换皮不会直接报废。
- **不信任单一字段**：第三方接口的 `bit_rate` 经常和 `size` 混用（实测撞到过），所以画质标签 +
  分辨率 + `br=` 参数 + 体积交叉排序；`original` 档最高优先，`backup/fallback/ury` 档整体降权。
- **下载后校验**：HTTP 200 不代表文件有效（风控页也是 200），`ffprobe` 验「有时长 + 有视频流」，
  不合格换下一条候选，全挂再重新解析拿新直链（CDN 签名约 1–2 小时过期）。
- **文件名**：`作者_标题_aweme_id.mp4`，去话题标签、去 emoji、替换 `/\:*?"<>|`、截断 120 字。
- **图文作品**：没有视频直链但有图片列表时，自动按序号下载到同名目录。

## Agent skill

`skill/SKILL.md` 是一份给 AI Agent 用的技能说明（Claude Code / Codex CLI / Gemini CLI / Cursor 通用）。
装到任意 agent 的技能目录，之后你说"帮我把这个抖音链接下下来"，它会自动调用 `dydl`：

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

## 已知边界

- 直链带 CDN 时间戳签名，约 1–2 小时失效；工具在下载失败时会自动重新解析。
- 私密 / 好友可见 / 已删除作品：解析源拿不到直链，退出码 1。
- 直播、直播回放不适用。
- 解析源是公益接口，可能限频或临时故障；两条都挂时换个时间段再跑。
- 抖音 Web 页面直抓（yt-dlp / Playwright）已实测不可行，别走那条路。

## 开发

```bash
make test     # 单元测试（24 个，纯逻辑，不联网）
make lint     # 语法检查
make dev      # .venv + 可编辑安装
make install  # uv tool install --force .
```

CI 在 Python 3.9–3.13 上跑测试 + CLI 冒烟。

## 验证记录

| 日期 | 样本 | 结果 |
|---|---|---|
| 2026-12-11 | `v.douyin.com/qZtfMugyXRQ`（栗学剪辑，14.03s） | original 1620×1080 1.78MB ✅ |
| 2026-12-11 | `v.douyin.com/aAQgycBvBp0`（鱼亦乐，94.02s） | 主档 424 → 自动降 576p 4.97MB ✅ |

## License

MIT

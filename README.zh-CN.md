# dydl

[English](README.md) · [简体中文](README.zh-CN.md)

**分享链接进去，无水印原画 MP4 出来。**

[![CI](https://github.com/zahT3/dydl/actions/workflows/ci.yml/badge.svg)](https://github.com/zahT3/dydl/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%20%E2%80%933.13-blue.svg)](pyproject.toml)
[![Release](https://img.shields.io/github/v/release/zahT3/dydl)](https://github.com/zahT3/dydl/releases)

`dydl` 把抖音分享链接变成无水印 MP4。整段分享文本直接粘进来——链接、中文、emoji、尾巴上的
杂字符都行——它会抠出链接、解析作品、挑最优流、下载落盘。短链、长链、19 位裸 `aweme_id` 都认。

```console
$ dydl "把这个1.79 复制打开抖音，看看【栗学剪辑的作品】粗剪一下 https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11"
📌 aweme_id: 7685338828194882789
📝 栗学剪辑  粗剪一下 #剪辑 #卡点 #剪映 #抖加小助手 #热门
⏱  14.03s   源: bugpk
⬇ 下载 ?p [bugpk:main]
✅ 完成  /Users/you/downloads/栗学剪辑_粗剪一下_7685338828194882789.mp4
   1620x1080 @ 30/1fps  h264  14.03s  1.78MB
```

stdout **只**输出最终文件的绝对路径（`--json` 时是元数据 JSON），进度和日志全走 stderr。

## 为什么再造一个

| 方案 | 结果 |
|---|---|
| `yt-dlp <抖音链接>` | ❌ 报 `Fresh cookies (not necessarily logged in)`：Web 详情接口要 `a_bogus` 签名 |
| Playwright / Selenium 打开视频页 | ❌ 撞滑块验证；SSR 的 `_ROUTER_DATA` 是空壳，客户端连详情请求都不发 |
| 从 `iesdouyin` 分享页抓 `play_addr.uri` | ⚠️ 时好时坏：2026-08 只剩壳页 + 验证码，2026-12 又能渲染——现在作为**内置首选解析器**，免登录 |
| 第三方解析源 API | ⚠️ 公益接口，`bugpk`、`xingzhige` 在 2026-12 同时挂掉——保留为兜底，健康时能拿到更高画质档 |
| **内置分享页解析 + play API（本项目）** | ✅ 不登录、不签名、不装浏览器、不依赖第三方 |

抖音 Web 端 API 有签名墙，但移动端分享页仍会渲染 SSR 的 `_ROUTER_DATA`，里面带
`video.play_addr.uri`；把这个 id 丢给 App 旧版 play 接口就能换到签名 CDN 直链。`dydl` 优先走这条路，
失败再降级到第三方解析源；下载带对应的 `Referer` 策略，最后用 `ffprobe` 校验文件真的能播——避免把
200 状态的风控 HTML 页存成 `.mp4`。

## 安装

```bash
pipx install git+https://github.com/zahT3/dydl     # 推荐：隔离环境 + 全局命令
uv tool install git+https://github.com/zahT3/dydl  # 或 uv
pip install git+https://github.com/zahT3/dydl      # 或 pip
```

依赖：Python ≥ 3.9、`requests`。装了 `ffprobe`（ffmpeg）会多一层文件校验和媒体信息，没有也能跑。

不安装直接跑源码：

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
dydl "$LINK" -o ~/Movies/clips
dydl "$LINK" -n "beat-cut-01"

# 限制画质
dydl "$LINK" -q 720

# 只解析不下载，看候选直链
dydl "$LINK" --dry-run

# 顺手把封面、原声也扒了
dydl "$LINK" --cover --music

# 机器可读元数据
dydl "$LINK" --json

# 历史下载 / 去重
dydl --list
dydl --list -o ~/Movies/clips
```

方便接管道：

```bash
path="$(dydl "$LINK")" && open -R "$path"
```

### 参数

| 参数 | 说明 |
|---|---|
| `-o, --out DIR` | 输出目录，默认 `./downloads` |
| `-n, --name NAME` | 自定义文件名（不含扩展名） |
| `-q, --quality` | 画质上限：`best`（默认）/ `1080` / `720` / `540` |
| `--api` | 限定解析源：`share,bugpk,xingzhige` |
| `--json` | 元数据 JSON 打到 stdout |
| `--dry-run` | 只解析，打印候选直链 |
| `--cover` / `--music` | 额外下载封面 / 原声 MP3 |
| `--overwrite` | 已在索引里也重下 |
| `--no-index` | 不写下载索引 |
| `--list` | 列出索引里的历史下载 |
| `--retries N` | 下载重试次数，默认 3 |
| `--lang` | 输出语言：`auto`（默认）/ `en` / `zh` |
| `-v, --verbose` | 解析细节 |
| `-V, --version` | 版本号 |

退出码：`0` 成功 · `1` 解析失败 · `2` 下载失败 · `3` 参数错误。

### 语言策略

文档：默认英文，本文件是完整中文镜像；CLI：`--lang` 默认 `auto`，按 `DYDK_LANG` → `LC_ALL` →
`LANG` 判断（`zh*` 环境自动中文，其余英文），也可以用 `--lang en` / `--lang zh` 强制。

## 工作原理

```
分享文本 ──► 抠链接 ──► 跟随 302 拿 aweme_id
         ──► 内置分享页（SSR _ROUTER_DATA）→ play API → CDN
         ──► 兜底：bugpk → xingzhige → JSON 递归兜底
         ──► 候选排序：画质标签 → 分辨率 → CDN br= 码率 → 体积
         ──► 按候选设 Referer 流式下载到 .part ──► ffprobe 校验 ──► 改名 ──► 写索引
```

刻意的设计：

- **内置优先，第三方兜底。** 先用移动端 UA 拉分享页，解析 SSR `_ROUTER_DATA` 里的
  `play_addr.uri`，再经 `aweme.snssdk.com/aweme/v1/play/?video_id=…&ratio=…` 换签名 CDN 直链
  （不登录、不签名、不依赖第三方）。页面是空壳时才依次试 `bugpk`、`xingzhige`，最后还有递归
  扫 JSON 抓 `douyinvod/*.mp4` 的兜底。
- **Referer 按流设置。** 第三方 CDN 必须带 `Referer: https://www.douyin.com/`；play API 的
  CDN 带 Referer 反而 403。每个候选直链自带 referer 配置。
- **ratio 是档位不是承诺。** play API 的 `ratio` 只是分档：720×720 的方形视频请求 `ratio=1080p`
  会得到 576×576，而 `ratio=720p` 才是 720×720。`dydl` 会选刚好覆盖源高度的最小档。
- **不信任单一字段。** 解析源的 `bit_rate` 经常塞的是 `size`（实测撞到过），所以按
  `画质标签 → 分辨率 → CDN 链接里的 br= 参数 → 体积` 综合排序；`original` 最高优先，
  `backup/fallback/ury` 档整体降权。
- **下载后校验。** HTTP 200 不等于文件有效（风控页也是 200），必须 `ffprobe` 报出视频流且
  时长 > 0，否则换下一条候选；全部失败会重新解析拿新直链（CDN 签名 1–2 小时过期）。
- **文件名。** `作者_标题_aweme_id.mp4`，去话题标签、emoji、`/\:*?"<>|`，截断 120 字。
- **图文作品。** 没有视频流但有图片列表时，按序号下载到同名目录。

模块划分与失败分类见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。

## Agent skill

[`skill/SKILL.md`](skill/SKILL.md)（英文）与 [`skill/SKILL.zh-CN.md`](skill/SKILL.zh-CN.md)（中文）
教 AI agent 什么时候、怎么调 `dydl`。装进 agent 的技能目录后，"把这个抖音链接下下来"会自动执行：

```bash
# Claude Code
mkdir -p ~/.claude/skills/douyin-dl && cp skill/SKILL.zh-CN.md ~/.claude/skills/douyin-dl/SKILL.md
# Codex CLI
mkdir -p ~/.codex/skills/douyin-dl  && cp skill/SKILL.zh-CN.md ~/.codex/skills/douyin-dl/SKILL.md
# Gemini CLI
mkdir -p ~/.gemini/skills/douyin-dl && cp skill/SKILL.zh-CN.md ~/.gemini/skills/douyin-dl/SKILL.md
# Cursor
mkdir -p ~/.cursor/skills/douyin-dl && cp skill/SKILL.zh-CN.md ~/.cursor/skills/douyin-dl/SKILL.md
# DeepSeek Harness (DSH) / 共享 agent 根目录
mkdir -p ~/.agents/skills/douyin-dl && cp skill/SKILL.zh-CN.md ~/.agents/skills/douyin-dl/SKILL.md
```

`make skill-install LANG=zh` 一条命令把这五个目录都装成中文版。DSH 只扫 `~/.agents/skills`
（不扫 `~/.claude/skills`），技能列表里没有它时先查这条链接。

## 已知边界

- CDN 直链带签名时间戳，约 1–2 小时过期；下载失败时工具会自动重新解析。
- 私密、好友可见、已删除作品拿不到播放直链，退出码 `1`。
- 直播、直播回放不支持。
- 内置分享页路径最高 1080p；第三方解析源健康时能给出更高画质档，但它们是公益接口，可能限频或失效，
  只能当彩蛋不能当依赖。
- DSH 读的是 `~/.agents/skills`，不是 `~/.claude/skills`，两处都要装。
- 解析源可能连续挂几天（2026-12-19 当天 `bugpk` 返回 500、`xingzhige` 返回 -404）；内置路径不受影响。
- 直接抓抖音 Web 页面（yt-dlp / Playwright）已实测不可行，别走那条路。

## 开发

```bash
make test        # 单元测试（34 个，纯逻辑，不联网）
make lint        # 语法检查
make dev         # .venv + 可编辑安装
make install     # uv tool install --force .
make docs-check  # 校验 README 与 README.zh-CN.md 的标题结构是否对齐
```

CI 在 Python 3.9–3.13 上跑测试套件 + CLI 冒烟。

## 贡献

见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。欢迎 bug 报告和解析源修复。
安全问题请按 [`SECURITY.md`](SECURITY.md) 私下报告。

## 许可证

MIT — 见 [`LICENSE`](LICENSE)。

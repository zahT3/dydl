---
name: douyin-dl
metadata:
  version: "1.3.0"
  requires:
    bins: ["dydl"]
description: >-
  抖音分享链接下载：给抖音链接 / 分享文本 / 19 位 aweme_id，下载无水印原画 MP4，也支持图文、封面、原声。
  触发词：抖音链接、v.douyin.com、复制打开抖音、【某某的作品】、下载抖音视频、去水印、存素材、
  抖音视频下载、douyin download、douyin video、dydl。
  内置分享页解析（SSR _ROUTER_DATA → play API，免登录）优先，第三方源（bugpk → xingzhige）兜底；
  画质选择、ffprobe 校验、去重索引。
  用户给出抖音视频并要"保存/下载/取素材/离线看"时直接用，不要改用 yt-dlp（Web 详情接口要 a_bogus 签名，
  yt-dlp 会报 Fresh cookies are needed）。
---

# 抖音下载 (dydl)

一个命令把抖音分享链接变成无水印 MP4。**用户贴了抖音分享文本，就直接跑，不要先问要下哪条。**

## 30 秒上手

```bash
# 最常用：整段分享文本粘进去，链接自己抠
dydl "把这个1.79 复制打开抖音，看看【栗学剪辑的作品】粗剪一下 https://v.douyin.com/qZtfMugyXRQ/ odA:/ 07/11"

# 短链 / 长链 / 裸 ID 都行
dydl "https://v.douyin.com/qZtfMugyXRQ/"
dydl "https://www.douyin.com/video/7685338828194882789"
dydl 7685338828194882789
```

stdout 只输出**最终文件的绝对路径**，stderr 是给人看的进度。所以：

```bash
out="$(dydl "$LINK")" && echo "落盘: $out" && open -R "$out"
```

命令不存在时安装：

```bash
pipx install git+https://github.com/zahT3/dydl    # 或
uv tool install git+https://github.com/zahT3/dydl
```

## 参数

| 参数 | 说明 |
|---|---|
| `-o, --out DIR` | 输出目录，默认 `./downloads` |
| `-n, --name NAME` | 自定义文件名（不含扩展名） |
| `-q, --quality` | 画质上限：`best`（默认）/ `1080` / `720` / `540` |
| `--json` | 元数据以 JSON 打到 stdout（要作者/标题/点赞/时长/直链时用） |
| `--dry-run` | 只解析，列出候选直链，不下载 |
| `--cover` / `--music` | 额外下封面 / 原声 MP3 |
| `--overwrite` | 已下载过也重下 |
| `--list` | 列出索引里的历史下载（配合 `-o`） |
| `--api bugpk,xingzhige` | 锁定解析源 |
| `--retries N` | 下载重试次数，默认 3 |
| `-v` | 解析细节 |

退出码：`0` 成功 · `1` 解析失败 · `2` 下载失败 · `3` 参数错误。**拿退出码分流，别只看输出。**

## 场景决策

| 用户要什么 | 命令 |
|---|---|
| 下载这个视频 | `dydl "$LINK"` |
| 只要某清晰度、别太大 | `dydl "$LINK" -q 720` |
| 批量下载素材到固定目录 | `dydl "$LINK" -o ~/Movies/素材` |
| 只要封面 / 原声 BGM | `dydl "$LINK" --cover --music -q 540` |
| 要视频信息（作者、标题、点赞、时长）不下文件 | `dydl "$LINK" --json` 或 `--dry-run` |
| 查以前下过没有 | `dydl --list -o ~/Movies/素材` |
| 同一条重下（链接换了/文件坏了） | 加 `--overwrite` |

批量循环：

```bash
for u in "https://v.douyin.com/aaa/" "https://v.douyin.com/bbb/"; do
  dydl "$u" -o ~/Movies/素材 || echo "FAILED: $u" >&2
done
```

## 内部怎么走（排障用）

```
分享文本 → 抠链接 → 跟随 302 拿 aweme_id
        → 解析源 bugpk → xingzhige → （都挂就递归扫 JSON 里所有 douyinvod/*.mp4）
        → 候选排序：画质标签 → 分辨率 → 码率（CDN 的 br= 参数）→ 体积
        → 带 Referer 流式下载到 .part → ffprobe 校验 → 改名落盘 → 写索引
```

关键实现约束，改代码别踩：

- 内置解析：移动端分享页 `/share/video/<id>/`（或 `/share/note/<id>/`）的 SSR `_ROUTER_DATA`
  里拿 `video.play_addr.uri`，再走 `aweme.snssdk.com/aweme/v1/play/?video_id=…&ratio=…`。
  免登录、免签名、不依赖第三方；优先走它，`bugpk`/`xingzhige` 只做兜底。
- `Referer` 按流设置：第三方 CDN 必须带 `https://www.douyin.com/`；play API 的 CDN 带 Referer
  反而 403。每个候选自带 `referer` 字段。
- play API 的 `ratio` 是档位不是承诺：720×720 的方形视频请求 `ratio=1080p` 会拿到 576×576，
  `ratio=720p` 才是 720×720。选刚好覆盖源高度的最小档。
- 第三方接口的 `bit_rate` 字段经常塞的是 **size**（字节），不可信；排序靠 `quality` 标签 +
  URL 里的 `br=`（kbps）交叉判断，`original` 档最高优先，`backup/fallback/ury` 档降权 5000。
- CDN 直链带时间戳签名，约 **1–2 小时过期**。下载失败先重解析再重试，别直接报错。
- HTTP 200 不等于有效文件（风控页也是 200），必须 `ffprobe` 验：有时长 > 0 且有 video 流才算成功。
- 文件名规则 `作者_标题_aweme_id.mp4`，去话题标签/emoji/路径符，截断 120 字。

## 失败怎么处理

| 现象 | 原因 | 动作 |
|---|---|---|
| 退出码 1，`解析失败：share…；bugpk…；xingzhige…` | 分享页是空壳，且两家公益接口也挂了 | 等几分钟重跑；`--api share` 试内置；分享页本身会时好时坏 |
| 退出码 2，`校验失败` 后全是候选失败 | 视频已删除/私密/仅 App 可见 | 告知用户该作品拿不到，别反复重试 |
| `424 Client Error` / `403` | CDN 签名过期或风控 | 工具会自动重解析重试；仍失败就等会儿 |
| 下到 0 字节或 HTML | 风控页伪装成 200 | 已内置校验，会换候选；若全挂重跑 |
| 只想要图文 | 作品是图文 | 工具自动按序号下图片到一个目录 |

## 边界

- 私密/好友可见/已删除作品：解析源拿不到直链，退出码 1。这不是 bug。
- 内置路径最高 1080p；第三方解析源健康时才能给更高画质档。
- DSH 只读 `~/.agents/skills`，不读 `~/.claude/skills`，两处都要装。
- 直播、直播回放：不适用（走 live 接口）。
- 抖音 Web 页面自己抓（yt-dlp、Playwright）在本机会撞滑块验证 + `_ROUTER_DATA` 空壳，
  已验证不可行，别再走那条路浪费时间。
- 只在用户自己的素材场景用；下载结果是公开作品的原画流。

## 验证记录

```text
2026-12-11  v.douyin.com/qZtfMugyXRQ  → 1620×1080 30fps h264 14.03s 1.78MB ✅
2026-12-11  v.douyin.com/aAQgycBvBp0  → 主档 424，自动降 576p 94.02s 4.97MB ✅
2026-12-11  dydl --list / --dry-run / -q 720/540 / 坏输入退出码 3 ✅
2026-12-19  第三方解析源全挂（bugpk 500 / xingzhige -404），内置分享页路径连下 4 条：
            1888×1072 / 1888×1072 / 720×720 / 1920×1080 ✅
```

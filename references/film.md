# 视频脚本：video.json 怎么写

目录：节奏 · 顶层字段 · 幕的类型 · 插图写法 · 推荐结构 · 文案

## 节奏

一切按**拍**计算（120 BPM，1 拍 = 0.5 秒，1 小节 = 4 拍 = 2 秒）。配乐从同一条时间线生成，所以切图、划掉、数字落地都会自动踩点。每幕必须是整拍，最好凑成 2 或 4 的倍数。

- 项目段要快：一张图 1 到 2 拍，重点图 3 到 4 拍。
- **一定要有一次安静**：深夜那段抽掉鼓，最动人的那一刻只留钢琴和秒针，停够 8 到 11 秒。没有这次安静，前面的快就只是吵。
- 总长 60 到 90 秒。项目多就挑，不要把每个都放进去。

`music` 可选：`type` 打字 / `build` 铺垫 / `drop` 四记重拍 / `groove` 轻律动 / `full` 全编制 / `lift` 抽掉底鼓换气 / `rise` 上扬后收 / `night` 夜 / `still` 只剩钢琴 / `soft` 柔和律动 / `end` 收尾。`full` 连续超过 15 秒时，插一段 `lift`。

## 顶层字段

`bpm`；`from`：日历从哪天画起（记录真正密集起来的那天，新电脑没有年初数据时别画空白）；`facts`：统计里没有、你另外核实过的数字，用 `{facts.xxx}` 引用；`scenes`。

`ground` 可选底色：`ivory` `paper` `oat` `clay` `ink` `night` `fig` `sky` `olive`。

## 幕的类型

| type | 画面 | 主要字段 |
|---|---|---|
| `prompt` | 输入框打字、点发送 | `lead` `text` `start` `send`（第几拍）；开场加 `burst`（圆形转场的颜色）；结尾加 `reply` `reply_at` `sign` |
| `scan` | 文件名滚动，数字飞涨再收束 | `names`（真实文件名约 100 个，人工筛过）`a` `b`（`num` `top` `bot`）`flip` `ratio` |
| `title` | 四个巨大的年份数字，变成图片窗口 | `year` `text` `media`（颜色鲜明的图） |
| `calendar` | 每天一个点，然后点亮最长连续段 | `big.num` `big.text` `focus` `focus_text` |
| `streak` | 数字数上去 | `num` `top` `text` `sub` `sub_at` |
| `roll` | 半拍换一个词 | `top` `names` `step` |
| `project` | 项目名 + 一组图 + 全年活跃刻度 | `name` `line` `project`（统计里的名字）`shots`；`ticker` 右上角滚动的版本号 |
| `clips` | 全屏竖版成片 | `shots`：`src` `beats` `name` `line`；`fit:"stack"` + `imgs` 叠放两张横版封面 |
| `wall` | 所有图铺满后收黑 | `media` 约 20 张 |
| `hours` | 24 小时圆盘 | `title` `center` `sub` |
| `nights` | 零点以后每晚最后一次动静 | `num` `text` |
| `moment` | 全片的情绪高点 | `date` `time`（当天第几秒）`clock_at` `ticks` `doing` `done` `lines`（`at` `text` `y` `size`）`dawn` |
| `advice` | 三条建议，今年的数字划掉换成目标 | `lead` `lead_beats` `each` `items`（`title` `now` `now_label` `target` `target_label` `action` `flip`） |

## 插图写法

素材目录里，图片是 `名字.jpg`，视频片段是 `名字/001.jpg…` 的逐帧图（30 帧，竖版全屏用 1080 宽）：

```bash
ffmpeg -ss 11 -t 1.2 -i 成片.mp4 -vf "fps=30,scale=1080:-2" -q:v 3 素材/c_demo/%03d.jpg
```

每个 shot：`src` `beats` `label`（左下角小标签：原理图、PCB 正面、效果图、网页……），以及：

- `fit`：默认 `cover` 裁满画框（960×930，近似方形）；`contain` 完整显示，白底图会自动融进底色。
- **横向的原理图和接线图**完整放进竖屏会小得看不清。用 `cover` + `panx:[0,0.5]` 放大后平移看细节。
- 长网页截图用 `pan:[0,0.6]` 向下滚动。`x` `y` 调裁切重心（0 到 1）。
- 深色图配 `bg:"#000000"`。`zoom` 是缓慢推近的幅度。
- 特殊镜头：`strike`（一列被逐个划掉的名字）+ `step` + `end` + `end_at`，适合真实存在的作废版本文件夹。

图片先裁掉标题栏、刻度和大片空白，宽度 1500 左右。

## 推荐结构

`prompt` 用户真实说过的话 → `scan` → `title` → `calendar` → `streak` → `roll` → 6 到 9 个 `project` / `clips` → `wall` → `hours` → `nights` → `moment` → `advice` → `prompt` 回到开头的输入框收尾。

没有熬夜就去掉 `nights`；没有长连续就去掉 `streak`；`moment` 换成这个人真正的高光（第一次发布、停了很久又捡起来的那天）。没有就不放，不要硬凑。

## 文案

语气规则见 `story.md` 的“语气”一节，这里更短：标题每行不超过 9 个字，说明一行一句。

- 项目名用巨大的衬线字，说明只写一个具体事实：“29 小时，改了 10 版。”胜过“持续迭代优化”。
- 用文件夹里真实存在的名字和版本号，它们比任何形容都好笑、好哭。
- 有 AI 或自动化参与时，不说“你亲手写了”，说“你动过”“它剪出了”。
- 结尾短，可以幽默，不喊口号。

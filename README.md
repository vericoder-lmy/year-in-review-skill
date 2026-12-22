# year-in-review-skill（年度总结 Skill）

把你电脑里指定文件夹一年的文件和 Git 提交记录归类成项目，算出作息分布、熬夜天数、最长连续天数等真实数据，生成**有节奏感的 MP4 年度总结视频**（竖屏 1080×1920、60fps、自动插入项目原理图/PCB/效果图/网页截图/成片，自带踩点合成配乐）或**动效互动网页**，并给出有数据支撑的改进建议。

## 核心特点

- **只读扫描，本地优先**：核心扫描与统计脚本仅依赖 Python 3.9+ 标准库，不联网、不修改任何原始文件。
- **数字全部真实可溯源**：文案中的数字通过占位符从 `stats.json` 自动填入，拒绝拍脑袋编造。
- **双形态输出**：
  - **MP4 视频（默认）**：1080×1920 竖屏、60fps、60–90 秒，支持自动合成踩点配乐与项目真实素材画面。
  - **动效网页**：以“一天 24 小时的天色变化”为主线，每个光点对应你真实留下的 10 分钟。
- **隐私可控**：支持排除目录、隐藏隐私/客户项目、交付前人工核对项目名与素材总览图。

## 目录结构

```text
.
├── SKILL.md                  # Skill 主指令
├── year-in-review.skill      # 打包好的 .skill 文件（可直接导入）
├── scripts/
│   ├── scan.py               # 只读扫描指定目录与 Git 记录
│   ├── gitdump.py            # 离线提取 Git 提交记录
│   ├── analyze.py            # 项目归类与年度数据统计
│   ├── media.py              # 扫描项目素材并生成总览拼图
│   ├── music.py              # 按视频时间线合成踩点配乐
│   ├── film.py               # 视频脚本检查、抽帧预览与 MP4 渲染
│   └── build.py              # 动效网页版构建脚本
├── assets/
│   ├── template.html         # 动效网页模板
│   ├── num.woff2             # 数字字体（SIL OFL 1.1）
│   └── video/
│       ├── film.html         # 视频渲染模板
│       └── serif.woff2       # 衬线字体（SIL OFL 1.1）
└── references/
    ├── film.md               # 视频脚本编写指南
    ├── story.md              # 网页版文案编写指南
    ├── insights.md           # 数据洞察与建议提炼方法
    ├── video.example.json    # 视频脚本示例
    └── story.example.json    # 网页版数据示例
```

## 安装方法

### 方式一：直接克隆到 Skills 目录（Claude Code / Antigravity / Codex 等）

```bash
# Claude Code 全局安装
git clone https://github.com/vericoder-lmy/year-in-review-skill.git ~/.claude/skills/year-in-review

# 或安装到其他支持 Agent Skills 的工具目录
```

### 方式二：使用 `npx skills` 安装

```bash
npx skills add vericoder-lmy/year-in-review-skill
```

### 方式三：导入 `.skill` 安装包（Claude Desktop / Claude.ai 等）

直接下载仓库根目录的 [`year-in-review.skill`](./year-in-review.skill) 并在支持的客户端中上传导入。

## 依赖说明

- **扫描与统计**（`scan.py` / `analyze.py` / `gitdump.py` / `build.py`）：仅需 Python 3.9+ 标准库。
- **MP4 视频渲染与配乐**（`film.py` / `music.py` / `media.py`）：需要 `playwright`（Chromium）、`ffmpeg`、`numpy`、`scipy`、`pillow` 以及思源字体。

## 使用方式

安装后直接对 AI 助手说即可触发，例如：

- “帮我用 `D:\Workspace` 做一个 2026 年度总结视频”
- “分析一下我这个文件夹今年的工作习惯和熬夜记录，做成年度报告网页”

详细流程见 [`SKILL.md`](./SKILL.md)。

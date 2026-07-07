# 🎬 Knowledge Video Agent —— 知识点/GitHub仓库自动生成视频

一个把 **大模型 API + TTS API + PPT 图片生成 + FFmpeg 视频剪辑 + 字幕合成** 串联成一条流水线的 Python Agent。

> 输入一个知识点（例如"光合作用的原理"）或一个 GitHub 仓库 URL → 输出一支带配音和字幕的讲解短视频。

---

## 📐 架构总览

```
                    ┌───────────────┐
                    │  输入源        │
                    ├───────────────┤
                    │ · 知识点      │
                    │ · GitHub 仓库 │
                    │ · 脚本JSON    │
                    └──────┬────────┘
                           │
              ┌────────────▼────────────┐
              │ 0. GitHubAgent (可选)    │  抓取README+目录+核心代码
              └────────────┬────────────┘
                           │
  ┌─────────────┐    ┌─────▼────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
  │ 1. 脚本生成  │ -> │ 2. TTS 配音   │ -> │ 3. AI配图    │ -> │ 4. PPT图片    │ -> │ 5. 视频合成   │ -> │ 6. 字幕嵌入   │
  │  (LLM API)  │    │  (TTS API)   │    │  (可选)      │    │ (HTML截图)   │    │  (FFmpeg)    │    │  (硬字幕)     │
  └─────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
       │                   │                   │                   │                   │                   │
   script.json         narration.mp3      illustration.png      slide_001.png       clips/*.mp4         final.mp4
```

每个阶段都是独立 Agent，用 `pipeline.py` 串联，支持断点续跑。

---

## 🆕 v2.0 迭代更新

### P1: 稳固基础
- `requirements.txt` 补齐 `edge-tts`、`mutagen`、`playwright`、`pydantic`
- `TTSAgent` 增加 `ffprobe` 回退（不依赖 `mutagen` 也能获取音频时长）
- `utils.py` 增加中文字体自动下载（Noto Sans SC）
- `SlideAgent` 增加 macOS Playwright Chromium 路径自动检测

### P2: GitHub 仓库输入（核心新功能）
- **新增 `GitHubAgent`**：通过 GitHub API 或 `git clone` 抓取仓库 README + 目录结构 + 核心代码片段
- **`ScriptAgent` 双模式**：`topic`（知识点）和 `github_repo`（代码讲解），各自有专用系统提示词
- **LLM 重试 + Pydantic 校验**：最多重试 3 次，每次输出用 Pydantic schema 校验
- **CLI 新增 `--repo`**：`python -m src.cli --repo https://github.com/user/project`
- **断点续跑 `--resume`**：每阶段完成后写 `progress.json`，失败后可从断点继续

### P3: 质量提升
- **`tech_code.html` 模板**：VS Code 风格深色主题，专为代码讲解设计
- **进度持久化**：`illustrations_done` 作为可选阶段，跳过时不影响续跑判断
- **GitHubAgent emoji 路径修复**：`📄` 在 Python3 中为 1 字符，路径切片从 `[3:]` 修正为 `[2:]`
- **端到端测试**：`tests/test_github_agent.py`（5/5 通过）

---

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
playwright install chromium  # 安装浏览器引擎(用于HTML截图)
# 系统依赖: ffmpeg
```

### 2. 配置 API Key

```bash
cp config/settings.example.yaml config/settings.yaml
# 编辑 config/settings.yaml，填入 LLM API Key
```

### 3. 生成视频

```bash
# 知识点模式
python -m src.cli --topic "光合作用的原理" --output output/photosynthesis.mp4

# GitHub 仓库模式（新功能）
python -m src.cli --repo https://github.com/alchaincyf/nuwa-skill

# 从已有脚本开始
python -m src.cli --script examples/demo_script.json

# 断点续跑（失败后从上次中断处继续）
python -m src.cli --topic "光合作用" --resume
```

### 4. 运行测试

```bash
python tests/test_github_agent.py
# 测试 GitHubAgent 抓取、模板渲染、进度持久化、CLI参数
```

---

## 📂 项目结构

```
knowledge-video-agent/
├── src/
│   ├── agents/
│   │   ├── script_agent.py       # 阶段1: LLM生成讲解脚本(支持知识点/GitHub双模式)
│   │   ├── github_agent.py       # 阶段0: GitHub仓库信息抓取(新)
│   │   ├── tts_agent.py          # 阶段2: TTS语音合成(edge/aliyun/openai)
│   │   ├── illustration_agent.py # 阶段3: AI配图(依赖注入,可选)
│   │   ├── slide_agent.py        # 阶段4: HTML+Playwright截图生成PPT
│   │   ├── video_agent.py        # 阶段5: FFmpeg合成视频片段
│   │   └── subtitle_agent.py     # 阶段6: SRT字幕生成与嵌入
│   ├── slide_templates/
│   │   ├── modern_dark.html      # 深色渐变模板(默认)
│   │   ├── purple_split.html     # 紫色分栏模板
│   │   └── tech_code.html        # VS Code代码讲解模板(新)
│   ├── pipeline.py               # 流水线编排器(核心)
│   ├── cli.py                    # 命令行入口(--topic/--repo/--script/--resume)
│   └── utils.py                  # 工具函数(配置/进度/字体)
├── tests/
│   └── test_github_agent.py      # 端到端测试(新)
├── config/
│   └── settings.example.yaml     # 配置模板
├── examples/
│   └── demo_script.json          # 示例脚本
├── assets/                       # 字体/背景等静态资源
├── output/                       # 生成的视频输出
├── requirements.txt
└── README.md
```

---

## 🔧 支持的服务商

| 模块         | 默认服务商          | 可替换为                       |
| ------------ | ------------------- | ------------------------------ |
| 大模型(LLM)  | OpenAI兼容接口      | 通义千问/DeepSeek/Moonshot等   |
| TTS          | Edge TTS（免费）    | 阿里云/OpenAI TTS              |
| PPT图片      | HTML+Playwright截图 | 可接DALL-E/Midjourney(配图注入)|
| 视频合成     | FFmpeg（本地）      | -                              |
| 字幕         | FFmpeg subtitles滤镜| -                              |
| GitHub抓取   | GitHub REST API     | git clone（私有仓库）          |

所有 API 都做了抽象，替换服务商只需实现对应接口。

---

## 📋 脚本数据结构

整个流程以一个结构化 JSON 贯穿（见 `examples/demo_script.json`）：

```json
{
  "topic": "alchaincyf/nuwa-skill",
  "title": "3分钟搞懂女娲.skill",
  "source_type": "github_repo",
  "segments": [
    {
      "id": 1,
      "heading": "项目定位",
      "narration": "女娲.skill是一个AI技能创建工具...",
      "bullets": ["AI技能创建工具", "SKILL.md规范", "核心代码: SKILL.md"],
      "duration": 15.2
    }
  ]
}
```

- `source_type`：`topic`（知识点）或 `github_repo`（GitHub仓库）
- `duration`：由 TTS 返回的实际音频时长回填，确保画面与配音精准对齐
- `bullets` 中可标注 `核心代码: src/xxx.py`，在 `tech_code` 模板中会特殊渲染

---

## 🔄 断点续跑

Pipeline 在每个阶段完成后写入 `progress.json`：

```
output/work/{task_name}/progress.json
{
  "script_generated": true,
  "script_generated_time": "2026-07-07T21:30:00",
  "tts_synthesized": true,
  "tts_synthesized_time": "2026-07-07T21:32:00",
  "slides_generated": true,
  ...
}
```

使用 `--resume` 从断点继续：

```bash
# 如果在第4阶段(PPT图片)失败,重新运行时:
python -m src.cli --topic "光合作用" --resume
# 会跳过已完成的阶段1-3,直接从阶段4开始
```

---

## 🎯 落地建议

详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)，涵盖：本地运行 / Docker 部署 / 服务化(API封装) / 批量生产。

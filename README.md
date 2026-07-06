# 🎬 Knowledge Video Agent —— 知识点自动生成视频

一个把 **大模型 API + TTS API + PPT 图片生成 + FFmpeg 视频剪辑 + 字幕合成** 串联成一条流水线的 Python Agent。

> 输入一个知识点（例如"光合作用的原理"）→ 输出一支带配音和字幕的讲解短视频。

---

## 📐 架构总览

```
┌─────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ 1. 脚本生成  │ -> │ 2. TTS 配音   │ -> │ 3. PPT 图片  │ -> │ 4. FFmpeg合成 │ -> │ 5. 字幕嵌入   │
│  (LLM API)  │    │  (TTS API)   │    │ (Pillow绘图) │    │  (视频剪辑)   │    │  (硬字幕)     │
└─────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
       │                   │                   │                   │                   │
   script.json         narration.mp3      slide_001.png       clips/*.mp4         final.mp4
```

每个阶段都是独立模块,用 `pipeline.py` 串联,任一阶段失败可单独重试。

---

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
# 系统依赖:ffmpeg(已预装)
```

### 2. 配置 API Key

复制配置模板并填入你的密钥:

```bash
cp config/settings.example.yaml config/settings.yaml
# 编辑 config/settings.yaml
```

### 3. 一键生成视频

```bash
# 命令行方式
python -m src.cli --topic "光合作用的原理" --output output/photosynthesis.mp4

# 或 Python 代码方式
python -m src.cli --script examples/demo_script.json
```

---

## 📂 项目结构

```
knowledge-video-agent/
├── src/
│   ├── agents/
│   │   ├── script_agent.py     # 阶段1:调用大模型生成讲解脚本(结构化JSON)
│   │   ├── tts_agent.py        # 阶段2:调用TTS API生成配音音频
│   │   ├── slide_agent.py      # 阶段3:生成PPT风格图片
│   │   ├── video_agent.py      # 阶段4:FFmpeg合成视频片段
│   │   └── subtitle_agent.py   # 阶段5:生成并嵌入SRT字幕
│   ├── pipeline.py             # 流水线编排器(核心)
│   ├── cli.py                  # 命令行入口
│   └── utils.py                # 工具函数
├── config/
│   └── settings.example.yaml   # 配置模板
├── examples/
│   └── demo_script.json        # 示例脚本结构
├── assets/                     # 字体/背景等静态资源
├── output/                     # 生成的视频输出
├── requirements.txt
└── README.md
```

---

## 🔧 支持的服务商

| 模块        | 默认服务商          | 可替换为                     |
| ----------- | ------------------- | ---------------------------- |
| 大模型(LLM) | OpenAI兼容接口      | 通义千问/DeepSeek/Moonshot等 |
| TTS         | 阿里云语音合成      | OpenAI TTS/Azure/Edge TTS    |
| PPT图片     | Pillow本地绘制      | 可接DALL-E/Midjourney        |
| 视频合成    | FFmpeg(本地)        | -                            |
| 字幕        | FFmpeg subtitles滤镜| -                            |

所有API都做了抽象,替换服务商只需实现对应接口。

---

## 📋 脚本数据结构

整个流程以一个结构化 JSON 贯穿(见 `examples/demo_script.json`):

```json
{
  "topic": "光合作用的原理",
  "title": "3分钟搞懂光合作用",
  "segments": [
    {
      "id": 1,
      "heading": "什么是光合作用",
      "narration": "光合作用是植物利用光能...",
      "bullets": ["植物特有功能", "把光能转成化学能"],
      "duration": 12.5
    }
  ]
}
```

`duration` 由 TTS 返回的实际音频时长回填,确保画面与配音精准对齐。

---

## 🎯 落地建议

详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md),涵盖:本地运行 / Docker 部署 / 服务化(API封装)/ 批量生产。

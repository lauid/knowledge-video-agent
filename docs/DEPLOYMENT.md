# 🚀 部署与落地指南

本文件说明如何把 Knowledge Video Agent 从"能跑"变成"能用于生产"。

---

## 一、本地运行(最快体验)

```bash
# 1. 安装依赖
cd knowledge-video-agent
pip install -r requirements.txt
pip install edge-tts  # 免费TTS

# 2. 直接用示例脚本跑通(无需API key)
python -m src.cli --script examples/demo_script.json

# 3. 输出在 output/ 目录
```

> 用 edge-tts 可零成本跑通全流程,适合验证和开发。

---

## 二、接入真实大模型

编辑 `config/settings.yaml`:

```yaml
llm:
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"  # 通义千问
  # base_url: "https://api.deepseek.com/v1"                      # DeepSeek
  # base_url: "https://api.moonshot.cn/v1"                       # Moonshot
  api_key: "sk-your-real-key"
  model: "qwen-plus"   # 或 deepseek-chat / moonshot-v1-8k
```

所有 OpenAI 兼容接口都能直接用,无需改代码。

---

## 三、Docker 部署

### Dockerfile

```dockerfile
FROM python:3.11-slim

# 安装 ffmpeg
RUN apt-get update && apt-get install -y ffmpeg fonts-noto-cjk && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt edge-tts

COPY . .
VOLUME ["/app/output", "/app/config"]

ENTRYPOINT ["python", "-m", "src.cli"]
CMD ["--topic", "光合作用"]
```

### 构建与运行

```bash
docker build -t knowledge-video .
docker run --rm \
  -v $(pwd)/output:/app/output \
  -v $(pwd)/config/settings.yaml:/app/config/settings.yaml:ro \
  knowledge-video --topic "什么是区块链"
```

---

## 四、服务化(API 封装)

把流水线包成 FastAPI 服务,供前端/其他系统调用:

```python
# server.py
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
from src.pipeline import KnowledgeVideoPipeline
import uuid, os

app = FastAPI()
pipeline = KnowledgeVideoPipeline()

class VideoRequest(BaseModel):
    topic: str

class VideoResponse(BaseModel):
    task_id: str
    status: str

@app.post("/api/generate", response_model=VideoResponse)
async def generate(req: VideoRequest, bg: BackgroundTasks):
    task_id = str(uuid.uuid4())
    output = f"{task_id}.mp4"

    def run_task():
        pipeline.run(req.topic, output)

    bg.add_task(run_task)
    return {"task_id": task_id, "status": "processing"}

@app.get("/api/status/{task_id}")
async def status(task_id: str):
    path = os.path.join("output", f"{task_id}.mp4")
    if os.path.exists(path):
        return {"status": "done", "url": f"/videos/{task_id}.mp4"}
    return {"status": "processing"}
```

启动:`uvicorn server:app --host 0.0.0.0 --port 8000`

---

## 五、批量生产

```python
# batch.py
from src.pipeline import KnowledgeVideoPipeline

topics = ["光合作用", "牛顿三定律", "DNA复制", "通货膨胀", "区块链原理"]
pipeline = KnowledgeVideoPipeline()

for t in topics:
    try:
        pipeline.run(t)
    except Exception as e:
        print(f"❌ {t} 失败: {e}")
        continue
```

---

## 六、落地注意事项

| 关注点     | 建议                                                              |
| ---------- | ----------------------------------------------------------------- |
| 成本       | LLM按token计费,单条约0.01-0.1元;edge-tts免费;阿里云TTS约2元/万字 |
| 速度       | 单条约2-5分钟;可并发跑(注意API限流)                            |
| 中文字体   | Docker里装`fonts-noto-cjk`,否则字幕乱码                          |
| 视频质量   | 1080p默认;改`config`的`width/height`调整                         |
| 断点续跑   | 每阶段产出落盘,失败后删掉对应阶段产物重跑即可                    |
| 横屏/竖屏  | 改`slide`和`video`的宽高比即可(竖屏1080x1920)                    |
| AI配图     | `SlideAgent`中扩展`_generate_background`调用DALL-E/MJ            |
| 背景音乐   | 在`VideoAgent._concat_clips`后加一路音频混音                     |

---

## 七、监控与日志

建议接入结构化日志,记录每阶段耗时和失败点:

```python
import logging, json, time
logging.basicConfig(filename='agent.log', level=logging.INFO,
                    format='{"time":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s"}')
```

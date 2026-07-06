"""
阶段1: 脚本生成 Agent
调用大模型,把一个知识点转化为结构化讲解脚本(含分段、旁白文案、要点)
"""
import json
import re
import requests
from typing import Optional
from ..utils import save_json


# 系统提示词:约束大模型输出结构化JSON
SYSTEM_PROMPT = """你是一位资深的科普短视频脚本作家。用户会给你一个知识点,你需要把它拆解成一段3-5分钟的讲解视频脚本。

要求:
1. 内容准确、通俗、有吸引力,适合短视频传播
2. 开头要有钩子(抓住注意力)
3. 分成4-8个段落(segment),每段聚焦一个子主题
4. 每段包含:标题(heading)、口播文案(narration,口语化,适合朗读,80-150字)、要点(bullets,2-4个关键词)
5. 总时长控制在3-5分钟(按每秒4个字估算)

严格输出以下JSON格式,不要任何额外说明:
```json
{
  "topic": "知识点",
  "title": "视频标题(吸引人)",
  "segments": [
    {
      "id": 1,
      "heading": "段落标题",
      "narration": "这一段的口播文案...",
      "bullets": ["要点1", "要点2"]
    }
  ]
}
```"""


class ScriptAgent:
    """脚本生成Agent:知识点 -> 结构化脚本JSON"""

    def __init__(self, config: dict):
        self.llm_config = config["llm"]

    def generate(self, topic: str, output_path: Optional[str] = None) -> dict:
        """
        生成讲解脚本
        :param topic: 知识点,如"光合作用的原理"
        :param output_path: 脚本JSON保存路径
        :return: 脚本字典
        """
        print(f"  [ScriptAgent] 正在为「{topic}」生成脚本...")

        script = self._call_llm(topic)

        # 补充元信息
        script["topic"] = topic
        total_chars = sum(len(s["narration"]) for s in script["segments"])
        estimated_duration = total_chars / 4.0  # 粗估:每秒4字
        script["estimated_duration"] = round(estimated_duration, 1)

        # 给每个segment初始化duration(TTS阶段回填真实值)
        for seg in script["segments"]:
            seg.setdefault("duration", round(len(seg["narration"]) / 4.0, 1))

        if output_path:
            save_json(script, output_path)
            print(f"  [ScriptAgent] 脚本已保存: {output_path}")

        print(f"  [ScriptAgent] 完成: {len(script['segments'])}个段落,预计{script['estimated_duration']}秒")
        return script

    def _call_llm(self, topic: str) -> dict:
        """调用大模型API(OpenAI兼容格式)"""
        url = f"{self.llm_config['base_url']}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.llm_config['api_key']}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.llm_config["model"],
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"知识点:{topic}"},
            ],
            "temperature": self.llm_config.get("temperature", 0.7),
            "max_tokens": self.llm_config.get("max_tokens", 4000),
            "response_format": {"type": "json_object"},
        }

        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

        return self._parse_json(content)

    def _parse_json(self, content: str) -> dict:
        """从大模型回复中提取JSON(兼容带```json```包裹的情况)"""
        # 尝试提取 ```json ... ``` 块
        match = re.search(r"```json\s*(.*?)\s*```", content, re.DOTALL)
        if match:
            content = match.group(1)
        # 尝试直接解析
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # 最后尝试:找到第一个{和最后一个}
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1:
                return json.loads(content[start : end + 1])
            raise ValueError(f"无法解析大模型输出的JSON: {content[:200]}")

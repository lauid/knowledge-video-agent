"""
阶段1: 脚本生成 Agent
调用大模型,把一个知识点或GitHub仓库转化为结构化讲解脚本(含分段、旁白文案、要点)
支持两种输入源:
  - 知识点(topic):如"光合作用的原理"
  - GitHub仓库(repo_url):如"https://github.com/alchaincyf/nuwa-skill"
"""
import json
import re
import requests
from typing import Optional
from ..utils import save_json


# 知识点模式的系统提示词
SYSTEM_PROMPT_TOPIC = """你是一位资深的科普短视频脚本作家。用户会给你一个知识点,你需要把它拆解成一段3-5分钟的讲解视频脚本。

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
  "source_type": "topic",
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

# GitHub仓库模式的系统提示词
SYSTEM_PROMPT_REPO = """你是一位资深的代码讲解短视频脚本作家。用户会给你一个GitHub仓库的信息(README、目录结构、核心代码片段),你需要把它拆解成一段3-5分钟的代码讲解视频脚本。

要求:
1. 聚焦核心功能和设计思路,不要逐行讲解代码
2. 讲"为什么这样做"和"关键实现原理",而不是"这段代码做了什么"
3. 开头要有钩子(为什么这个项目值得关注)
4. 分成4-8个段落(segment),每段聚焦一个子主题(如:项目定位、核心架构、关键实现、使用场景等)
5. 每段包含:标题(heading)、口播文案(narration,口语化,适合朗读,80-150字)、要点(bullets,2-4个关键词)
6. 适当在bullets中标注代码片段引用,格式如 "核心代码: src/xxx.py"
7. 总时长控制在3-5分钟(按每秒4个字估算)

严格输出以下JSON格式,不要任何额外说明:
```json
{
  "topic": "仓库主题",
  "title": "视频标题(吸引人)",
  "source_type": "github_repo",
  "repo_url": "仓库URL",
  "segments": [
    {
      "id": 1,
      "heading": "段落标题",
      "narration": "这一段的口播文案...",
      "bullets": ["要点1", "核心代码: src/main.py"]
    }
  ]
}
```"""


class ScriptAgent:
    """脚本生成Agent:知识点/GitHub仓库 -> 结构化脚本JSON"""

    def __init__(self, config: dict):
        self.llm_config = config["llm"]
        self.max_retries = 3

    def generate(self, topic: str, output_path: Optional[str] = None,
                 enhanced_prompt: Optional[str] = None,
                 source_type: str = "topic") -> dict:
        """
        生成讲解脚本

        Args:
            topic: 知识点或仓库主题,如"光合作用的原理"或"nuwa-skill"
            output_path: 脚本JSON保存路径
            enhanced_prompt: GitHubAgent提供的增强版prompt(用于repo模式)
            source_type: "topic" 或 "github_repo"
        """
        print(f"  [ScriptAgent] 正在为「{topic}」生成脚本 (source_type={source_type})...")

        # 选择系统提示词
        system_prompt = SYSTEM_PROMPT_REPO if source_type == "github_repo" else SYSTEM_PROMPT_TOPIC

        # 构建用户消息
        if enhanced_prompt:
            user_message = enhanced_prompt
        else:
            user_message = f"知识点:{topic}"

        # 调用LLM(带重试)
        script = self._call_llm_with_retry(system_prompt, user_message)

        # 补充元信息
        script["topic"] = topic
        script["source_type"] = source_type
        total_chars = sum(len(s["narration"]) for s in script["segments"])
        estimated_duration = total_chars / 4.0  # 粗估:每秒4字
        script["estimated_duration"] = round(estimated_duration, 1)

        # 给每个segment初始化duration(TTS阶段回填真实值)
        for seg in script["segments"]:
            seg.setdefault("duration", round(len(seg["narration"]) / 4.0, 1))

        # Pydantic 校验
        self._validate_script(script)

        if output_path:
            save_json(script, output_path)
            print(f"  [ScriptAgent] 脚本已保存: {output_path}")

        print(f"  [ScriptAgent] 完成: {len(script['segments'])}个段落,预计{script['estimated_duration']}秒")
        return script

    def _call_llm_with_retry(self, system_prompt: str, user_message: str) -> dict:
        """调用大模型API(带重试机制)"""
        for attempt in range(1, self.max_retries + 1):
            try:
                return self._call_llm(system_prompt, user_message)
            except (json.JSONDecodeError, ValueError, requests.exceptions.RequestException) as e:
                print(f"  [ScriptAgent] 第{attempt}次尝试失败: {e}")
                if attempt == self.max_retries:
                    raise RuntimeError(f"LLM调用失败,已重试{self.max_retries}次: {e}")
        raise RuntimeError("LLM调用失败")

    def _call_llm(self, system_prompt: str, user_message: str) -> dict:
        """调用大模型API(OpenAI兼容格式)"""
        url = f"{self.llm_config['base_url']}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.llm_config['api_key']}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.llm_config["model"],
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "temperature": self.llm_config.get("temperature", 0.7),
            "max_tokens": self.llm_config.get("max_tokens", 4000),
            "response_format": {"type": "json_object"},
        }

        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

        return self._parse_json(content)

    def _validate_script(self, script: dict):
        """Pydantic校验脚本结构"""
        try:
            from pydantic import BaseModel, Field
            from typing import List as PydanticList

            class Segment(BaseModel):
                id: int
                heading: str
                narration: str = Field(min_length=10)
                bullets: PydanticList[str] = Field(min_length=1)
                duration: Optional[float] = None

            class Script(BaseModel):
                topic: str
                title: str
                source_type: str = "topic"
                segments: PydanticList[Segment] = Field(min_length=2)

            Script(**script)  # 校验
            print("  [ScriptAgent] Pydantic校验通过")
        except Exception as e:
            print(f"  [ScriptAgent] Pydantic校验警告(不阻断): {e}")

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

"""
阶段3.5: AI 配图生成 Agent
为每个segment生成一张主题配图,嵌入幻灯片右侧插图区。
流程: LLM把segment内容转成英文绘图提示词 -> 调用文生图API -> 下载图片到本地
"""
import os
import re
import json
import requests
from typing import List, Optional
from ..utils import ensure_dir


# 提示词生成的系统提示(让大模型把中文段落转成英文绘图prompt)
ILLUST_PROMPT_SYSTEM = """你是一位AI绘画提示词工程师。用户会给你一段科普视频的段落信息(标题、口播文案、要点),你需要为这一段生成一个适合做幻灯片插图的英文提示词。

要求:
1. 插图要直观体现该段落的科学概念,适合知识科普
2. 风格统一:扁平化插画风格(flat illustration)、科技感、配色和谐
3. 不要出现文字、字母、数字(纯图形插画)
4. 提示词50-80个英文单词,描述具体画面
5. 末尾追加风格统一词:", flat illustration style, science infographic, clean background, vibrant colors, no text, no letters, high quality, 4k"

只输出提示词本身,不要任何解释。"""


class IllustrationAgent:
    """AI配图生成Agent"""

    def __init__(self, config: dict):
        self.llm_config = config["llm"]
        self.slide_cfg = config.get("slide", {})

    def generate_all(self, script: dict, output_dir: str) -> List[Optional[str]]:
        """
        为每段生成配图
        :return: 本地图片路径列表(与segments等长,失败的为None)
        """
        ensure_dir(output_dir)
        paths = []

        for seg in script["segments"]:
            print(f"  [IllustrationAgent] 生成第{seg['id']}段配图...")
            try:
                prompt = self._make_prompt(seg)
                img_path = os.path.join(output_dir, f"illustration_{seg['id']:03d}.png")
                self._generate_image(prompt, img_path)
                paths.append(img_path)
                print(f"    提示词: {prompt[:80]}...")
            except Exception as e:
                print(f"    ⚠️ 配图生成失败,跳过: {e}")
                paths.append(None)

        success = sum(1 for p in paths if p)
        print(f"  [IllustrationAgent] 完成: {success}/{len(paths)}张配图成功")
        return paths

    def _make_prompt(self, segment: dict) -> str:
        """调用LLM把段落转成英文绘图提示词"""
        user_msg = (
            f"标题: {segment['heading']}\n"
            f"文案: {segment['narration']}\n"
            f"要点: {', '.join(segment.get('bullets', []))}"
        )

        url = f"{self.llm_config['base_url']}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.llm_config['api_key']}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.llm_config["model"],
            "messages": [
                {"role": "system", "content": ILLUST_PROMPT_SYSTEM},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.8,
            "max_tokens": 300,
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()

    def _generate_image(self, prompt: str, output_path: str):
        """
        调用文生图API生成图片。
        优先用沙箱内置的ImageGen工具;若配置了外部API则用外部。
        这里留接口,实际由pipeline层通过依赖注入调用(见pipeline.py)。
        """
        raise NotImplementedError(
            "图片生成由pipeline层注入image_gen_fn实现,这样可灵活切换ImageGen/DALL-E/SD"
        )

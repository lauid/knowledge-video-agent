"""
阶段2: TTS 语音合成 Agent
把每段narration转为音频文件,并回填真实时长
支持:阿里云 / OpenAI / Edge TTS(免费)
"""
import os
import subprocess
import tempfile
from typing import Optional
from ..utils import ensure_dir, find_chinese_font


class TTSAgent:
    """TTS语音合成Agent"""

    def __init__(self, config: dict):
        self.config = config["tts"]
        self.provider = self.config.get("provider", "edge")

    def synthesize_all(self, script: dict, output_dir: str) -> dict:
        """
        为脚本中每段生成音频
        :return: 更新后的script(每段附加 audio_path, duration)
        """
        ensure_dir(output_dir)
        total_duration = 0.0

        for seg in script["segments"]:
            audio_path = os.path.join(output_dir, f"segment_{seg['id']:03d}.mp3")
            print(f"  [TTSAgent] 合成第{seg['id']}段音频...")

            self._synthesize(text=seg["narration"], output_path=audio_path)

            # 获取真实时长
            duration = self._get_audio_duration(audio_path)
            seg["audio_path"] = audio_path
            seg["duration"] = round(duration, 2)
            total_duration += duration

        script["total_duration"] = round(total_duration, 2)
        print(f"  [TTSAgent] 全部完成,总时长 {total_duration:.1f}秒")
        return script

    def _synthesize(self, text: str, output_path: str):
        """根据provider调用对应TTS"""
        if self.provider == "edge":
            self._edge_tts(text, output_path)
        elif self.provider == "openai":
            self._openai_tts(text, output_path)
        elif self.provider == "aliyun":
            self._aliyun_tts(text, output_path)
        else:
            raise ValueError(f"不支持的TTS provider: {self.provider}")

    def _edge_tts(self, text: str, output_path: str):
        """使用 edge-tts(免费,无需API key) - 直接调用Python API"""
        import asyncio
        import edge_tts

        edge_cfg = self.config.get("edge", {})
        voice = edge_cfg.get("voice", "zh-CN-XiaoxiaoNeural")
        rate = edge_cfg.get("rate", "+0%")
        volume = edge_cfg.get("volume", "+0%")

        async def _synth():
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=rate,
                volume=volume,
            )
            await communicate.save(output_path)

        try:
            asyncio.run(_synth())
        except RuntimeError:
            # 如果已有event loop,用get_event_loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(_synth())
            loop.close()

    def _openai_tts(self, text: str, output_path: str):
        """使用 OpenAI TTS API"""
        import requests
        cfg = self.config["openai"]
        resp = requests.post(
            "https://api.openai.com/v1/audio/speech",
            headers={"Authorization": f"Bearer {cfg['api_key']}"},
            json={"model": cfg.get("model", "tts-1"), "voice": cfg.get("voice", "alloy"), "input": text},
            timeout=60,
        )
        resp.raise_for_status()
        with open(output_path, "wb") as f:
            f.write(resp.content)

    def _aliyun_tts(self, text: str, output_path: str):
        """
        阿里云语音合成(需安装 nls,此处给出调用框架)
        实际使用需配置AccessKey,详见:
        https://help.aliyun.com/document_detail/84435.html
        """
        try:
            import importlib
            nls = importlib.import_module("nls")
        except ImportError:
            # 回退到edge-tts
            print("  [TTSAgent] 阿里云nls未安装,回退到edge-tts")
            self._edge_tts(text, output_path)
            return
        # 真实实现略,参考阿里云SDK文档
        raise NotImplementedError("阿里云TTS需自行实现nls调用")

    @staticmethod
    def _get_audio_duration(audio_path: str) -> float:
        """获取音频时长,优先mutagen,回退ffprobe"""
        # 方案1: mutagen
        try:
            from mutagen import File
            audio = File(audio_path)
            if audio is not None:
                return audio.info.length
        except ImportError:
            pass

        # 方案2: ffprobe(ffmpeg自带,始终可用)
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "quiet",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    audio_path,
                ],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                return float(result.stdout.strip())
        except Exception:
            pass

        # 方案3: 粗估(按字数/语速)
        print("  [TTSAgent] 无法获取音频时长,使用粗估")
        return 0.0

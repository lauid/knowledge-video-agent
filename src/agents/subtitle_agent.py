"""
阶段5: 字幕生成与嵌入 Agent
根据每段narration和对应时长,生成SRT字幕并嵌入视频(硬字幕)
"""
import os
import subprocess
import textwrap
from typing import List
from ..utils import ensure_dir, seconds_to_ass_timestamp, find_chinese_font


class SubtitleAgent:
    """字幕生成与嵌入Agent"""

    def __init__(self, config: dict):
        sub_cfg = config.get("subtitle", {})
        self.font_size = sub_cfg.get("font_size", 42)
        self.font_color = sub_cfg.get("font_color", "&HFFFFFF&")
        self.outline_color = sub_cfg.get("outline_color", "&H000000&")
        self.outline_width = sub_cfg.get("outline_width", 2)
        self.position = sub_cfg.get("position", "bottom")
        self.margin_v = sub_cfg.get("margin_v", 60)
        self.font_path = sub_cfg.get("font_path") or find_chinese_font()

    def generate_srt(self, script: dict, output_path: str) -> str:
        """根据segment的narration和duration生成SRT字幕"""
        ensure_dir(os.path.dirname(output_path))

        lines = []
        idx = 1
        current_time = 0.0

        for seg in script["segments"]:
            narration = seg["narration"]
            duration = seg["duration"]

            # 把narration按约15字一段切分,均匀分配时间
            chunks = textwrap.wrap(narration, width=15) or [narration]
            seg_duration = duration / len(chunks)

            for chunk in chunks:
                start = current_time
                end = current_time + seg_duration
                lines.append(str(idx))
                lines.append(f"{self._srt_time(start)} --> {self._srt_time(end)}")
                lines.append(chunk)
                lines.append("")
                idx += 1
                current_time = end

        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        print(f"  [SubtitleAgent] SRT字幕已生成: {output_path}")
        return output_path

    def burn_into_video(self, video_path: str, srt_path: str, output_path: str):
        """把SRT字幕硬烧进视频"""
        # 用subtitles滤镜,需注意路径转义(Windows用\\\\,Linux用/)
        escaped = srt_path.replace("\\", "/").replace(":", "\\:")

        # 字幕样式通过force_style控制(ASS格式)
        alignment = 2 if self.position == "bottom" else 8  # 2=底部居中,8=顶部居中
        style = (
            f"FontName={self._font_name()},"
            f"FontSize={self.font_size},"
            f"PrimaryColour={self.font_color},"
            f"OutlineColour={self.outline_color},"
            f"Outline={self.outline_width},"
            f"Alignment={alignment},"
            f"MarginV={self.margin_v}"
        )

        # 探测可用编码器
        venc = "libx264"
        try:
            probe = subprocess.run(
                ["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True
            )
            if "libx264" not in probe.stdout:
                venc = "libopenh264" if "libopenh264" in probe.stdout else "mpeg4"
        except Exception:
            pass

        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-vf", f"subtitles='{escaped}':force_style='{style}'",
            "-c:a", "copy",
            "-c:v", venc, "-pix_fmt", "yuv420p",
            output_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            raise RuntimeError(f"字幕嵌入失败: {result.stderr[-500:]}")

        print(f"  [SubtitleAgent] 字幕已嵌入: {output_path}")
        return output_path

    @staticmethod
    def _srt_time(seconds: float) -> str:
        """SRT时间格式: 00:00:01,500"""
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms = int((seconds - int(seconds)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    def _font_name(self) -> str:
        """从字体路径提取字体名(给ASS用)"""
        if not self.font_path:
            return "Arial"
        return os.path.splitext(os.path.basename(self.font_path))[0]

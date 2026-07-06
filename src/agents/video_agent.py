"""
阶段4: 视频合成 Agent
用 FFmpeg 把每张幻灯片 + 对应音频 合成一个视频片段,最后拼接
"""
import os
import subprocess
from typing import List
from ..utils import ensure_dir


class VideoAgent:
    """视频合成Agent:图片+音频 -> 视频片段 -> 拼接"""

    def __init__(self, config: dict):
        video_cfg = config["video"]
        self.fps = video_cfg.get("fps", 30)
        self.transition = video_cfg.get("transition", "fade")
        self.transition_duration = video_cfg.get("transition_duration", 0.5)
        self.width = video_cfg.get("output_width", 1920)
        self.height = video_cfg.get("output_height", 1080)
        self.video_encoder = self._detect_encoder()

    @staticmethod
    def _detect_encoder() -> str:
        """自动探测可用的H.264编码器(优先libx264,回退libopenh264)"""
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True
        )
        encoders = result.stdout
        for enc in ["libx264", "libopenh264", "h264_vaapi", "mpeg4"]:
            if enc in encoders:
                return enc
        return "mpeg4"

    def compose(self, script: dict, output_dir: str, final_path: str) -> str:
        """
        合成最终视频
        :return: 最终视频路径
        """
        ensure_dir(output_dir)
        clips_dir = ensure_dir(os.path.join(output_dir, "clips"))

        # 1. 每段:图片+音频 -> 单个视频片段
        clip_paths = []
        for seg in script["segments"]:
            clip_path = os.path.join(clips_dir, f"clip_{seg['id']:03d}.mp4")
            print(f"  [VideoAgent] 合成第{seg['id']}段视频片段...")
            self._make_clip(seg["slide_path"], seg["audio_path"], seg["duration"], clip_path)
            clip_paths.append(clip_path)

        # 2. 拼接所有片段
        print(f"  [VideoAgent] 拼接 {len(clip_paths)} 个片段...")
        self._concat_clips(clip_paths, final_path)

        print(f"  [VideoAgent] 视频合成完成: {final_path}")
        return final_path

    def _make_clip(self, image_path: str, audio_path: str, duration: float, output_path: str):
        """单张图片 + 音频 -> 视频片段(带淡入淡出)"""
        tf = self.transition_duration

        # 用滤镜:图片缩放适配 + 淡入淡出
        vf = (
            f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,"
            f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2,"
            f"fade=t=in:st=0:d={tf},fade=t=out:st={max(0, duration - tf):.2f}:d={tf}"
        )

        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", image_path,         # 输入:循环图片
            "-i", audio_path,                         # 输入:音频
            "-c:v", self.video_encoder, "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-vf", vf,
            "-r", str(self.fps),
            "-t", f"{duration:.2f}",                  # 时长=音频时长
            "-shortest",
            output_path,
        ]
        # libx264专属优化参数,其他编码器不支持
        if self.video_encoder == "libx264":
            cmd.insert(cmd.index("-c:v") + 2, "-tune")
            cmd.insert(cmd.index("-tune") + 1, "stillimage")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg片段合成失败: {result.stderr[-500:]}")

    def _concat_clips(self, clip_paths: List[str], output_path: str):
        """拼接多个视频片段"""
        # 生成concat列表文件
        list_file = os.path.join(os.path.dirname(output_path), "concat_list.txt")
        with open(list_file, "w", encoding="utf-8") as f:
            for p in clip_paths:
                f.write(f"file '{os.path.abspath(p)}'\n")

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", list_file,
            "-c", "copy",
            output_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            # concat copy有时因编码不一致失败,回退到重编码
            print("  [VideoAgent] 直接拼接失败,回退到重编码...")
            cmd_reencode = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", list_file,
                "-c:v", self.video_encoder, "-c:a", "aac", "-pix_fmt", "yuv420p",
                output_path,
            ]
            result = subprocess.run(cmd_reencode, capture_output=True, text=True, timeout=600)
            if result.returncode != 0:
                raise RuntimeError(f"视频拼接失败: {result.stderr[-500:]}")

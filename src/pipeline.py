"""
流水线编排器:串联6个阶段
脚本生成 -> TTS -> AI配图 -> PPT图片(含配图) -> 视频合成 -> 字幕嵌入

image_gen_fn 通过依赖注入传入,使配图生成可灵活切换:
  - 沙箱环境:用 ImageGen 工具
  - 生产环境:用 DALL-E / Stable Diffusion / 其他
"""
import os
import time
from typing import Callable, Optional
from .agents.script_agent import ScriptAgent
from .agents.tts_agent import TTSAgent
from .agents.illustration_agent import IllustrationAgent
from .agents.slide_agent import SlideAgent
from .agents.video_agent import VideoAgent
from .agents.subtitle_agent import SubtitleAgent
from .utils import load_config, ensure_dir, save_json, load_json


# 图片生成函数签名: (prompt, output_path) -> output_path
ImageGenFn = Callable[[str, str], str]


class KnowledgeVideoPipeline:
    """知识点 -> 视频 全流程编排"""

    def __init__(self, config_path: str = "config/settings.yaml",
                 image_gen_fn: Optional[ImageGenFn] = None):
        """
        :param image_gen_fn: 可选的图片生成函数 (prompt, output_path) -> path
                             传入则启用AI配图(方案E),不传则纯CSS排版(方案B)
        """
        self.config = load_config(config_path)
        self.work_dir = self.config["paths"]["work_dir"]
        self.final_dir = self.config["paths"]["final_dir"]
        self.image_gen_fn = image_gen_fn  # 依赖注入
        ensure_dir(self.work_dir)
        ensure_dir(self.final_dir)

    def run(self, topic: str, output_filename: str = None) -> str:
        """完整执行流水线(从知识点开始)"""
        start_time = time.time()
        print("=" * 60)
        print(f"🎬 开始生成视频: {topic}")
        print("=" * 60)

        task_dir = ensure_dir(os.path.join(self.work_dir, self._safe_name(topic)))
        audio_dir = os.path.join(task_dir, "audio")
        slide_dir = os.path.join(task_dir, "slides")
        illus_dir = os.path.join(task_dir, "illustrations")

        # ---- 阶段1: 脚本生成 ----
        print("\n📝 [1/6] 脚本生成")
        script_path = os.path.join(task_dir, "script.json")
        script = ScriptAgent(self.config).generate(topic, script_path)

        # ---- 阶段2: TTS配音 ----
        print("\n🔊 [2/6] TTS语音合成")
        script = TTSAgent(self.config).synthesize_all(script, audio_dir)
        save_json(script, script_path)

        # ---- 阶段3: AI配图生成(如启用) ----
        illustration_paths = None
        if self.image_gen_fn:
            print("\n🎨 [3/6] AI配图生成")
            illustration_paths = self._generate_illustrations(script, illus_dir)
        else:
            print("\n⏭️ [3/6] 跳过AI配图(未提供image_gen_fn)")

        # ---- 阶段4: PPT图片(含配图) ----
        print("\n🖼️ [4/6] PPT图片生成")
        script = SlideAgent(self.config).generate_all(script, slide_dir, illustration_paths)

        # ---- 阶段5: 视频合成 ----
        print("\n🎞️ [5/6] FFmpeg视频合成")
        if not output_filename:
            output_filename = f"{self._safe_name(topic)}.mp4"
        video_no_sub = os.path.join(task_dir, "video_no_subtitle.mp4")
        final_path = os.path.join(self.final_dir, output_filename)
        VideoAgent(self.config).compose(script, task_dir, video_no_sub)

        # ---- 阶段6: 字幕嵌入 ----
        print("\n💬 [6/6] 字幕生成与嵌入")
        srt_path = os.path.join(task_dir, "subtitle.srt")
        SubtitleAgent(self.config).generate_srt(script, srt_path)
        SubtitleAgent(self.config).burn_into_video(video_no_sub, srt_path, final_path)

        elapsed = time.time() - start_time
        print("\n" + "=" * 60)
        print(f"✅ 完成! 耗时 {elapsed:.1f}秒")
        print(f"📹 最终视频: {final_path}")
        print(f"📊 视频时长: {script.get('total_duration', 0):.1f}秒")
        print("=" * 60)
        return final_path

    def run_from_script(self, script_path: str, output_filename: str = None) -> str:
        """从已有脚本JSON开始执行(跳过阶段1)"""
        script = load_json(script_path)
        return self._run_from_script_dict(script, output_filename)

    def _run_from_script_dict(self, script: dict, output_filename: str) -> str:
        """内部:从script字典执行阶段2-6"""
        start_time = time.time()
        topic = script["topic"]
        print("=" * 60)
        print(f"🎬 从脚本开始生成视频: {topic}")
        print("=" * 60)

        task_dir = ensure_dir(os.path.join(self.work_dir, self._safe_name(topic)))
        audio_dir = os.path.join(task_dir, "audio")
        slide_dir = os.path.join(task_dir, "slides")
        illus_dir = os.path.join(task_dir, "illustrations")

        print("\n🔊 [2/6] TTS语音合成")
        script = TTSAgent(self.config).synthesize_all(script, audio_dir)

        illustration_paths = None
        if self.image_gen_fn:
            print("\n🎨 [3/6] AI配图生成")
            illustration_paths = self._generate_illustrations(script, illus_dir)
        else:
            print("\n⏭️ [3/6] 跳过AI配图(未提供image_gen_fn)")

        print("\n🖼️ [4/6] PPT图片生成")
        script = SlideAgent(self.config).generate_all(script, slide_dir, illustration_paths)

        print("\n🎞️ [5/6] FFmpeg视频合成")
        if not output_filename:
            output_filename = f"{self._safe_name(topic)}.mp4"
        video_no_sub = os.path.join(task_dir, "video_no_subtitle.mp4")
        final_path = os.path.join(self.final_dir, output_filename)
        VideoAgent(self.config).compose(script, task_dir, video_no_sub)

        print("\n💬 [6/6] 字幕生成与嵌入")
        srt_path = os.path.join(task_dir, "subtitle.srt")
        SubtitleAgent(self.config).generate_srt(script, srt_path)
        SubtitleAgent(self.config).burn_into_video(video_no_sub, srt_path, final_path)

        elapsed = time.time() - start_time
        print(f"\n✅ 完成! 耗时 {elapsed:.1f}秒 → {final_path}")
        return final_path

    def _generate_illustrations(self, script: dict, output_dir: str) -> list:
        """
        为每段生成AI配图
        用IllustrationAgent生成提示词,用注入的image_gen_fn生成图片
        """
        agent = IllustrationAgent(self.config)
        paths = []
        ensure_dir(output_dir)

        for seg in script["segments"]:
            print(f"  [IllustrationAgent] 生成第{seg['id']}段配图...")
            try:
                prompt = agent._make_prompt(seg)
                img_path = os.path.join(output_dir, f"illustration_{seg['id']:03d}.png")
                self.image_gen_fn(prompt, img_path)
                paths.append(img_path)
                print(f"    ✓ 提示词: {prompt[:80]}...")
            except Exception as e:
                print(f"    ⚠️ 配图生成失败,跳过: {e}")
                paths.append(None)

        success = sum(1 for p in paths if p)
        print(f"  [IllustrationAgent] 完成: {success}/{len(paths)}张配图成功")
        return paths

    @staticmethod
    def _safe_name(name: str) -> str:
        """生成安全的文件名"""
        import re
        safe = re.sub(r"[^\w\u4e00-\u9fff-]", "_", name)[:50]
        return safe or "output"

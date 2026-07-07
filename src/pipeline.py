"""
流水线编排器:串联6个阶段
脚本生成 -> TTS -> AI配图 -> PPT图片(含配图) -> 视频合成 -> 字幕嵌入

支持两种输入源:
  - 知识点(topic):如"光合作用的原理"
  - GitHub仓库(repo_url):如"https://github.com/alchaincyf/nuwa-skill"

image_gen_fn 通过依赖注入传入,使配图生成可灵活切换:
  - 沙箱环境:用 ImageGen 工具
  - 生产环境:用 DALL-E / Stable Diffusion / 其他

进度持久化: 每阶段完成后写 progress.json,支持断点续跑。
"""
import os
import time
from typing import Callable, Optional
from .agents.script_agent import ScriptAgent
from .agents.github_agent import GitHubAgent
from .agents.tts_agent import TTSAgent
from .agents.illustration_agent import IllustrationAgent
from .agents.slide_agent import SlideAgent
from .agents.video_agent import VideoAgent
from .agents.subtitle_agent import SubtitleAgent
from .utils import (
    load_config, ensure_dir, save_json, load_json,
    save_progress, load_progress, get_last_completed_stage,
)


# 图片生成函数签名: (prompt, output_path) -> output_path
ImageGenFn = Callable[[str, str], str]


class KnowledgeVideoPipeline:
    """知识点/GitHub仓库 -> 视频 全流程编排"""

    def __init__(self, config_path: str = "config/settings.yaml",
                 image_gen_fn: Optional[ImageGenFn] = None):
        """
        :param image_gen_fn: 可选的图片生成函数 (prompt, output_path) -> path
                             传入则启用AI配图,不传则纯CSS排版
        """
        self.config = load_config(config_path)
        self.work_dir = self.config["paths"]["work_dir"]
        self.final_dir = self.config["paths"]["final_dir"]
        self.image_gen_fn = image_gen_fn  # 依赖注入
        ensure_dir(self.work_dir)
        ensure_dir(self.final_dir)

    def run(self, topic: str, output_filename: str = None,
            resume: bool = False) -> str:
        """完整执行流水线(从知识点开始)"""
        start_time = time.time()
        print("=" * 60)
        print(f"🎬 开始生成视频: {topic}")
        print("=" * 60)

        task_dir = ensure_dir(os.path.join(self.work_dir, self._safe_name(topic)))
        script_path = os.path.join(task_dir, "script.json")
        audio_dir = os.path.join(task_dir, "audio")
        slide_dir = os.path.join(task_dir, "slides")
        illus_dir = os.path.join(task_dir, "illustrations")

        # 断点续跑: 检查进度
        if resume:
            last_stage = get_last_completed_stage(task_dir)
            if last_stage:
                print(f"  [Pipeline] 断点续跑,上次完成到: {last_stage}")
                # 如果脚本已生成,直接加载
                if os.path.exists(script_path):
                    script = load_json(script_path)
                    return self._run_remaining(script, task_dir, script_path,
                                               audio_dir, slide_dir, illus_dir,
                                               output_filename, start_time, last_stage)
            else:
                print("  [Pipeline] 无进度记录,从头开始")

        # ---- 阶段1: 脚本生成 ----
        print("\n📝 [1/6] 脚本生成")
        script = ScriptAgent(self.config).generate(topic, script_path)
        save_progress(task_dir, "script_generated")

        # ---- 阶段2-6 ----
        return self._run_remaining(script, task_dir, script_path,
                                   audio_dir, slide_dir, illus_dir,
                                   output_filename, start_time, None)

    def run_from_repo(self, repo_url: str, output_filename: str = None,
                      resume: bool = False) -> str:
        """
        从GitHub仓库URL开始执行流水线
        先用GitHubAgent抓取仓库信息,再用ScriptAgent生成代码讲解脚本
        """
        start_time = time.time()
        print("=" * 60)
        print(f"🎬 开始从GitHub仓库生成视频: {repo_url}")
        print("=" * 60)

        # 抓取仓库信息
        print("\n🔍 [0/6] GitHub仓库信息抓取")
        github_agent = GitHubAgent(self.config)
        repo_info = github_agent.fetch_repo_info(repo_url)

        # 生成增强版prompt
        enhanced_prompt = github_agent.build_enhanced_prompt(repo_info)
        topic = f"{repo_info['owner']}/{repo_info['repo']}"

        task_dir = ensure_dir(os.path.join(self.work_dir, self._safe_name(topic)))
        script_path = os.path.join(task_dir, "script.json")
        audio_dir = os.path.join(task_dir, "audio")
        slide_dir = os.path.join(task_dir, "slides")
        illus_dir = os.path.join(task_dir, "illustrations")

        # 保存仓库信息
        repo_info_path = os.path.join(task_dir, "repo_info.json")
        save_json(repo_info, repo_info_path)

        # 断点续跑
        if resume:
            last_stage = get_last_completed_stage(task_dir)
            if last_stage == "script_generated" or last_stage:
                if os.path.exists(script_path):
                    script = load_json(script_path)
                    return self._run_remaining(script, task_dir, script_path,
                                               audio_dir, slide_dir, illus_dir,
                                               output_filename, start_time, last_stage)

        # ---- 阶段1: 脚本生成(GitHub模式) ----
        print("\n📝 [1/6] 脚本生成(代码讲解模式)")
        script = ScriptAgent(self.config).generate(
            topic=topic,
            output_path=script_path,
            enhanced_prompt=enhanced_prompt,
            source_type="github_repo",
        )
        script["repo_url"] = repo_url
        save_json(script, script_path)
        save_progress(task_dir, "script_generated")

        # ---- 阶段2-6 ----
        return self._run_remaining(script, task_dir, script_path,
                                   audio_dir, slide_dir, illus_dir,
                                   output_filename, start_time, None)

    def _run_remaining(self, script: dict, task_dir: str, script_path: str,
                       audio_dir: str, slide_dir: str, illus_dir: str,
                       output_filename: Optional[str], start_time: float,
                       last_completed: Optional[str]) -> str:
        """执行阶段2-6(支持断点续跑)"""
        topic = script["topic"]

        # 判断从哪个阶段开始续跑
        stages = ["tts_synthesized", "illustrations_done", "slides_generated",
                   "video_composed", "subtitle_embedded"]
        start_from = 2  # 默认从阶段2开始
        if last_completed:
            idx = stages.index(last_completed) if last_completed in stages else -1
            start_from = idx + 3  # +2(偏移) +1(下一个)

        # ---- 阶段2: TTS配音 ----
        if start_from <= 2:
            print("\n🔊 [2/6] TTS语音合成")
            script = TTSAgent(self.config).synthesize_all(script, audio_dir)
            save_json(script, script_path)
            save_progress(task_dir, "tts_synthesized")

        # ---- 阶段3: AI配图生成(如启用) ----
        illustration_paths = None
        if start_from <= 3:
            if self.image_gen_fn:
                print("\n🎨 [3/6] AI配图生成")
                illustration_paths = self._generate_illustrations(script, illus_dir)
                save_progress(task_dir, "illustrations_done")
            else:
                print("\n⏭️ [3/6] 跳过AI配图(未提供image_gen_fn)")

        # ---- 阶段4: PPT图片(含配图) ----
        if start_from <= 4:
            print("\n🖼️ [4/6] PPT图片生成")
            script = SlideAgent(self.config).generate_all(script, slide_dir, illustration_paths)
            save_json(script, script_path)
            save_progress(task_dir, "slides_generated")

        # ---- 阶段5: 视频合成 ----
        if start_from <= 5:
            print("\n🎞️ [5/6] FFmpeg视频合成")
            if not output_filename:
                output_filename = f"{self._safe_name(topic)}.mp4"
            video_no_sub = os.path.join(task_dir, "video_no_subtitle.mp4")
            final_path = os.path.join(self.final_dir, output_filename)
            VideoAgent(self.config).compose(script, task_dir, video_no_sub)
            save_progress(task_dir, "video_composed")

        # ---- 阶段6: 字幕嵌入 ----
        if start_from <= 6:
            print("\n💬 [6/6] 字幕生成与嵌入")
            if not output_filename:
                output_filename = f"{self._safe_name(topic)}.mp4"
            video_no_sub = os.path.join(task_dir, "video_no_subtitle.mp4")
            final_path = os.path.join(self.final_dir, output_filename)
            srt_path = os.path.join(task_dir, "subtitle.srt")
            SubtitleAgent(self.config).generate_srt(script, srt_path)
            SubtitleAgent(self.config).burn_into_video(video_no_sub, srt_path, final_path)
            save_progress(task_dir, "subtitle_embedded")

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
        topic = script["topic"]
        start_time = time.time()

        task_dir = ensure_dir(os.path.join(self.work_dir, self._safe_name(topic)))
        audio_dir = os.path.join(task_dir, "audio")
        slide_dir = os.path.join(task_dir, "slides")
        illus_dir = os.path.join(task_dir, "illustrations")
        real_script_path = os.path.join(task_dir, "script.json")
        save_json(script, real_script_path)

        return self._run_remaining(script, task_dir, real_script_path,
                                   audio_dir, slide_dir, illus_dir,
                                   output_filename, start_time, None)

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

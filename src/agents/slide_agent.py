"""
阶段3: PPT 图片生成 Agent(HTML+Playwright 版)

用 HTML/CSS 模板 + Playwright 截图,替代 Pillow 纯代码绘图。
排版能力强、模板可自由切换、支持 AI 配图扩展。

模板放于 src/slide_templates/*.html,用 Jinja2 渲染。
"""
import os
from typing import Optional
from jinja2 import Environment, FileSystemLoader, select_autoescape
from ..utils import ensure_dir


# 模板目录
TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "..", "slide_templates")


class SlideAgent:
    """HTML+Playwright 截图生成幻灯片"""

    def __init__(self, config: dict):
        slide_cfg = config.get("slide", {})
        self.width = slide_cfg.get("width", 1920)
        self.height = slide_cfg.get("height", 1080)
        # 模板名(不带路径),默认 modern_dark
        raw_name = slide_cfg.get("template", "modern_dark")
        self.template_name = raw_name if raw_name.endswith(".html") else f"{raw_name}.html"

        # Jinja2 环境
        self.env = Environment(
            loader=FileSystemLoader(os.path.abspath(TEMPLATE_DIR)),
            autoescape=select_autoescape(["html"]),
        )

    def generate_all(self, script: dict, output_dir: str,
                     illustration_paths: Optional[list] = None) -> dict:
        """
        为每段生成一张幻灯片图片
        :param illustration_paths: 可选,每段对应的AI配图本地路径列表(None表示该段无配图)
        """
        ensure_dir(output_dir)

        # 渲染并截图
        html_paths = self._render_html(script, output_dir, illustration_paths)
        self._screenshot_all(html_paths, output_dir)

        # 把生成的png路径写回script
        for seg in script["segments"]:
            seg["slide_path"] = os.path.join(output_dir, f"slide_{seg['id']:03d}.png")

        illus_count = sum(1 for p in (illustration_paths or []) if p)
        print(f"  [SlideAgent] 完成: {len(script['segments'])}张图片, 含{illus_count}张AI配图 (模板: {self.template_name})")
        return script

    def _render_html(self, script: dict, output_dir: str,
                     illustration_paths: Optional[list] = None) -> list:
        """用Jinja2渲染每段HTML"""
        template = self.env.get_template(self.template_name)
        html_paths = []
        topic = script.get("topic", "")

        for i, seg in enumerate(script["segments"]):
            # 取配图路径(如有),转成file:// URL供浏览器加载
            illus_url = None
            if illustration_paths and i < len(illustration_paths) and illustration_paths[i]:
                illus_url = f"file://{os.path.abspath(illustration_paths[i])}"

            html = template.render(segment=seg, topic=topic, illustration_url=illus_url)
            html_path = os.path.join(output_dir, f"slide_{seg['id']:03d}.html")
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html)
            html_paths.append(html_path)

        return html_paths

    def _screenshot_all(self, html_paths: list, output_dir: str):
        """用Playwright批量截图"""
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            # 用chromium,无头模式
            browser = p.chromium.launch(
                executable_path=self._find_chromium(),
                headless=True,
                args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"],
            )
            context = browser.new_context(
                viewport={"width": self.width, "height": self.height},
                device_scale_factor=1,
            )
            page = context.new_page()

            for i, html_path in enumerate(html_paths):
                png_path = os.path.join(output_dir, f"slide_{i+1:03d}.png")
                print(f"  [SlideAgent] 渲染第{i+1}张幻灯片...")
                url = f"file://{os.path.abspath(html_path)}"
                page.goto(url, wait_until="networkidle")
                # 等字体加载
                page.wait_for_timeout(500)
                page.screenshot(path=png_path, full_page=False)

            browser.close()

    @staticmethod
    def _find_chromium() -> Optional[str]:
        """查找系统chromium可执行文件"""
        import glob as glob_mod
        for path in [
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
        ]:
            if os.path.exists(path):
                return path
        cache_dirs = glob_mod.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac-x64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"))
        if cache_dirs:
            return cache_dirs[0]
        return None  # 让playwright用自己的chromium

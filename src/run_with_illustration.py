"""
带AI配图的运行入口(沙箱环境)

通过 ImageGen 工具生成配图,注入Pipeline。
在生产环境中,把 image_gen_fn 替换成你的DALL-E/SD调用即可。

用法:
  python -m src.run_with_illustration --topic "光合作用的原理"
  python -m src.run_with_illustration --script examples/demo_script.json
  python -m src.run_with_illustration --script examples/demo_script.json --no-illustration
"""
import argparse
import os
import shutil
import glob


def find_latest_image(directory: str) -> str:
    """在目录里找最新生成的图片"""
    for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
        files = glob.glob(os.path.join(directory, ext))
        if files:
            return max(files, key=os.path.getmtime)
    return None


def make_image_gen_fn(image_gen_tool):
    """
    把沙箱的ImageGen工具包装成Pipeline需要的函数
    签名: (prompt, output_path) -> output_path
    """
    def image_gen_fn(prompt: str, output_path: str) -> str:
        out_dir = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(out_dir, exist_ok=True)

        # 调用注入的image_gen_tool(实际是DeferExecuteTool)
        image_gen_tool(
            toolName="ImageGen",
            params={
                "prompt": prompt,
                "size": "1024x1024",
                "quality": "medium",
                "output_dir": out_dir,
            },
        )

        # 找到生成的图片并重命名
        img = find_latest_image(out_dir)
        if not img:
            raise RuntimeError("ImageGen未产出图片")
        if os.path.abspath(img) != os.path.abspath(output_path):
            shutil.move(img, output_path)
        return output_path

    return image_gen_fn


def main():
    parser = argparse.ArgumentParser(description="带AI配图的知识视频生成")
    parser.add_argument("--topic", "-t", type=str)
    parser.add_argument("--script", "-s", type=str)
    parser.add_argument("--output", "-o", type=str, default=None)
    parser.add_argument("--config", "-c", type=str, default="config/settings.yaml")
    parser.add_argument("--no-illustration", action="store_true", help="禁用AI配图")
    args = parser.parse_args()

    if not args.topic and not args.script:
        parser.error("必须提供 --topic 或 --script")

    # image_gen_fn 在被外部agent调用时注入;独立运行时无配图
    # (因为独立运行拿不到沙箱工具,需通过主agent驱动)
    image_gen_fn = None

    from .pipeline import KnowledgeVideoPipeline
    pipeline = KnowledgeVideoPipeline(args.config, image_gen_fn=image_gen_fn)

    if args.topic:
        pipeline.run(args.topic, args.output)
    else:
        pipeline.run_from_script(args.script, args.output)


if __name__ == "__main__":
    main()

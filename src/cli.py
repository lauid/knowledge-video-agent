"""
命令行入口
用法:
  python -m src.cli --topic "光合作用的原理"
  python -m src.cli --topic "什么是量子纠缠" --config config/settings.yaml
  python -m src.cli --script examples/demo_script.json
"""
import argparse
import sys
from .pipeline import KnowledgeVideoPipeline


def main():
    parser = argparse.ArgumentParser(
        description="知识点自动生成视频Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m src.cli --topic "光合作用的原理"
  python -m src.cli --topic "什么是区块链" --output blockchain.mp4
  python -m src.cli --script examples/demo_script.json
        """,
    )
    parser.add_argument("--topic", "-t", type=str, help="知识点(将自动生成脚本)")
    parser.add_argument("--script", "-s", type=str, help="已有脚本JSON路径(跳过脚本生成)")
    parser.add_argument("--output", "-o", type=str, default=None, help="输出视频文件名")
    parser.add_argument("--config", "-c", type=str, default="config/settings.yaml", help="配置文件路径")
    args = parser.parse_args()

    if not args.topic and not args.script:
        parser.error("必须提供 --topic 或 --script")

    pipeline = KnowledgeVideoPipeline(args.config)

    if args.topic:
        pipeline.run(args.topic, args.output)
    else:
        pipeline.run_from_script(args.script, args.output)


if __name__ == "__main__":
    main()

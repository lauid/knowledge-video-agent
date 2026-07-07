"""
命令行入口
用法:
  python -m src.cli --topic "光合作用的原理"
  python -m src.cli --repo https://github.com/alchaincyf/nuwa-skill
  python -m src.cli --topic "什么是量子纠缠" --config config/settings.yaml
  python -m src.cli --script examples/demo_script.json
  python -m src.cli --topic "光合作用" --resume
"""
import argparse
from .pipeline import KnowledgeVideoPipeline


def main():
    parser = argparse.ArgumentParser(
        description="知识点/GitHub仓库自动生成视频Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 知识点模式
  python -m src.cli --topic "光合作用的原理"
  python -m src.cli --topic "什么是区块链" --output blockchain.mp4

  # GitHub仓库模式
  python -m src.cli --repo https://github.com/alchaincyf/nuwa-skill
  python -m src.cli --repo https://github.com/user/project --output project_intro.mp4

  # 从已有脚本开始(跳过脚本生成)
  python -m src.cli --script examples/demo_script.json

  # 断点续跑
  python -m src.cli --topic "光合作用" --resume
        """,
    )
    parser.add_argument("--topic", "-t", type=str, help="知识点(将自动生成脚本)")
    parser.add_argument("--repo", "-r", type=str, help="GitHub仓库URL(如 https://github.com/user/repo)")
    parser.add_argument("--script", "-s", type=str, help="已有脚本JSON路径(跳过脚本生成)")
    parser.add_argument("--output", "-o", type=str, default=None, help="输出视频文件名")
    parser.add_argument("--config", "-c", type=str, default="config/settings.yaml", help="配置文件路径")
    parser.add_argument("--resume", action="store_true", help="断点续跑(从上次中断处继续)")
    args = parser.parse_args()

    if not args.topic and not args.script and not args.repo:
        parser.error("必须提供 --topic、--repo 或 --script 之一")

    pipeline = KnowledgeVideoPipeline(args.config)

    if args.repo:
        pipeline.run_from_repo(args.repo, args.output, resume=args.resume)
    elif args.topic:
        pipeline.run(args.topic, args.output, resume=args.resume)
    else:
        pipeline.run_from_script(args.script, args.output)


if __name__ == "__main__":
    main()

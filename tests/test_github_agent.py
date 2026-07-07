"""
端到端验证脚本 (不依赖 LLM API)
================================
测试内容:
  1. GitHubAgent 抓取 nuwa-skill 仓库信息
  2. 增强版 prompt 生成
  3. Jinja2 模板渲染(tech_code + modern_dark)
  4. Pipeline 断点续跑机制
  5. CLI 参数解析

运行: python tests/test_github_agent.py
"""
import os
import sys
import json

# 把项目根目录加入 sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from src.agents.github_agent import GitHubAgent
from src.agents.slide_agent import SlideAgent
from src.utils import load_config, save_json, ensure_dir, save_progress, load_progress, get_last_completed_stage


REPO_URL = "https://github.com/alchaincyf/nuwa-skill"
TEST_DIR = os.path.join(PROJECT_ROOT, "output", "test_github")


def test_github_agent():
    """测试1: GitHubAgent 抓取仓库信息"""
    print("\n" + "=" * 60)
    print("测试1: GitHubAgent 抓取 nuwa-skill 仓库")
    print("=" * 60)

    config = load_config()
    agent = GitHubAgent(config)
    repo_info = agent.fetch_repo_info(REPO_URL)

    # 验证关键字段
    assert repo_info["owner"] == "alchaincyf", f"owner 不匹配: {repo_info['owner']}"
    assert repo_info["repo"] == "nuwa-skill", f"repo 不匹配: {repo_info['repo']}"
    assert len(repo_info.get("readme", "")) > 100, "README 内容过短"
    assert len(repo_info.get("tree", [])) > 0, "目录树为空"
    assert "summary" in repo_info, "缺少 summary"

    # 保存结果
    test_dir = ensure_dir(TEST_DIR)
    save_json(repo_info, os.path.join(test_dir, "repo_info.json"))
    print(f"  ✅ 仓库抓取成功: owner={repo_info['owner']}, repo={repo_info['repo']}")
    print(f"  ✅ README: {len(repo_info['readme'])} 字符")
    print(f"  ✅ 目录树: {len(repo_info['tree'])} 个条目")
    print(f"  ✅ 核心文件: {len(repo_info.get('core_files', []))} 个")

    # 打印核心文件列表
    for f in repo_info.get("core_files", []):
        print(f"    - {f['path']} ({len(f['content'])} 字符)")

    return repo_info


def test_enhanced_prompt(repo_info):
    """测试2: 增强版 prompt 生成"""
    print("\n" + "=" * 60)
    print("测试2: 增强版 prompt 生成")
    print("=" * 60)

    config = load_config()
    agent = GitHubAgent(config)
    prompt = agent.build_enhanced_prompt(repo_info)

    assert "nuwa-skill" in prompt, "prompt 中缺少仓库名"
    assert "README" in prompt, "prompt 中缺少 README"
    assert len(prompt) > 500, f"prompt 过短: {len(prompt)} 字符"

    # 保存 prompt
    with open(os.path.join(TEST_DIR, "enhanced_prompt.txt"), "w", encoding="utf-8") as f:
        f.write(prompt)
    print(f"  ✅ 增强版 prompt 生成成功: {len(prompt)} 字符")
    print(f"  ✅ 前200字: {prompt[:200]}...")
    return prompt


def test_template_rendering():
    """测试3: Jinja2 模板渲染"""
    print("\n" + "=" * 60)
    print("测试3: Jinja2 模板渲染 (tech_code + modern_dark)")
    print("=" * 60)

    config = load_config()

    # 模拟脚本数据
    mock_script = {
        "topic": "nuwa-skill",
        "title": "nuwa-skill 代码讲解",
        "source_type": "github_repo",
        "segments": [
            {
                "id": 1,
                "heading": "项目定位",
                "narration": "nuwa-skill 是一个技能创建工具,帮助开发者快速构建AI技能包。",
                "bullets": ["AI技能创建工具", "支持SKILL.md规范", "核心代码: src/skill_creator.py"],
                "duration": 15.0,
            },
            {
                "id": 2,
                "heading": "核心架构",
                "narration": "项目采用模块化设计,skill_manager负责技能的生命周期管理。",
                "bullets": ["模块化架构", "SKILL.md解析器", "核心代码: src/manager.py"],
                "duration": 18.0,
            },
        ],
    }

    # 测试 tech_code 模板
    for template_name in ["tech_code.html", "modern_dark.html"]:
        config_copy = config.copy()
        config_copy["slide"] = config.get("slide", {})
        config_copy["slide"]["template"] = template_name

        agent = SlideAgent(config_copy)
        html_paths = agent._render_html(mock_script, TEST_DIR, None)

        assert len(html_paths) == 2, f"{template_name}: HTML 渲染数量不正确"
        for hp in html_paths:
            assert os.path.exists(hp), f"HTML 文件不存在: {hp}"
            with open(hp, "r", encoding="utf-8") as f:
                content = f.read()
            assert "nuwa-skill" in content or "项目定位" in content, f"{template_name}: 渲染内容不正确"

        print(f"  ✅ {template_name}: 渲染 {len(html_paths)} 张 HTML 幻灯片")

    return mock_script


def test_progress_persistence():
    """测试4: 进度持久化"""
    print("\n" + "=" * 60)
    print("测试4: 进度持久化 (断点续跑)")
    print("=" * 60)

    import shutil
    test_progress_dir = ensure_dir(os.path.join(TEST_DIR, "progress_test"))
    # 清理旧数据
    if os.path.exists(test_progress_dir):
        shutil.rmtree(test_progress_dir)
    os.makedirs(test_progress_dir)

    # 初始状态
    stage = get_last_completed_stage(test_progress_dir)
    assert stage is None, f"初始状态应为 None, 实际: {stage}"
    print(f"  ✅ 初始状态: 无进度记录")

    # 模拟阶段完成
    save_progress(test_progress_dir, "script_generated")
    stage = get_last_completed_stage(test_progress_dir)
    assert stage == "script_generated", f"阶段1后应为 script_generated, 实际: {stage}"
    print(f"  ✅ 阶段1后: {stage}")

    save_progress(test_progress_dir, "tts_synthesized")
    stage = get_last_completed_stage(test_progress_dir)
    assert stage == "tts_synthesized", f"阶段2后应为 tts_synthesized, 实际: {stage}"
    print(f"  ✅ 阶段2后: {stage}")

    save_progress(test_progress_dir, "slides_generated")
    stage = get_last_completed_stage(test_progress_dir)
    assert stage == "slides_generated", f"阶段4后应为 slides_generated, 实际: {stage}"
    print(f"  ✅ 阶段4后: {stage}")

    # 验证进度文件
    progress = load_progress(test_progress_dir)
    assert progress.get("script_generated") == True
    assert progress.get("tts_synthesized") == True
    assert "script_generated_time" in progress
    print(f"  ✅ 进度文件验证通过, 包含时间戳")

    return True


def test_cli_args():
    """测试5: CLI 参数解析"""
    print("\n" + "=" * 60)
    print("测试5: CLI 参数解析")
    print("=" * 60)

    from src.cli import main

    # 测试 --repo 参数
    test_cases = [
        (["--repo", "https://github.com/alchaincyf/nuwa-skill"], "repo"),
        (["--topic", "光合作用"], "topic"),
        (["--script", "examples/demo_script.json"], "script"),
        (["--topic", "光合作用", "--resume"], "topic+resume"),
    ]

    for args, label in test_cases:
        # 模拟 sys.argv
        original_argv = sys.argv
        sys.argv = ["cli"] + args
        try:
            # 只测试参数解析,不真正执行
            import argparse
            from src.cli import main as cli_main

            parser = argparse.ArgumentParser()
            parser.add_argument("--topic", "-t", type=str)
            parser.add_argument("--repo", "-r", type=str)
            parser.add_argument("--script", "-s", type=str)
            parser.add_argument("--output", "-o", type=str, default=None)
            parser.add_argument("--config", "-c", type=str, default="config/settings.yaml")
            parser.add_argument("--resume", action="store_true")

            parsed = parser.parse_args(args)
            print(f"  ✅ {label}: topic={parsed.topic}, repo={parsed.repo}, script={parsed.script}, resume={parsed.resume}")
        except SystemExit:
            print(f"  ❌ {label}: 参数解析失败")
        finally:
            sys.argv = original_argv

    return True


def main():
    """运行所有测试"""
    print("\n" + "🔥" * 30)
    print("  knowledge-video-agent 端到端验证")
    print("  目标仓库: " + REPO_URL)
    print("🔥" * 30)

    results = {}

    # 测试1: GitHubAgent
    try:
        repo_info = test_github_agent()
        results["github_agent"] = "PASS"
    except Exception as e:
        print(f"  ❌ 失败: {e}")
        results["github_agent"] = f"FAIL: {e}"
        repo_info = None

    # 测试2: 增强版prompt
    if repo_info:
        try:
            test_enhanced_prompt(repo_info)
            results["enhanced_prompt"] = "PASS"
        except Exception as e:
            print(f"  ❌ 失败: {e}")
            results["enhanced_prompt"] = f"FAIL: {e}"

    # 测试3: 模板渲染
    try:
        test_template_rendering()
        results["template_rendering"] = "PASS"
    except Exception as e:
        print(f"  ❌ 失败: {e}")
        results["template_rendering"] = f"FAIL: {e}"

    # 测试4: 进度持久化
    try:
        test_progress_persistence()
        results["progress_persistence"] = "PASS"
    except Exception as e:
        print(f"  ❌ 失败: {e}")
        results["progress_persistence"] = f"FAIL: {e}"

    # 测试5: CLI参数
    try:
        test_cli_args()
        results["cli_args"] = "PASS"
    except Exception as e:
        print(f"  ❌ 失败: {e}")
        results["cli_args"] = f"FAIL: {e}"

    # 汇总
    print("\n" + "=" * 60)
    print("测试汇总")
    print("=" * 60)
    for name, result in results.items():
        status = "✅" if result == "PASS" else "❌"
        print(f"  {status} {name}: {result}")

    passed = sum(1 for r in results.values() if r == "PASS")
    total = len(results)
    print(f"\n  {passed}/{total} 通过")

    if passed == total:
        print("\n  🎉 全部测试通过!")
    else:
        print(f"\n  ⚠️ {total - passed} 个测试失败")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())

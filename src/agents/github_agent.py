"""
GitHub 仓库抓取 Agent
====================
从 GitHub 仓库提取关键信息,供 LLM 生成代码讲解脚本。

流程:
  1. 解析仓库 URL → owner/repo
  2. 通过 GitHub API 抓取: README + 目录结构 + 核心代码文件
  3. 拼装成增强版 prompt,供 ScriptAgent 生成代码讲解脚本

支持两种模式:
  - API模式: 用 GitHub REST API (需 token 或公开仓库)
  - Clone模式: git clone 后本地读取 (适用于私有仓库或 API 限流)
"""
import os
import re
import json
import subprocess
import tempfile
from typing import Dict, List, Optional
from ..utils import ensure_dir


# GitHub REST API 基础URL
GITHUB_API_BASE = "https://api.github.com"

# 仓库抓取的文件最大行数(避免把整个仓库塞进prompt)
MAX_FILE_LINES = 80

# 核心代码文件的优先级关键词
CORE_FILE_KEYWORDS = [
    "main", "app", "index", "server", "cli", "core", "engine",
    "handler", "runner", "pipeline", "agent", "skill",
]

# 忽略的目录
IGNORE_DIRS = [
    "node_modules", "__pycache__", ".git", ".venv", "venv",
    "dist", "build", "output", "assets/images", ".github",
]


class GitHubAgent:
    """GitHub仓库信息抓取Agent"""

    def __init__(self, config: dict):
        self.config = config
        # GitHub token (可选,用于私有仓库或避免限流)
        self.github_token = config.get("github", {}).get("token", "")
        # 抓取模式: "api" 或 "clone"
        self.mode = config.get("github", {}).get("mode", "api")

    def fetch_repo_info(self, repo_url: str) -> Dict:
        """
        从GitHub仓库URL抓取关键信息

        Args:
            repo_url: GitHub仓库URL,如 https://github.com/alchaincyf/nuwa-skill

        Returns:
            {
                "owner": "alchaincyf",
                "repo": "nuwa-skill",
                "description": "...",
                "readme": "README全文",
                "tree": ["目录结构列表"],
                "core_files": [{"path": "...", "content": "..."}],
                "summary": "自动生成的仓库摘要"
            }
        """
        owner, repo = self._parse_repo_url(repo_url)
        print(f"  [GitHubAgent] 正在抓取仓库: {owner}/{repo}")

        if self.mode == "clone":
            result = self._fetch_by_clone(owner, repo)
        else:
            result = self._fetch_by_api(owner, repo)

        # 生成摘要
        result["summary"] = self._make_summary(result)
        print(f"  [GitHubAgent] 完成: README {len(result.get('readme', ''))} 字, "
              f"核心文件 {len(result.get('core_files', []))} 个")
        return result

    def build_enhanced_prompt(self, repo_info: Dict) -> str:
        """
        把仓库信息拼装成增强版 prompt,供 ScriptAgent 生成代码讲解脚本

        Args:
            repo_info: fetch_repo_info 返回的信息字典

        Returns:
            增强版用户消息(供LLM生成代码讲解脚本)
        """
        owner = repo_info["owner"]
        repo = repo_info["repo"]
        readme = repo_info.get("readme", "")[:3000]  # 截断避免过长
        tree = repo_info.get("tree", [])
        core_files = repo_info.get("core_files", [])
        summary = repo_info.get("summary", "")

        # 构建目录结构文本
        tree_text = "\n".join(tree[:50])  # 最多50行

        # 构建核心文件内容文本
        files_text = ""
        for f in core_files[:5]:  # 最多5个核心文件
            content = f.get("content", "")
            if content:
                files_text += f"\n### {f['path']}\n```\n{content}\n```\n"

        prompt = (
            f"GitHub仓库: {owner}/{repo}\n"
            f"仓库摘要: {summary}\n\n"
            f"## README\n{readme}\n\n"
            f"## 目录结构\n{tree_text}\n\n"
            f"## 核心代码片段\n{files_text}\n\n"
            f"请根据以上仓库信息,生成一个3-5分钟的代码讲解视频脚本。"
            f"要求:聚焦核心功能和设计思路,不要逐行讲代码,而是讲'为什么这样做'和'关键实现原理'。"
        )
        return prompt

    # ---- 内部方法 ----

    def _parse_repo_url(self, url: str) -> tuple:
        """解析GitHub URL → (owner, repo)"""
        # 支持多种格式:
        # https://github.com/alchaincyf/nuwa-skill
        # http://github.com/alchaincyf/nuwa-skill
        # git@github.com:alchaincyf/nuwa-skill.git
        # alchaincyf/nuwa-skill
        patterns = [
            r"github\.com/([^/]+)/([^/]+?)(?:\.git|/|$)",
            r"^([^/]+)/([^/]+)$",
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1), match.group(2)
        raise ValueError(f"无法解析GitHub URL: {url}")

    def _fetch_by_api(self, owner: str, repo: str) -> Dict:
        """通过GitHub REST API抓取仓库信息"""
        import requests

        headers = {}
        if self.github_token:
            headers["Authorization"] = f"token {self.github_token}"

        result = {"owner": owner, "repo": repo}

        # 1. 仓库基本信息
        resp = requests.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}",
            headers=headers, timeout=30,
        )
        resp.raise_for_status()
        repo_data = resp.json()
        result["description"] = repo_data.get("description", "")

        # 2. README
        readme = self._fetch_readme_api(owner, repo, headers)
        result["readme"] = readme

        # 3. 目录树
        tree = self._fetch_tree_api(owner, repo, headers)
        result["tree"] = tree

        # 4. 核心代码文件
        core_files = self._fetch_core_files_api(owner, repo, tree, headers)
        result["core_files"] = core_files

        return result

    def _fetch_readme_api(self, owner: str, repo: str, headers: dict) -> str:
        """通过API获取README内容"""
        import requests

        # GitHub API 会返回 base64 编码的 README
        resp = requests.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/readme",
            headers=headers, timeout=30,
        )
        if resp.status_code != 200:
            # 尝试常见README文件名
            for name in ["README.md", "README.rst", "README.txt", "README"]:
                resp2 = requests.get(
                    f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{name}",
                    headers=headers, timeout=30,
                )
                if resp2.status_code == 200:
                    import base64
                    return base64.b64decode(resp2.json()["content"]).decode("utf-8", errors="replace")
            return "(README未找到)"

        import base64
        return base64.b64decode(resp.json()["content"]).decode("utf-8", errors="replace")

    def _fetch_tree_api(self, owner: str, repo: str, headers: dict) -> List[str]:
        """通过API获取目录树"""
        import requests

        resp = requests.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/main?recursive=1",
            headers=headers, timeout=30,
        )
        if resp.status_code != 200:
            # 尝试 master 分支
            resp = requests.get(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/master?recursive=1",
                headers=headers, timeout=30,
            )

        if resp.status_code != 200:
            return ["(目录树获取失败)"]

        tree_data = resp.json().get("tree", [])
        paths = []
        for item in tree_data:
            path = item["path"]
            # 过滤忽略目录
            skip = False
            for d in IGNORE_DIRS:
                if path.startswith(d + "/") or path == d:
                    skip = True
                    break
            if not skip:
                prefix = "📁 " if item["type"] == "tree" else "📄 "
                paths.append(f"{prefix}{path}")

        return paths

    def _fetch_core_files_api(
        self, owner: str, repo: str, tree: List[str], headers: dict
    ) -> List[Dict]:
        """从目录树中识别核心代码文件并抓取内容"""
        import requests
        import base64

        # 从tree文本中提取文件路径
        file_paths = []
        for line in tree:
            # 提取路径: "📄 path" (emoji=1 char + space=1 char = 2 chars prefix)
            if line.startswith("\U0001f4c4 "):  # 📄 文件
                path = line[2:]
            elif line.startswith("\U0001f4c1 "):  # 📁 目录
                continue
            else:
                continue  # 跳过无前缀或错误格式

            if not path or path.startswith("("):
                continue

            # 判断是否是核心文件
            basename = os.path.basename(path)
            is_core = False

            # 优先级1: 文件名包含关键词
            for kw in CORE_FILE_KEYWORDS:
                if kw in basename.lower():
                    is_core = True
                    break

            # 优先级2: SKILL.md 等特殊文件
            special_files = ["SKILL.md", "skill.md", "__init__.py", "setup.py", "pyproject.toml"]
            if basename in special_files:
                is_core = True

            # 优先级3: src/ 下的 .py 文件
            if path.startswith("src/") and path.endswith(".py"):
                is_core = True

            # 排除太大或无关的文件
            exclude_exts = [".png", ".jpg", ".gif", ".svg", ".mp4", ".wav",
                            ".ico", ".woff", ".ttf", ".otf", ".eot", ".css"]
            if any(path.endswith(ext) for ext in exclude_exts):
                continue

            if is_core:
                file_paths.append(path)

        # 最多抓取5个核心文件
        core_files = []
        for path in file_paths[:5]:
            try:
                resp = requests.get(
                    f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}",
                    headers=headers, timeout=30,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("encoding") == "base64" and data.get("content"):
                        content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
                        # 截断过长文件
                        lines = content.split("\n")
                        if len(lines) > MAX_FILE_LINES:
                            content = "\n".join(lines[:MAX_FILE_LINES]) + "\n... (截断)"
                        core_files.append({"path": path, "content": content})
                elif resp.status_code == 403:
                    print(f"  [GitHubAgent] GitHub API 限流,跳过 {path}")
                    break  # 限流了,后续也会失败
                else:
                    print(f"  [GitHubAgent] 文件 {path} 获取失败: HTTP {resp.status_code}")
            except Exception as e:
                print(f"  [GitHubAgent] 文件 {path} 抓取失败: {e}")

        return core_files

    def _fetch_by_clone(self, owner: str, repo: str) -> Dict:
        """通过git clone本地抓取(适用于私有仓库)"""
        clone_dir = tempfile.mkdtemp(prefix="kva_repo_")
        repo_url = f"https://github.com/{owner}/{repo}.git"

        print(f"  [GitHubAgent] git clone {repo_url}...")
        result = subprocess.run(
            ["git", "clone", "--depth", "1", repo_url, clone_dir],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            raise RuntimeError(f"git clone失败: {result.stderr}")

        result_info = {"owner": owner, "repo": repo}

        # README
        readme_path = None
        for name in ["README.md", "README.rst", "README.txt", "README"]:
            p = os.path.join(clone_dir, name)
            if os.path.exists(p):
                readme_path = p
                break
        if readme_path:
            with open(readme_path, "r", encoding="utf-8", errors="replace") as f:
                result_info["readme"] = f.read()
        else:
            result_info["readme"] = "(README未找到)"

        # 目录树
        tree_result = subprocess.run(
            ["find", clone_dir, "-type", "f", "-not", "-path", "*/.git/*"],
            capture_output=True, text=True, timeout=30,
        )
        paths = []
        for line in tree_result.stdout.strip().split("\n"):
            rel_path = line.replace(clone_dir + "/", "")
            skip = False
            for d in IGNORE_DIRS:
                if rel_path.startswith(d + "/") or rel_path == d:
                    skip = True
                    break
            if not skip and rel_path:
                paths.append(f"📄 {rel_path}")
        result_info["tree"] = paths

        # 核心代码文件
        core_files = []
        for line in paths:
            # 📄 emoji is 1 char in Python 3, + space = 2 chars total
            if line.startswith("\U0001f4c4 "):
                path = line[2:]
            else:
                continue
            basename = os.path.basename(path)
            is_core = False
            for kw in CORE_FILE_KEYWORDS:
                if kw in basename.lower():
                    is_core = True
                    break
            special_files = ["SKILL.md", "skill.md", "__init__.py", "setup.py", "pyproject.toml"]
            if basename in special_files:
                is_core = True
            if path.startswith("src/") and path.endswith(".py"):
                is_core = True
                if is_core:
                    full_path = os.path.join(clone_dir, path)
                    if os.path.exists(full_path):
                        try:
                            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                                content = f.read()
                                lines = content.split("\n")
                                if len(lines) > MAX_FILE_LINES:
                                    content = "\n".join(lines[:MAX_FILE_LINES]) + "\n... (截断)"
                                core_files.append({"path": path, "content": content})
                        except Exception:
                            pass
        result_info["core_files"] = core_files[:5]

        # description (从git remote获取)
        result_info["description"] = f"{owner}/{repo} GitHub仓库"

        return result_info

    @staticmethod
    def _make_summary(repo_info: Dict) -> str:
        """根据仓库信息自动生成摘要"""
        readme = repo_info.get("readme", "")
        description = repo_info.get("description", "")
        core_files = repo_info.get("core_files", [])

        # 从README第一段提取摘要
        if readme:
            # 取README前500字
            first_para = readme.strip().split("\n\n")[0][:500]
            # 清除markdown标题符号
            first_para = re.sub(r"^#+\s*", "", first_para)
            return first_para

        if description:
            return description

        # 从核心文件推断
        file_names = [f["path"] for f in core_files]
        return f"包含 {len(core_files)} 个核心文件的仓库: " + ", ".join(file_names[:3])

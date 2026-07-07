"""
工具函数:配置加载、路径管理、时间格式转换、进度持久化、字体下载等
"""
import os
import json
import urllib.request
import zipfile
import yaml
from pathlib import Path
from typing import Optional, Dict, Any


def load_config(config_path: str = "config/settings.yaml") -> dict:
    """加载YAML配置文件"""
    if not os.path.exists(config_path):
        # 回退到示例配置
        config_path = "config/settings.example.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def ensure_dir(path: str) -> str:
    """确保目录存在"""
    os.makedirs(path, exist_ok=True)
    return path


def seconds_to_timestamp(seconds: float) -> str:
    """秒数转 SRT 时间戳格式: 00:00:01,500"""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def seconds_to_ass_timestamp(seconds: float) -> str:
    """秒数转 ASS 时间戳格式: 0:00:01.50"""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    cs = int((seconds - int(seconds)) * 100)
    return f"{hrs:d}:{mins:02d}:{secs:02d}.{cs:02d}"


def find_chinese_font() -> Optional[str]:
    """在系统中查找可用的中文字体"""
    candidates = [
        "assets/fonts/NotoSansSC-Regular.otf",
        "assets/fonts/SourceHanSansCN-Regular.otf",
        "assets/fonts/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "C:/Windows/Fonts/msyh.ttc",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    # 尝试自动下载
    return download_noto_sans_sc()


def download_noto_sans_sc() -> Optional[str]:
    """
    自动下载 Noto Sans SC 中文字体到 assets/fonts/
    使用Google Fonts的静态文件链接
    """
    font_dir = ensure_dir("assets/fonts")
    target_path = os.path.join(font_dir, "NotoSansSC-Regular.otf")

    if os.path.exists(target_path):
        return target_path

    # Noto Sans SC from Google Fonts CDN
    url = "https://fonts.gstatic.com/s/notosanssc/v36/k3kXo84Rvp567Tj4i0QIqR9-7iPIk7BJmE-_8O7jDBhy3g.ttf"
    ttf_path = os.path.join(font_dir, "NotoSansSC-Regular.ttf")

    print("  [Utils] 正在下载中文字体 Noto Sans SC...")
    try:
        urllib.request.urlretrieve(url, ttf_path)
        # Playwright和FFmpeg都能用ttf格式,无需转otf
        print(f"  [Utils] 字体下载完成: {ttf_path}")
        return ttf_path
    except Exception as e:
        print(f"  [Utils] 字体下载失败: {e}, 将使用系统默认字体")
        return None


# ---- 进度持久化(断点续跑) ----

PROGRESS_FILE = "progress.json"

PROGRESS_STAGES = [
    "script_generated",    # 阶段1完成
    "tts_synthesized",     # 阶段2完成
    "illustrations_done",  # 阶段3完成(可选)
    "slides_generated",    # 阶段4完成
    "video_composed",      # 阶段5完成
    "subtitle_embedded",   # 阶段6完成
]


def save_progress(task_dir: str, stage: str, data: Optional[Dict] = None):
    """保存进度到progress.json"""
    progress_path = os.path.join(task_dir, PROGRESS_FILE)
    progress = load_progress(task_dir)
    progress[stage] = True
    progress[f"{stage}_time"] = _now_iso()
    if data:
        progress[f"{stage}_data"] = data
    save_json(progress, progress_path)


def load_progress(task_dir: str) -> Dict[str, Any]:
    """加载进度"""
    progress_path = os.path.join(task_dir, PROGRESS_FILE)
    if os.path.exists(progress_path):
        return load_json(progress_path)
    return {}


def get_last_completed_stage(task_dir: str) -> Optional[str]:
    """
    获取最后一个已完成的阶段。
    illustrations_done 是可选阶段(仅启用AI配图时触发),跳过时不影响后续判断。
    """
    progress = load_progress(task_dir)
    last_completed = None
    for stage in PROGRESS_STAGES:
        if progress.get(stage):
            last_completed = stage
        elif stage == "illustrations_done":
            # 可选阶段,跳过不阻断
            continue
        else:
            # 遇到未完成的必需阶段,返回上一个已完成的
            break
    return last_completed


def _now_iso() -> str:
    """当前时间ISO格式"""
    from datetime import datetime
    return datetime.now().isoformat()


def save_json(data: dict, path: str):
    """保存JSON"""
    ensure_dir(os.path.dirname(path) if os.path.dirname(path) else ".")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_json(path: str) -> dict:
    """加载JSON"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

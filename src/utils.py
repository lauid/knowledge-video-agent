"""
工具函数:配置加载、路径管理、时间格式转换等
"""
import os
import yaml
import json
from pathlib import Path
from typing import Optional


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
    return None


def save_json(data: dict, path: str):
    """保存JSON"""
    ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_json(path: str) -> dict:
    """加载JSON"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

try:
    from dotenv import load_dotenv

    _project_root = Path(__file__).resolve().parents[2]
    load_dotenv(_project_root / ".env")
    load_dotenv()
except ImportError:
    pass


def load_settings() -> Dict[str, Any]:
    """Load YAML settings from config/settings.yaml."""
    settings_path = Path(__file__).resolve().parents[2] / "config" / "settings.yaml"
    with settings_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data


def env_or_default(env_key: str, default: str) -> str:
    """读取环境变量；未设置或为空时返回 default。"""
    value = os.getenv(env_key)
    if value is not None and str(value).strip() != "":
        return value
    return default


def resolve_env_or_value(value_or_env_key: Optional[str]) -> Optional[str]:
    if not value_or_env_key:
        return None
    if "://" in value_or_env_key:
        return value_or_env_key
    env_val = os.getenv(value_or_env_key)
    if env_val is not None:
        return env_val
    return value_or_env_key


def resolve_config_value(
    env_key: Optional[str] = None,
    literal_value: Optional[str] = None,
) -> Optional[str]:
    """优先读环境变量；未设置时回退到字面量。不会把未定义的环境变量名本身当作值返回。"""
    if env_key:
        if "://" in env_key:
            return env_key
        env_val = os.getenv(env_key)
        if env_val is not None and str(env_val).strip() != "":
            return env_val
        if literal_value is not None and str(literal_value).strip() != "":
            return resolve_env_or_value(literal_value)
        return None
    if literal_value is None or str(literal_value).strip() == "":
        return None
    return resolve_env_or_value(literal_value)

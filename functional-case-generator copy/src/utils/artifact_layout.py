"""
运行产物目录布局：功能用例生成与提取。

- output/functional_cases/：功能用例生成与提取
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from src.utils.config import load_settings


def _settings_dict(settings: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return settings if isinstance(settings, dict) else load_settings()


def _fc_cfg(settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return _settings_dict(settings).get("functional_cases", {})


def functional_cases_root(project_root: Path, settings: Optional[Dict[str, Any]] = None) -> Path:
    """settings 中 functional_cases.output_root，缺省 'output/functional_cases'。"""
    rel = (_fc_cfg(settings).get("output_root") or "output/functional_cases")
    return project_root / str(rel).strip()


def functional_cases_generated_dir(project_root: Path, settings: Optional[Dict[str, Any]] = None) -> Path:
    """settings 中 functional_cases.generated_subdir，缺省 'generated'。"""
    sub = (_fc_cfg(settings).get("generated_subdir") or "generated")
    return functional_cases_root(project_root, settings) / str(sub).strip()


def functional_cases_tmp_dir(project_root: Path, settings: Optional[Dict[str, Any]] = None) -> Path:
    """settings 中 functional_cases.tmp_subdir，缺省 'tmp'。"""
    sub = (_fc_cfg(settings).get("tmp_subdir") or "tmp")
    return functional_cases_root(project_root, settings) / str(sub).strip()


def functional_cases_extraction_dir(project_root: Path, settings: Optional[Dict[str, Any]] = None) -> Path:
    """settings 中 functional_cases.extraction_subdir，缺省 'extraction'。"""
    sub = (_fc_cfg(settings).get("extraction_subdir") or "extraction")
    return functional_cases_root(project_root, settings) / str(sub).strip()


def functional_cases_logs_dir(project_root: Path, settings: Optional[Dict[str, Any]] = None) -> Path:
    """settings 中 functional_cases.logs_subdir，缺省 'logs'。"""
    sub = (_fc_cfg(settings).get("logs_subdir") or "logs")
    return functional_cases_root(project_root, settings) / str(sub).strip()


def functional_cases_runs_dir(project_root: Path, settings: Optional[Dict[str, Any]] = None) -> Path:
    """settings 中 functional_cases.runs_subdir，缺省 'runs'。"""
    sub = (_fc_cfg(settings).get("runs_subdir") or "runs")
    return functional_cases_root(project_root, settings) / str(sub).strip()

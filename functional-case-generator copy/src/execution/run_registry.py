"""功能用例生成 run 产物登记：保存与读取 runs/<run_id>/ 目录。"""
from __future__ import annotations

import json
import re
import secrets
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from src.utils.artifact_layout import functional_cases_runs_dir

_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_MARKDOWN_FILENAME = "functional_cases.md"
_META_FILENAME = "meta.json"


@dataclass
class RunMeta:
    run_id: str
    markdown_path: str
    xmind_path: str
    source_name: str
    created_at: str


def runs_dir(
    project_root: Path,
    settings: Optional[Dict[str, Any]] = None,
) -> Path:
    return functional_cases_runs_dir(project_root, settings)


def _validate_run_id(run_id: str) -> None:
    if not run_id or not _RUN_ID_PATTERN.match(run_id):
        raise ValueError(f"Invalid run_id: {run_id!r}")


def _make_run_id(now: datetime | None = None) -> str:
    ts = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    return f"{ts}_{secrets.token_hex(4)}"


def save_run(
    project_root: Path,
    markdown: str,
    xmind_path: str,
    source_name: str = "",
    settings: Optional[Dict[str, Any]] = None,
) -> str:
    """保存本次生成功能用例 Markdown，返回 run_id。"""
    now = datetime.now()
    run_id = _make_run_id(now)
    run_dir = runs_dir(project_root, settings) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    md_path = run_dir / _MARKDOWN_FILENAME
    md_path.write_text(markdown, encoding="utf-8")

    meta = RunMeta(
        run_id=run_id,
        markdown_path=str(md_path.relative_to(project_root)),
        xmind_path=xmind_path,
        source_name=source_name,
        created_at=now.isoformat(),
    )
    meta_path = run_dir / _META_FILENAME
    meta_path.write_text(
        json.dumps(asdict(meta), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return run_id


def load_run_markdown(
    project_root: Path,
    run_id: str,
    settings: Optional[Dict[str, Any]] = None,
) -> Path:
    """按 run_id 返回 functional_cases.md 路径；校验 run_id 防路径穿越。"""
    _validate_run_id(run_id)
    return runs_dir(project_root, settings) / run_id / _MARKDOWN_FILENAME

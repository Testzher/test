from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from config import ARTIFACTS_DIR


def new_run_dir(case_id: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    path = ARTIFACTS_DIR / f"{stamp}_{case_id}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def screenshot_path(run_dir: Path, step_index: int) -> Path:
    return run_dir / f"step_{step_index:03d}_fail.png"

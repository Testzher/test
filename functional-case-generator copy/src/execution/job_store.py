"""进程内 job 状态存储，供 Web 执行流水线轮询。"""
from __future__ import annotations

import copy
import secrets
import threading
from datetime import datetime
from typing import Any, Dict, Optional


def _default_rewrite() -> Dict[str, int]:
    return {"total": 0, "ok": 0, "failed": 0}


def _default_execution() -> Dict[str, Any]:
    return {"passed": 0, "failed": 0, "exit_code": None}


class JobStore:
    """线程安全的内存 job 字典。"""

    def __init__(self) -> None:
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(self, run_id: str, base_url: str = "") -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        job_id = f"{ts}_{secrets.token_hex(4)}"
        job = {
            "job_id": job_id,
            "run_id": run_id,
            "base_url": base_url,
            "status": "pending",
            "message": "",
            "rewrite": _default_rewrite(),
            "execution": _default_execution(),
            "report_url": "",
        }
        with self._lock:
            self._jobs[job_id] = job
        return job_id

    def get(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(f"Job not found: {job_id}")
            return copy.deepcopy(job)

    def update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(f"Job not found: {job_id}")
            for key, value in fields.items():
                if key in ("rewrite", "execution") and isinstance(value, dict):
                    job[key] = {**job.get(key, {}), **value}
                else:
                    job[key] = value

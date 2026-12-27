"""执行流水线：功能用例改写 → ui-aitest pytest → 更新 job 状态。"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Callable, Optional, Union

from src.execution.case_to_ui_md import rewrite_all_cases
from src.execution.functional_case_parse import parse_functional_cases
from src.execution.job_store import JobStore
from src.execution.run_registry import load_run_markdown
from src.execution.ui_aitest_runner import build_subprocess_env, run_pytest

_PASSED_RE = re.compile(r"(\d+)\s+passed")
_FAILED_RE = re.compile(r"(\d+)\s+failed")
_BASE_URL_ENV_RE = re.compile(r"^\s*BASE_URL\s*=\s*(.*)$", re.MULTILINE)


def _read_base_url_from_dotenv(ui_root: Path) -> str:
    env_path = Path(ui_root) / ".env"
    if not env_path.is_file():
        return ""
    text = env_path.read_text(encoding="utf-8")
    match = _BASE_URL_ENV_RE.search(text)
    if not match:
        return ""
    value = match.group(1).strip().strip("'").strip('"')
    return value


def _resolve_base_url(job_base_url: str, ui_root: Path) -> str:
    if (job_base_url or "").strip():
        return job_base_url.strip()
    return _read_base_url_from_dotenv(ui_root).strip()


def _parse_pytest_counts(stdout: str) -> tuple[Optional[int], Optional[int]]:
    text = stdout or ""
    passed_m = _PASSED_RE.search(text)
    failed_m = _FAILED_RE.search(text)
    passed = int(passed_m.group(1)) if passed_m else None
    failed = int(failed_m.group(1)) if failed_m else None
    return passed, failed


def _functional_cases_path(
    project_root: Path,
    run_id: str,
    runs_root: Optional[Union[str, Path]],
) -> Path:
    if runs_root is not None:
        return Path(runs_root) / run_id / "functional_cases.md"
    return load_run_markdown(Path(project_root), run_id)


def run_execution_job(
    store: JobStore,
    job_id: str,
    project_root: Union[str, Path],
    ui_aitest_root: Union[str, Path],
    chat_fn: Optional[Callable[..., str]] = None,
    run_pytest_fn: Optional[Callable[..., dict]] = None,
    runs_root: Optional[Union[str, Path]] = None,
    python_exe: Optional[str] = None,
) -> None:
    """编排改写与 pytest；可注入 chat_fn / run_pytest_fn / runs_root 便于测试。"""
    project_root = Path(project_root)
    ui_root = Path(ui_aitest_root)
    pytest_fn = run_pytest_fn or run_pytest
    py_exe = python_exe or sys.executable

    store.update(job_id, status="rewriting", message="")
    job = store.get(job_id)
    run_id = job["run_id"]

    md_path = _functional_cases_path(project_root, run_id, runs_root)
    if not md_path.is_file():
        store.update(
            job_id, status="failed", message=f"功能用例不存在: {md_path}", report_url=""
        )
        return

    try:
        markdown = md_path.read_text(encoding="utf-8")
    except OSError as exc:
        store.update(
            job_id, status="failed", message=f"读取功能用例失败: {exc}", report_url=""
        )
        return

    cases = parse_functional_cases(markdown)
    if not cases:
        store.update(
            job_id, status="failed", message="未解析到功能用例", report_url=""
        )
        return

    out_dir = ui_root / "cases" / "_generated" / job_id
    rewrite_stats = rewrite_all_cases(cases, out_dir, chat_fn=chat_fn)
    store.update(
        job_id,
        rewrite={
            "total": rewrite_stats["total"],
            "ok": rewrite_stats["ok"],
            "failed": rewrite_stats["failed"],
        },
    )
    if rewrite_stats["ok"] == 0:
        store.update(
            job_id, status="failed", message="全部用例改写失败", report_url=""
        )
        return

    base_url = _resolve_base_url(job.get("base_url", ""), ui_root)
    if not base_url:
        store.update(
            job_id,
            status="failed",
            message="BASE_URL 为空，请填写或配置 ui-aitest/.env",
            report_url="",
        )
        return

    report_html = ui_root / "reports" / job_id / "report.html"
    report_url = f"/execute-reports/{job_id}/report.html"
    store.update(job_id, status="running", report_url=report_url)

    env = build_subprocess_env(
        base_url=base_url,
        cases_dir=out_dir,
        base_env=os.environ,
    )

    try:
        result = pytest_fn(
            ui_aitest_root=ui_root,
            python_exe=py_exe,
            report_html=report_html,
            env=env,
        )
    except Exception as exc:
        store.update(
            job_id,
            status="failed",
            message=f"pytest 执行异常: {exc}",
            report_url="",
            execution={"exit_code": None, "passed": None, "failed": None},
        )
        return

    stdout = result.get("stdout_tail") or ""
    passed, failed = _parse_pytest_counts(stdout)
    store.update(
        job_id,
        status="done",
        report_url=report_url,
        message="",
        execution={
            "exit_code": result.get("exit_code"),
            "passed": passed,
            "failed": failed,
        },
    )


__all__ = ["run_execution_job"]

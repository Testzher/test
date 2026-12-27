"""构造子进程环境并调用 ui-aitest pytest。"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

from src.utils.config import load_settings

_TAIL_CHARS = 4000
_DEFAULT_TIMEOUT_SEC = 3600
_TEST_ENTRY = "tests/test_ui_cases.py"
# 生成器进程的 LLM 配置与 ui-aitest 不同；若传入子进程，
# ui-aitest 的 load_dotenv 不会覆盖已有变量，会导致步骤规划调用错误端点。
_STRIP_FROM_PARENT = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL")


def default_timeout_sec(settings: Optional[Dict[str, Any]] = None) -> int:
    cfg = (settings or load_settings()).get("ui_aitest", {}) or {}
    return int(cfg.get("timeout_sec", _DEFAULT_TIMEOUT_SEC))


def build_pytest_command(
    ui_aitest_root: Union[str, Path],
    python_exe: str,
    report_html: Union[str, Path],
) -> List[str]:
    report_path = Path(report_html)
    return [
        python_exe,
        "-m",
        "pytest",
        _TEST_ENTRY,
        "-v",
        "-s",
        "--html",
        str(report_path),
        "--self-contained-html",
    ]


def build_subprocess_env(
    base_url: str,
    cases_dir: Union[str, Path],
    base_env: Optional[Mapping[str, str]] = None,
) -> Dict[str, str]:
    env = dict(base_env or {})
    for key in _STRIP_FROM_PARENT:
        env.pop(key, None)
    env["BASE_URL"] = base_url
    env["CASES_DIR"] = str(cases_dir)
    env["RUN_MODE"] = "generate"
    return env


def _tail(text: str, limit: int = _TAIL_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[-limit:]


def run_pytest(
    ui_aitest_root: Union[str, Path],
    python_exe: str,
    report_html: Union[str, Path],
    env: Mapping[str, str],
    timeout_sec: Optional[int] = None,
) -> Dict[str, Any]:
    root = Path(ui_aitest_root)
    test_file = root / _TEST_ENTRY
    if not root.is_dir() or not test_file.is_file():
        raise FileNotFoundError(
            f"ui-aitest root invalid or missing {_TEST_ENTRY}: {root}"
        )

    report_path = Path(report_html)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = build_pytest_command(
        ui_aitest_root=root,
        python_exe=python_exe,
        report_html=report_path,
    )
    timeout = timeout_sec if timeout_sec is not None else default_timeout_sec()

    completed = subprocess.run(
        cmd,
        cwd=root,
        env=dict(env),
        timeout=timeout,
        capture_output=True,
        text=True,
    )

    return {
        "exit_code": completed.returncode,
        "stdout_tail": _tail(completed.stdout or ""),
        "stderr_tail": _tail(completed.stderr or ""),
        "report_path": str(report_path),
    }

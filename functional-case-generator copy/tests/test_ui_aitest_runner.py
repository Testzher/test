from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.execution.ui_aitest_runner import (
    build_pytest_command,
    build_subprocess_env,
    run_pytest,
)


def test_build_pytest_command(tmp_path):
    root = tmp_path
    report = tmp_path / "reports" / "j1" / "report.html"
    cmd = build_pytest_command(
        ui_aitest_root=root,
        python_exe="python",
        report_html=report,
    )
    assert cmd[0] == "python"
    assert "tests/test_ui_cases.py" in cmd or str(root / "tests" / "test_ui_cases.py") in " ".join(cmd)
    assert any("--html" in x or x.endswith("report.html") for x in cmd)
    assert "--self-contained-html" in cmd


def test_build_subprocess_env_sets_cases_dir(tmp_path):
    env = build_subprocess_env(
        base_url="http://x.test",
        cases_dir=tmp_path / "c",
        base_env={"PATH": "x"},
    )
    assert env["BASE_URL"] == "http://x.test"
    assert env["CASES_DIR"] == str(tmp_path / "c")
    assert env["RUN_MODE"] == "generate"
    assert env["PATH"] == "x"


def test_build_subprocess_env_strips_generator_llm_vars(tmp_path):
    """生成器进程的 LLM_* 不能污染 ui-aitest（否则 load_dotenv 无法覆盖）。"""
    env = build_subprocess_env(
        base_url="http://x.test",
        cases_dir=tmp_path / "c",
        base_env={
            "PATH": "x",
            "LLM_API_KEY": "sk-generator",
            "LLM_BASE_URL": "https://api.deepseek.com/chat/completions",
            "LLM_MODEL": "deepseek-chat",
            "OTHER": "keep",
        },
    )
    assert "LLM_API_KEY" not in env
    assert "LLM_BASE_URL" not in env
    assert "LLM_MODEL" not in env
    assert env["OTHER"] == "keep"
    assert env["BASE_URL"] == "http://x.test"


def test_run_pytest_validates_root(tmp_path):
    with pytest.raises(FileNotFoundError, match="test_ui_cases.py"):
        run_pytest(
            ui_aitest_root=tmp_path,
            python_exe="python",
            report_html=tmp_path / "reports" / "j1" / "report.html",
            env={"CASES_DIR": str(tmp_path / "c"), "BASE_URL": "http://x", "RUN_MODE": "generate"},
        )


def test_run_pytest_invokes_subprocess(tmp_path):
    ui_root = tmp_path / "ui-aitest"
    (ui_root / "tests").mkdir(parents=True)
    (ui_root / "tests" / "test_ui_cases.py").write_text("# stub\n", encoding="utf-8")
    report = ui_root / "reports" / "j1" / "report.html"
    env = build_subprocess_env(
        base_url="http://demo.local",
        cases_dir=ui_root / "cases" / "_generated" / "j1",
        base_env={"PATH": "x"},
    )

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "1 passed\n"
    mock_result.stderr = ""

    with patch("src.execution.ui_aitest_runner.subprocess.run", return_value=mock_result) as mock_run:
        result = run_pytest(
            ui_aitest_root=ui_root,
            python_exe="python",
            report_html=report,
            env=env,
            timeout_sec=60,
        )

    assert result["exit_code"] == 0
    assert result["report_path"] == str(report)
    assert "passed" in result["stdout_tail"]
    mock_run.assert_called_once()
    call_kwargs = mock_run.call_args.kwargs
    assert call_kwargs["cwd"] == ui_root
    assert call_kwargs["timeout"] == 60
    assert report.parent.is_dir()

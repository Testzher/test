from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from ui.case_parser import UiCase
from ui.runner import run_ui_case


def _case(tmp_path: Path) -> UiCase:
    return UiCase(
        id="demo",
        name="demo",
        description="desc",
        steps=["点击登录"],
        base_url=None,
        source_path=tmp_path / "demo.md",
    )


@patch("ui.runner.RUN_MODE", "generate")
@patch("ui.runner.write_generated_script")
@patch("ui.runner.execute_playwright_code")
@patch("ui.runner.plan_step_code")
@patch("ui.runner.collect_snapshot")
def test_generate_writes_script_on_success(
    mock_snap, mock_plan, mock_exec, mock_write, tmp_path, monkeypatch
):
    monkeypatch.setattr("ui.runner.GENERATED_DIR", tmp_path)
    mock_snap.return_value = {"elements": []}
    mock_plan.return_value = "page.get_by_role('button', name='登录').click()"
    mock_exec.side_effect = lambda page, code, wait_ms=2000: code
    page = MagicMock()
    case = _case(tmp_path)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    run_ui_case(page, case, run_dir)
    assert mock_write.called
    assert mock_plan.called


@patch("ui.runner.RUN_MODE", "regress")
def test_regress_missing_script_raises(tmp_path, monkeypatch):
    monkeypatch.setattr("ui.runner.GENERATED_DIR", tmp_path)
    page = MagicMock()
    case = _case(tmp_path)
    with pytest.raises(FileNotFoundError):
        run_ui_case(page, case, tmp_path / "run")


@patch("ui.runner.RUN_MODE", "generate")
@patch("ui.runner.CODE_RETRY", 1)
@patch("ui.runner.write_generated_script")
@patch("ui.runner.execute_playwright_code")
@patch("ui.runner.plan_step_code")
@patch("ui.runner.collect_snapshot")
def test_generate_retries_then_skips_write_on_failure(
    mock_snap, mock_plan, mock_exec, mock_write, tmp_path, monkeypatch
):
    monkeypatch.setattr("ui.runner.GENERATED_DIR", tmp_path)
    mock_snap.return_value = {"elements": []}
    mock_plan.side_effect = [
        "page.locator('#bad').click()",
        "page.locator('#still_bad').click()",
    ]
    mock_exec.side_effect = RuntimeError("boom")
    page = MagicMock()
    case = _case(tmp_path)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(RuntimeError, match="boom"):
        run_ui_case(page, case, run_dir)
    assert mock_plan.call_count == 2
    assert mock_plan.call_args_list[1].kwargs.get("previous_error") == "boom"
    assert not mock_write.called


@patch("ui.runner.RUN_MODE", "generate")
def test_invalid_run_mode_raises(tmp_path, monkeypatch):
    monkeypatch.setattr("ui.runner.RUN_MODE", "other")
    page = MagicMock()
    with pytest.raises(ValueError, match="unsupported RUN_MODE"):
        run_ui_case(page, _case(tmp_path), tmp_path / "run")

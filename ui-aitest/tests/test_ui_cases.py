from __future__ import annotations

import pytest

from config import CASES_DIR, LLM_API_KEY, RUN_MODE
from ui.case_parser import UiCase, discover_cases
from ui.runner import run_ui_case
from utils.report_artifacts import new_run_dir

CASES = discover_cases(CASES_DIR) if CASES_DIR.exists() else []


def _case_id(case: UiCase) -> str:
    return case.id


def _skip_reason() -> str | None:
    if not CASES:
        return "no cases"
    if RUN_MODE == "generate" and not LLM_API_KEY:
        return "LLM_API_KEY not set"
    if RUN_MODE == "regress":
        # 允许 parametrize 后单个 case 缺文件时在 runner 内 fail
        return None
    if RUN_MODE not in {"generate", "regress"}:
        return f"bad RUN_MODE={RUN_MODE}"
    return None


reason = _skip_reason()
skip = pytest.mark.skipif(reason is not None, reason=reason or "")


@skip
@pytest.mark.parametrize("case", CASES, ids=[_case_id(c) for c in CASES])
def test_ui_case(page, case: UiCase):
    run_dir = new_run_dir(case.id)
    run_ui_case(page, case, run_dir)

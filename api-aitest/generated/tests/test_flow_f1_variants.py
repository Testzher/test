"""
自动生成的场景变体用例（反向 / 边界）— 请勿手工作为唯一源维护。
权威源：generated/flows/api-flow-2.0-flows.yaml
用例数据：generated/data/cases_f1.json
重新生成：POST /api/generate-testcases 或 python -m tools.generate_testcases
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from utils.assertions import assert_result_code, assert_status_code

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "cases_f1.json"


def _load_cases(key: str):
    doc = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return doc.get(key) or []


def _assert_business_code(resp, case: dict):
    codes = case.get("expected_result_codes")
    if codes:
        body = resp.json()
        actual = body.get("resultCode")
        assert actual in codes, (
            f"resultCode={actual} 不在期望集合 {codes} 中；"
            f"message={body.get('message')}"
        )
        return
    if "expected_result_code" in case:
        assert_result_code(resp, case["expected_result_code"])


def _run_case(api_client, auth_client, case: dict):
    client = auth_client if case.get("need_auth") else api_client
    if case.get("clear_auth"):
        client.clear_auth()
    kwargs = {}
    if case.get("json") is not None:
        kwargs["json"] = case["json"]
    if case.get("params") is not None:
        kwargs["params"] = case["params"]
    return client.request(case["method"], case["path"], **kwargs)


@pytest.mark.scenario
@pytest.mark.generated
class TestFlowF1Variants:
    """F1 — 反向 / 边界用例"""

    @pytest.mark.parametrize(
        "case",
        _load_cases("negative"),
        ids=lambda c: c["case_id"],
    )
    def test_negative(self, api_client, auth_client, case):
        """
        用例类型：反向（异常 / 参数校验）
        用例编号：见 case_id
        """
        resp = _run_case(api_client, auth_client, case)
        assert_status_code(resp, case.get("expected_http_status", 200))
        _assert_business_code(resp, case)

    @pytest.mark.parametrize(
        "case",
        _load_cases("boundary"),
        ids=lambda c: c["case_id"],
    )
    def test_boundary(self, api_client, auth_client, case):
        """
        用例类型：边界值
        用例编号：见 case_id
        """
        resp = _run_case(api_client, auth_client, case)
        assert_status_code(resp, case.get("expected_http_status", 200))
        _assert_business_code(resp, case)


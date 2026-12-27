"""
自动生成的场景化用例 — 请勿手工作为唯一源维护。
权威源：generated/flows/api-flow-2.0-flows.yaml#scenario_id=F5
重新生成：python -m tools.cli codegen
"""

from __future__ import annotations

from pathlib import Path

import pytest

from utils.flow_runner import get_shared_flow_context, run_flow_file

FLOW_PATH = Path(__file__).resolve().parents[1] / "flows" / "api-flow-2.0-flows.yaml"
SCENARIO_ID = "F5"


@pytest.mark.scenario
@pytest.mark.generated

class TestFlowF5:
    """F5 — A 取消待支付订单（纯前台可测）"""

    def test_flow(self, api_client):
        """
        用例编号：F5
        用例名称：A 取消待支付订单（纯前台可测）
        场景说明：见合集 Flow Markdown / YAML description
        """
        run_flow_file(
            api_client,
            FLOW_PATH,
            scenario_id=SCENARIO_ID,
            ctx=get_shared_flow_context(),
        )

"""
自动生成的批量场景化用例 — 从合集 YAML 参数化执行。
权威源：generated/flows/api-flow-2.0-flows.yaml
重新生成：python -m tools.cli codegen

同一 session 共享账号：仅 P0（或首次 includes）注册一次。
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from utils.flow_runner import get_shared_flow_context, run_flow_file

FLOW_PATH = Path(__file__).resolve().parents[1] / "flows" / "api-flow-2.0-flows.yaml"


def _scenario_ids():
    doc = yaml.safe_load(FLOW_PATH.read_text(encoding="utf-8"))
    return [s["scenario_id"] for s in doc.get("scenarios") or []]


@pytest.mark.scenario
@pytest.mark.generated
@pytest.mark.parametrize("scenario_id", _scenario_ids())
def test_mall_flow_batch(api_client, scenario_id):
    """批量执行合集中全部场景（P0、F1～F6），共享同一注册账号。"""
    run_flow_file(
        api_client,
        FLOW_PATH,
        scenario_id=scenario_id,
        ctx=get_shared_flow_context(),
    )

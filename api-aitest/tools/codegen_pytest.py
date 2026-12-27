"""由 Flow YAML（单场景或合集）生成 pytest 薄封装（不覆盖手工 tests/）。"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FLOWS_DIR = ROOT / "generated" / "flows"
OUT_DIR = ROOT / "generated" / "tests"

HEADER_SINGLE = '''\
"""
自动生成的场景化用例 — 请勿手工作为唯一源维护。
权威源：generated/flows/{yaml_name}
重新生成：python -m tools.cli codegen
"""

from __future__ import annotations

from pathlib import Path

import pytest

from utils.flow_runner import get_shared_flow_context, run_flow_file

FLOW_PATH = Path(__file__).resolve().parents[1] / "flows" / "{yaml_name}"


@pytest.mark.scenario
@pytest.mark.generated
{markers}
class {class_name}:
    """{scenario_id} — {name}"""

    def test_flow(self, api_client):
        """
        用例编号：{scenario_id}
        用例名称：{name}
        场景说明：见 Flow Markdown / YAML description
        """
        run_flow_file(api_client, FLOW_PATH, ctx=get_shared_flow_context())
'''

HEADER_BUNDLE = '''\
"""
自动生成的场景化用例 — 请勿手工作为唯一源维护。
权威源：generated/flows/{yaml_name}#scenario_id={scenario_id}
重新生成：python -m tools.cli codegen
"""

from __future__ import annotations

from pathlib import Path

import pytest

from utils.flow_runner import get_shared_flow_context, run_flow_file

FLOW_PATH = Path(__file__).resolve().parents[1] / "flows" / "{yaml_name}"
SCENARIO_ID = "{scenario_id}"


@pytest.mark.scenario
@pytest.mark.generated
{markers}
class {class_name}:
    """{scenario_id} — {name}"""

    def test_flow(self, api_client):
        """
        用例编号：{scenario_id}
        用例名称：{name}
        场景说明：见合集 Flow Markdown / YAML description
        """
        run_flow_file(
            api_client,
            FLOW_PATH,
            scenario_id=SCENARIO_ID,
            ctx=get_shared_flow_context(),
        )
'''

HEADER_BATCH = '''\
"""
自动生成的批量场景化用例 — 从合集 YAML 参数化执行。
权威源：generated/flows/{yaml_name}
重新生成：python -m tools.cli codegen

同一 session 共享账号：仅 P0（或首次 includes）注册一次。
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from utils.flow_runner import get_shared_flow_context, run_flow_file

FLOW_PATH = Path(__file__).resolve().parents[1] / "flows" / "{yaml_name}"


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
'''


def _class_name(scenario_id: str) -> str:
    safe = scenario_id.replace("-", "_")
    return f"TestFlow{safe}"


def codegen_scenario(
    yaml_name: str,
    scenario: dict,
    *,
    from_bundle: bool,
) -> Path:
    tags = scenario.get("tags") or []
    markers = []
    if "need_admin" in tags:
        markers.append("@pytest.mark.skip(reason='need_admin: 依赖后台配货/出库')")
    marker_block = "\n".join(markers)
    template = HEADER_BUNDLE if from_bundle else HEADER_SINGLE
    content = template.format(
        yaml_name=yaml_name,
        class_name=_class_name(scenario["scenario_id"]),
        scenario_id=scenario["scenario_id"],
        name=scenario["name"],
        markers=marker_block,
    )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"test_flow_{scenario['scenario_id'].lower()}.py"
    out.write_text(content, encoding="utf-8")
    return out


def codegen_file(path: Path) -> list[Path]:
    from tools.flow_bundle import is_bundle, iter_scenarios_in_doc

    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    outs: list[Path] = []
    if is_bundle(doc):
        for _, scenario, _sid in iter_scenarios_in_doc(doc, path):
            outs.append(codegen_scenario(path.name, scenario, from_bundle=True))
        batch = OUT_DIR / "test_flow_all_mall.py"
        batch.write_text(HEADER_BATCH.format(yaml_name=path.name), encoding="utf-8")
        outs.append(batch)
        return outs

    outs.append(codegen_scenario(path.name, doc, from_bundle=False))
    return outs


def codegen_all(flows_dir: Path = FLOWS_DIR) -> int:
    from tools.flow_bundle import iter_flow_files

    files = iter_flow_files(flows_dir)
    if not files:
        print(f"[FAIL] 未找到 Flow YAML: {flows_dir}")
        return 1
    init = OUT_DIR / "conftest.py"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not init.exists():
        init.write_text(
            '"""生成用例复用项目根 conftest；此处仅作包标记说明。"""\n',
            encoding="utf-8",
        )
    for path in files:
        for out in codegen_file(path):
            print(f"[OK] {path.name} → {out.name}")
    return 0


def main() -> int:
    return codegen_all()


if __name__ == "__main__":
    sys.exit(main())

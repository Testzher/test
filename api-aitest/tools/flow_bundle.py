"""Flow 单场景 / 合集（bundle）加载与遍历。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import yaml

ROOT = Path(__file__).resolve().parent.parent
FLOWS_DIR = ROOT / "generated" / "flows"
BUNDLE_NAME = "all-mall-flows.yaml"


def is_bundle(doc: dict[str, Any]) -> bool:
    return isinstance(doc, dict) and isinstance(doc.get("scenarios"), list)


def load_yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def resolve_scenario(doc: dict[str, Any], scenario_id: str | None = None) -> dict[str, Any]:
    """从单场景文档或合集中解析出一个场景 Flow。"""
    if not is_bundle(doc):
        return doc
    scenarios = doc["scenarios"]
    if scenario_id is None:
        raise ValueError("合集 YAML 需要指定 scenario_id")
    for sc in scenarios:
        if isinstance(sc, dict) and sc.get("scenario_id") == scenario_id:
            return sc
    raise KeyError(f"合集中未找到 scenario_id={scenario_id}")


def iter_scenarios_in_doc(
    doc: dict[str, Any], source: Path
) -> Iterator[tuple[Path, dict[str, Any], str | None]]:
    """
    产出 (source_path, scenario_doc, scenario_id_in_bundle)。
    单场景文件时 scenario_id_in_bundle 为 None。
    """
    if is_bundle(doc):
        for sc in doc.get("scenarios") or []:
            if isinstance(sc, dict) and sc.get("scenario_id"):
                yield source, sc, sc["scenario_id"]
    else:
        yield source, doc, None


def bundle_path(flows_dir: Path = FLOWS_DIR) -> Path:
    return flows_dir / BUNDLE_NAME


def iter_flow_files(flows_dir: Path = FLOWS_DIR) -> list[Path]:
    """
    若存在合集 all-mall-flows.yaml，则只处理合集（便于批量生成）。
    否则处理目录下全部单场景 yaml。
    """
    bundle = bundle_path(flows_dir)
    if bundle.exists():
        return [bundle]
    return sorted(p for p in flows_dir.glob("*.yaml") if p.name != BUNDLE_NAME)


def merge_split_flows(
    flows_dir: Path = FLOWS_DIR,
    out_path: Path | None = None,
) -> Path:
    """将目录内单场景 yaml（排除合集自身）合并为 all-mall-flows.yaml。"""
    out = out_path or bundle_path(flows_dir)
    files = sorted(
        p
        for p in flows_dir.glob("*.yaml")
        if p.name != BUNDLE_NAME and p.resolve() != out.resolve()
    )
    scenarios: list[dict[str, Any]] = []
    order = {"P0": 0, "F1": 1, "F2": 2, "F3": 3, "F4": 4, "F5": 5, "F6": 6}

    for path in files:
        doc = load_yaml(path)
        if not isinstance(doc, dict) or is_bundle(doc):
            continue
        if "scenario_id" not in doc:
            continue
        scenarios.append(doc)

    scenarios.sort(key=lambda s: order.get(str(s.get("scenario_id")), 99))

    bundle = {
        "version": "1.0",
        "title": "新蜂商城前台 — 场景化 Flow 合集（P0、F1～F6）",
        "description": (
            "由单场景 Flow 合并，供批量校验 / 渲染 / 生成 pytest。"
            "权威批量入口；修改场景后可再执行 python -m tools.cli merge。"
        ),
        "source_docs": [
            "docs/newbee/api.md",
            "docs/newbee/mall-api-flow-full.md",
        ],
        "fallback_data": "generated/data/fallbacks.json",
        "scenarios": scenarios,
    }
    out.write_text(
        yaml.safe_dump(
            bundle,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
            width=100,
        ),
        encoding="utf-8",
    )
    return out

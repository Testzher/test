"""将 Flow YAML 渲染为含 6 项必填内容的 Markdown。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
FLOWS_DIR = ROOT / "generated" / "flows"


def _fmt_value_ref(ref: Any) -> str:
    if not isinstance(ref, dict):
        return str(ref)
    source = ref.get("source", "")
    if source == "static":
        return f"静态 `{ref.get('value')!r}`"
    if source == "dynamic":
        return f"动态 ← `{ref.get('from')}`"
    if source == "derived":
        t = ref.get("transform", "")
        return f"派生 `{ref.get('from')}` → {t}"
    if source == "context":
        return f"上下文 `{ref.get('from')}`"
    if source == "fallback":
        return f"兜底 `{ref.get('fallback_ref')}`"
    return str(ref)


def render_flow(doc: dict[str, Any]) -> str:
    lines: list[str] = []
    sid = doc["scenario_id"]
    lines.append(f"# {sid} — {doc['name']}")
    lines.append("")
    lines.append("## 1. 场景说明")
    lines.append("")
    lines.append(doc["description"].strip())
    lines.append("")
    if doc.get("preconditions"):
        lines.append("**前置条件：**")
        lines.append("")
        for p in doc["preconditions"]:
            lines.append(f"- {p}")
        lines.append("")
    if doc.get("includes"):
        lines.append(f"**复用前置场景：** {', '.join(doc['includes'])}")
        lines.append("")

    lines.append("## 2. 场景化接口链路执行步骤")
    lines.append("")
    lines.append("```text")
    for step in doc["steps"]:
        auth = "需 token" if step.get("auth") else "无需 token"
        lines.append(
            f"[{step['step']}] {step['method']} {step['path']}  # {step['name']}（{auth}）"
        )
    lines.append("```")
    lines.append("")

    lines.append("## 3. 接口间参数依赖以及依赖关系")
    lines.append("")
    lines.append("| 参数 | 产出步骤 | 消费步骤 | 产出路径 | 兜底 | 备注 |")
    lines.append("|------|----------|----------|----------|------|------|")
    for dep in doc.get("dependencies") or []:
        consumers = ", ".join(str(c) for c in dep.get("consumers") or [])
        lines.append(
            "| {param} | {prod} | {cons} | {path} | {fb} | {note} |".format(
                param=dep.get("param", ""),
                prod=dep.get("producer_step", ""),
                cons=consumers,
                path=dep.get("producer_path", ""),
                fb=dep.get("fallback_ref", ""),
                note=dep.get("note", ""),
            )
        )
    lines.append("")

    lines.append("## 4. 每一步接口断言内容")
    lines.append("")
    for step in doc["steps"]:
        lines.append(f"### 步骤 {step['step']} — {step['name']}")
        lines.append("")
        lines.append(f"- 方法/路径：`{step['method']} {step['path']}`")
        lines.append(f"- 鉴权：{'是' if step.get('auth') else '否'}")
        req = step.get("request") or {}
        for section, label in (
            ("path_params", "Path 参数"),
            ("query", "Query"),
            ("body", "Body"),
        ):
            block = req.get(section) or {}
            if block:
                lines.append(f"- {label}：")
                for k, v in block.items():
                    lines.append(f"  - `{k}`: {_fmt_value_ref(v)}")
        lines.append("- 断言：")
        for a in step.get("assertions") or []:
            extra = ""
            if a.get("path"):
                extra += f" path=`{a['path']}`"
            if "expected" in a:
                extra += f" expected=`{a['expected']}`"
            if a.get("keys"):
                extra += f" keys=`{a['keys']}`"
            lines.append(f"  - `{a.get('type')}`{extra}")
        if step.get("extracts"):
            lines.append("- 产出：")
            for ext in step["extracts"]:
                lines.append(f"  - `{ext['name']}` ← `{ext['from']}`")
        lines.append("")

    lines.append("## 5. 兜底数据")
    lines.append("")
    has_fb = False
    for step in doc["steps"]:
        fb = step.get("fallback")
        if isinstance(fb, dict):
            has_fb = True
            lines.append(
                f"- 步骤 {step['step']}（{step['name']}）："
                f"strategy=`{fb.get('strategy')}`，data_ref=`{fb.get('data_ref')}`"
            )
            if fb.get("description"):
                lines.append(f"  - {fb['description']}")
            if fb.get("compensate_step"):
                lines.append(f"  - 补偿步骤：{fb['compensate_step']}")
    for dep in doc.get("dependencies") or []:
        if dep.get("fallback_ref"):
            has_fb = True
            lines.append(
                f"- 依赖参数 `{dep['param']}` 兜底：`{dep['fallback_ref']}`"
            )
    if not has_fb:
        lines.append("- 本场景无步骤级兜底；公共兜底见 `generated/data/fallbacks.json`。")
    lines.append("")
    lines.append("公共兜底文件：`api-aitest/generated/data/fallbacks.json`")
    lines.append("")

    lines.append("## 6. 执行步骤编号一览")
    lines.append("")
    lines.append("| 步骤 | 接口 | 说明 |")
    lines.append("|------|------|------|")
    for step in doc["steps"]:
        lines.append(
            f"| {step['step']} | `{step['method']} {step['path']}` | {step['name']} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_file(path: Path) -> list[Path]:
    from tools.flow_bundle import is_bundle, iter_scenarios_in_doc

    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    outs: list[Path] = []
    if is_bundle(doc):
        parts: list[str] = []
        parts.append(f"# {doc.get('title') or '场景化 Flow 合集'}")
        parts.append("")
        if doc.get("description"):
            parts.append(str(doc["description"]).strip())
            parts.append("")
        parts.append(f"- version: `{doc.get('version', '')}`")
        if doc.get("source_docs"):
            parts.append("- 源文档：")
            for s in doc["source_docs"]:
                parts.append(f"  - `{s}`")
        if doc.get("fallback_data"):
            parts.append(f"- 兜底数据：`{doc['fallback_data']}`")
        parts.append("")
        parts.append("## 场景索引")
        parts.append("")
        parts.append("| 场景 ID | 名称 |")
        parts.append("|--------|------|")
        for sc in doc.get("scenarios") or []:
            parts.append(f"| {sc.get('scenario_id')} | {sc.get('name')} |")
        parts.append("")
        for _, scenario, sid in iter_scenarios_in_doc(doc, path):
            parts.append("---")
            parts.append("")
            parts.append(render_flow(scenario))
            # 同步写出单场景 md，便于对照
            single_md = path.parent / f"{sid}-{_slug(scenario.get('name', ''))}.md"
            # 保持与既有命名兼容：优先已有单场景文件名模式
            legacy = _legacy_md_name(sid)
            single_md = path.parent / legacy if legacy else single_md
            single_md.write_text(render_flow(scenario), encoding="utf-8")
            outs.append(single_md)
        out = path.with_suffix(".md")
        out.write_text("\n".join(parts), encoding="utf-8")
        outs.insert(0, out)
        return outs

    out = path.with_suffix(".md")
    out.write_text(render_flow(doc), encoding="utf-8")
    return [out]


def _slug(name: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in name).strip("-")[:40] or "flow"


def _legacy_md_name(scenario_id: str) -> str | None:
    mapping = {
        "P0": "P0-register-login.md",
        "F1": "F1-order-pay.md",
        "F2": "F2-browse-search.md",
        "F3": "F3-cart.md",
        "F4": "F4-address.md",
        "F5": "F5-order-cancel.md",
        "F6": "F6-user-profile.md",
    }
    return mapping.get(scenario_id)


def render_all(flows_dir: Path = FLOWS_DIR) -> int:
    from tools.flow_bundle import iter_flow_files

    files = iter_flow_files(flows_dir)
    if not files:
        print(f"[FAIL] 未找到 Flow YAML: {flows_dir}")
        return 1
    for path in files:
        outs = render_file(path)
        for out in outs:
            print(f"[OK] {path.name} → {out.name}")
    return 0


def main() -> int:
    return render_all()


if __name__ == "__main__":
    sys.exit(main())

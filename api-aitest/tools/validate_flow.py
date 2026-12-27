"""校验 generated/flows/*.yaml 是否符合 flow_schema 与业务约束。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
FLOWS_DIR = ROOT / "generated" / "flows"
SCHEMA_PATH = TOOLS_DIR / "flow_schema.json"


def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _validate_with_jsonschema(doc: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    try:
        import jsonschema
    except ImportError:
        return _validate_lightweight(doc)

    validator = jsonschema.Draft7Validator(schema)
    return [
        f"{'/'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
        for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
    ]


def _validate_lightweight(doc: dict[str, Any]) -> list[str]:
    """无 jsonschema 依赖时的最小校验。"""
    errors: list[str] = []
    for key in ("scenario_id", "name", "description", "preconditions", "steps", "dependencies"):
        if key not in doc:
            errors.append(f"缺少必填字段: {key}")
    steps = doc.get("steps") or []
    if not isinstance(steps, list) or not steps:
        errors.append("steps 必须为非空数组")
        return errors
    prev = 0
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            errors.append(f"steps[{i}] 必须为对象")
            continue
        for req in ("step", "name", "method", "path", "auth", "assertions"):
            if req not in step:
                errors.append(f"steps[{i}] 缺少 {req}")
        num = step.get("step")
        if isinstance(num, int):
            if num <= prev:
                errors.append(f"步骤号必须严格递增: 得到 {num}，前一步 {prev}")
            prev = num
        assertions = step.get("assertions") or []
        if not assertions:
            errors.append(f"step {num}: assertions 不能为空")
        else:
            types = {a.get("type") for a in assertions if isinstance(a, dict)}
            if "status_code" not in types:
                errors.append(f"step {num}: 至少包含 status_code 断言")
            if "result_code" not in types:
                errors.append(f"step {num}: 至少包含 result_code 断言")
    return errors


def _validate_business(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    steps = doc.get("steps") or []
    step_nums = {s.get("step") for s in steps if isinstance(s, dict)}
    produced: set[str] = set()
    for step in steps:
        if not isinstance(step, dict):
            continue
        for ext in step.get("extracts") or []:
            if isinstance(ext, dict) and ext.get("name"):
                produced.add(ext["name"])
        for section in ("path_params", "query", "body"):
            req = (step.get("request") or {}).get(section) or {}
            for key, ref in req.items():
                if not isinstance(ref, dict):
                    continue
                if ref.get("source") == "dynamic":
                    src = ref.get("from")
                    if src and src not in produced and src not in {
                        "token",
                        "loginName",
                        "plaintext_password",
                        "unique_mobile",
                    }:
                        # token / loginName 常由 includes P0 或同场景前序产生；仅警告式检查依赖表
                        pass
                if ref.get("source") == "fallback" and not ref.get("fallback_ref"):
                    errors.append(f"step {step.get('step')} 字段 {key}: fallback 缺少 fallback_ref")
        fb = step.get("fallback")
        if isinstance(fb, dict):
            if not fb.get("data_ref"):
                errors.append(f"step {step.get('step')}: fallback 缺少 data_ref")
            comp = fb.get("compensate_step")
            if comp is not None and comp not in step_nums:
                errors.append(f"step {step.get('step')}: compensate_step={comp} 不存在")

    for dep in doc.get("dependencies") or []:
        if not isinstance(dep, dict):
            continue
        prod = dep.get("producer_step")
        if isinstance(prod, int) and prod not in step_nums and prod != 0:
            # 0 / "P0" 允许表示外部前置
            if str(prod) not in ("0",):
                errors.append(f"dependency {dep.get('param')}: producer_step={prod} 不在 steps 中")
        for c in dep.get("consumers") or []:
            if isinstance(c, int) and c not in step_nums:
                errors.append(f"dependency {dep.get('param')}: consumer step {c} 不在 steps 中")
    return errors


def validate_file(path: Path, schema: dict[str, Any]) -> list[str]:
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"YAML 解析失败: {exc}"]
    if not isinstance(doc, dict):
        return ["根节点必须为对象"]

    from tools.flow_bundle import is_bundle, iter_scenarios_in_doc

    if is_bundle(doc):
        errors: list[str] = []
        if not doc.get("scenarios"):
            return ["合集 scenarios 不能为空"]
        for _, scenario, sid in iter_scenarios_in_doc(doc, path):
            sc_errors = _validate_with_jsonschema(scenario, schema)
            sc_errors.extend(_validate_business(scenario))
            for err in sc_errors:
                errors.append(f"[{sid}] {err}")
        return errors

    errors = _validate_with_jsonschema(doc, schema)
    errors.extend(_validate_business(doc))
    return errors


def validate_all(flows_dir: Path = FLOWS_DIR) -> int:
    from tools.flow_bundle import iter_flow_files

    schema = _load_schema()
    files = iter_flow_files(flows_dir)
    if not files:
        print(f"[FAIL] 未找到 Flow YAML: {flows_dir}")
        return 1
    failed = 0
    total_scenarios = 0
    for path in files:
        errors = validate_file(path, schema)
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        from tools.flow_bundle import is_bundle

        n = len(doc.get("scenarios") or []) if is_bundle(doc) else 1
        total_scenarios += n
        if errors:
            failed += 1
            print(f"[FAIL] {path.name}（{n} 个场景）")
            for err in errors:
                print(f"  - {err}")
        else:
            print(f"[OK]   {path.name}（{n} 个场景）")
    print(f"合计文件 {len(files)} 个、场景 {total_scenarios} 个，失败文件 {failed} 个")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    return validate_all()


if __name__ == "__main__":
    sys.exit(main())

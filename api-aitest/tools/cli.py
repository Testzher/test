"""场景化生成 CLI：merge | validate | render | codegen | all。"""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="API 场景化 Flow 工具")
    parser.add_argument(
        "command",
        choices=["merge", "validate", "render", "codegen", "all"],
        help="执行动作：merge=合并单场景为合集；all=validate+render+codegen",
    )
    args = parser.parse_args(argv)

    from tools import codegen_pytest, flow_bundle, render_flow_md, validate_flow

    if args.command == "merge":
        out = flow_bundle.merge_split_flows()
        doc = flow_bundle.load_yaml(out)
        n = len(doc.get("scenarios") or [])
        ids = [s.get("scenario_id") for s in doc.get("scenarios") or []]
        print(f"[OK] 已合并 → {out}")
        print(f"     场景数：{n} — {', '.join(str(i) for i in ids)}")
        return 0
    if args.command == "validate":
        return validate_flow.validate_all()
    if args.command == "render":
        return render_flow_md.render_all()
    if args.command == "codegen":
        return codegen_pytest.codegen_all()

    # all：若尚无合集则先 merge
    if not flow_bundle.bundle_path().exists():
        out = flow_bundle.merge_split_flows()
        print(f"[OK] 自动合并 → {out}")
    code = validate_flow.validate_all()
    if code != 0:
        return code
    code = render_flow_md.render_all()
    if code != 0:
        return code
    return codegen_pytest.codegen_all()


if __name__ == "__main__":
    sys.exit(main())

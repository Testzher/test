#!/usr/bin/env python3
"""Repair an existing generated test-case markdown file against a PRD."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.case_merge import repair_generated_cases  # noqa: E402
from src.utils.config import load_settings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Repair generated functional test cases")
    parser.add_argument("--prd", required=True, help="PRD markdown path")
    parser.add_argument("--cases", required=True, help="Generated cases markdown path")
    parser.add_argument("--output", help="Output path (default: <cases>_repaired.md)")
    args = parser.parse_args()

    prd_path = Path(args.prd)
    cases_path = Path(args.cases)
    out_path = Path(args.output) if args.output else cases_path.with_name(
        cases_path.stem + "_repaired.md"
    )

    prd_content = prd_path.read_text(encoding="utf-8")
    cases_content = cases_path.read_text(encoding="utf-8")

    gen = load_settings().get("test_case_generation", {})
    default_budget = (
        int(gen.get("max_cases_per_feature_p0", 3)),
        int(gen.get("max_cases_per_feature_p1", 4)),
        int(gen.get("max_cases_per_feature_total", 8)),
    )

    repaired, stats = repair_generated_cases(
        cases_content,
        prd_content,
        default_budget=default_budget,
        global_modules=list(gen.get("global_cross_modules", []) or []),
    )
    out_path.write_text(repaired, encoding="utf-8")

    report_path = out_path.with_suffix(".quality_report.json")
    report_path.write_text(
        json.dumps({"input": str(cases_path), "output": str(out_path), **stats}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"✅ Repaired: {out_path}")
    print(f"📊 Stats: {json.dumps(stats, ensure_ascii=False)}")
    print(f"📊 Report: {report_path}")


if __name__ == "__main__":
    main()

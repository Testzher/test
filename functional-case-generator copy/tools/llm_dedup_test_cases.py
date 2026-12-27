#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对已有功能用例 Markdown 执行 LLM 全局去重（与生成管线相同配置）。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="LLM 全局去重已有测试用例 MD")
    parser.add_argument("cases_md", type=Path, help="用例 Markdown 路径")
    parser.add_argument(
        "--prd",
        type=Path,
        default=None,
        help="对应 PRD（可选，用于优化提示词标题白名单）",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="输出路径（默认：原文件名 + _deduped.md）",
    )
    parser.add_argument("--category", default=None, help="产品类别，默认从配置读取")
    args = parser.parse_args()

    cases_path = args.cases_md.resolve()
    if not cases_path.is_file():
        print(f"❌ 文件不存在: {cases_path}", file=sys.stderr)
        return 1

    content = cases_path.read_text(encoding="utf-8")
    prd_content = ""
    if args.prd and args.prd.is_file():
        prd_content = args.prd.read_text(encoding="utf-8")

    from src.utils.read_file import optimize_test_cases_with_llm

    print(f"🔄 LLM 全局去重: {cases_path} ({len(content)} 字符)")
    out = optimize_test_cases_with_llm(
        content, category=args.category, prd_content=prd_content
    )
    if not out or "失败" in out or len(out) < 100:
        print("❌ 去重失败或结果过短", file=sys.stderr)
        return 2

    dest = args.output
    if dest is None:
        stem = cases_path.stem
        dest = cases_path.with_name(f"{stem}_deduped.md")
    else:
        dest = dest.resolve()

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(out, encoding="utf-8")
    print(f"✅ 已写入: {dest} ({len(out)} 字符)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

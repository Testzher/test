#!/usr/bin/env python3
"""功能用例生成 CLI。"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.agents.super_test_agent import SuperTestAgent
from src.utils.read_file import generate_test_cases


def main() -> int:
    parser = argparse.ArgumentParser(description="从需求/PRD 文档生成功能测试用例（默认不走知识库）")
    parser.add_argument(
        "--prd",
        default="docs/example_prd.md",
        help="需求/PRD 文件路径（.md/.txt；相对项目根或绝对路径）",
    )
    parser.add_argument(
        "--output",
        default="",
        help="输出文件路径；留空则自动写入 output/functional_cases/generated/",
    )
    parser.add_argument(
        "--category",
        default="",
        help="知识库产品类别；仅在 --use-kb 时有效",
    )
    parser.add_argument(
        "--use-kb",
        action="store_true",
        help="启用知识库检索（默认关闭；开启时需同时提供 --category）",
    )
    args = parser.parse_args()

    prd_path = Path(args.prd)
    if not prd_path.is_absolute():
        prd_path = PROJECT_ROOT / prd_path
    if not prd_path.exists():
        print(f"❌ PRD 文件不存在: {prd_path}")
        return 1

    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = PROJECT_ROOT / output_path
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        stem = prd_path.stem
        output_path = (
            PROJECT_ROOT
            / "output"
            / "functional_cases"
            / "generated"
            / f"{stem}_test_cases_{ts}.xmind"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    category = args.category.strip() or None
    use_kb = bool(args.use_kb and category)

    print(f"📄 PRD: {prd_path}")
    print(f"📝 输出: {output_path}")
    print(f"🤖 LLM: DashScope/Qwen（见 config/settings.yaml → qwen）")
    print(f"📚 知识库: {'启用' if use_kb else '禁用（默认，仅基于文档生成）'}")

    with SuperTestAgent() as agent:
        result = generate_test_cases(
            agent=agent,
            md_filepath=str(prd_path),
            project_root=str(PROJECT_ROOT),
            dest_file=str(output_path),
            category=category,
            use_knowledge_base=use_kb,
        )

    out = result.get("dest_file", str(output_path)) if isinstance(result, dict) else str(output_path)
    print(f"\n✅ 用例生成完成: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

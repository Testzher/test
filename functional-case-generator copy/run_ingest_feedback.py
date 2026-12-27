#!/usr/bin/env python3
"""人工摄取反馈，更新本地 memory/*.yaml。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.memory.extractor import ingest_feedback


def main() -> int:
    parser = argparse.ArgumentParser(description="摄取采纳用例/质量报告，更新本地记忆")
    parser.add_argument("--adopted", default="", help="采纳/优化后的用例 Markdown 路径")
    parser.add_argument("--baseline", default="", help="优化前基线用例 Markdown 路径")
    parser.add_argument("--quality-report", default="", help="quality_report.json 路径")
    parser.add_argument("--rejected", default="", help="驳回用例 Markdown 路径（负向采纳反馈）")
    parser.add_argument("--kb-feedback", default="", help="知识库正负反馈 JSON 路径")
    parser.add_argument("--module", default="", help="可选：仅处理指定 PRD 模块标题")
    args = parser.parse_args()

    if not any([args.adopted, args.baseline, args.quality_report, args.rejected, args.kb_feedback]):
        print("❌ 至少提供 --adopted、--baseline、--quality-report、--rejected 或 --kb-feedback 之一")
        return 1

    def resolve(p: str) -> str:
        if not p:
            return ""
        path = Path(p)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {path}")
        return str(path)

    try:
        adopted = resolve(args.adopted)
        baseline = resolve(args.baseline)
        report = resolve(args.quality_report)
        rejected = resolve(args.rejected)
        kb_feedback = resolve(args.kb_feedback)
    except FileNotFoundError as e:
        print(f"❌ {e}")
        return 1

    stats = ingest_feedback(
        adopted_path=adopted or None,
        baseline_path=baseline or None,
        quality_report_path=report or None,
        rejected_path=rejected or None,
        kb_feedback_path=kb_feedback or None,
        module=args.module.strip(),
        project_root=PROJECT_ROOT,
    )
    print(f"✅ 记忆摄取完成: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""功能用例 Markdown 后处理与质量分析。"""

from __future__ import annotations

import re
from typing import Dict, List


_CASE_FIELD_HEADING_RE = re.compile(
    r"^#{4,6}\s*(?:用例ID|用例编号|功能点|优先级|用例依赖|前置条件|操作步骤|预期结果)",
    re.IGNORECASE,
)


def postprocess_merged_functional_case_body(
    text: str,
    *,
    content_dedup_enabled: bool = False,
) -> str:
    """清理 LLM 输出噪声并规范化用例 Markdown 结构。"""
    if not (text or "").strip():
        return text or ""

    t = text.replace("\r\n", "\n").strip()
    t = re.sub(r"^```(?:markdown|md)?\s*\n", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\n```\s*$", "", t)
    t = re.sub(r"(?m)^#+\s*用例合集\s*\n?", "", t)

    lines: List[str] = []
    for line in t.split("\n"):
        stripped = line.strip()
        if re.match(r"^#{1,3}\s+", stripped) and not stripped.startswith("####"):
            if "功能模块" in stripped or stripped.startswith("# 用例"):
                continue
        lines.append(line.rstrip())

    t = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return t.rstrip() + "\n" if t else ""


def analyze_functional_case_markdown(text: str) -> Dict[str, int]:
    """统计用例文档格式质量指标。"""
    metrics = {
        "field_heading_issues": 0,
        "field_heading_fixable": 0,
        "orphan_field_blocks": 0,
        "duplicate_h3_titles": 0,
    }
    if not (text or "").strip():
        return metrics

    seen_h3: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("### ") and not line.startswith("####"):
            title = line[4:].strip()
            if title in seen_h3:
                metrics["duplicate_h3_titles"] += 1
            seen_h3.add(title)
        if re.match(r"^#{5,6}\s+", line) and not _CASE_FIELD_HEADING_RE.match(line):
            metrics["field_heading_issues"] += 1
    return metrics

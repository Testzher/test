"""对比原始生成稿与优化/采纳稿，提取可学习的差异。"""

from __future__ import annotations

import hashlib
import re
from typing import Dict, List, Tuple

from src.utils.requirement_structuring import split_case_blocks

_CASE_ID_RE = re.compile(
    r"(?:####|#####)\s*(?:用例ID|用例编号)[：:]\s*(.+)",
    re.IGNORECASE,
)
_FEATURE_POINT_RE = re.compile(r"功能点[：:]\s*(.+)", re.MULTILINE)
_STEPS_RE = re.compile(r"操作步骤[：:]\s*\n([\s\S]*?)(?=\n#{4,6}\s*预期结果|\Z)", re.MULTILINE)
_EXPECTED_RE = re.compile(r"预期结果[：:]\s*\n([\s\S]*?)(?=\n#{3,6}\s|\Z)", re.MULTILINE)


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _case_key(block: str) -> str:
    m = _CASE_ID_RE.search(block)
    if m:
        return _normalize_text(m.group(1)).lower()
    return hashlib.md5(block.encode("utf-8")).hexdigest()[:12]


def _extract_field(block: str, pattern: re.Pattern) -> str:
    m = pattern.search(block)
    return _normalize_text(m.group(1)) if m else ""


def index_case_blocks(md_text: str) -> Dict[str, str]:
    """将 Markdown 用例块按用例 ID 索引。"""
    _, blocks = split_case_blocks(md_text or "")
    return {_case_key(b): b for b in blocks if b.strip()}


def diff_case_documents(baseline_md: str, adopted_md: str) -> List[Dict[str, str]]:
    """
    对比 baseline 与 adopted，返回字段级差异列表。
    每项: case_id, field, baseline, adopted
    """
    base_map = index_case_blocks(baseline_md)
    adopt_map = index_case_blocks(adopted_md)
    diffs: List[Dict[str, str]] = []

    for key, adopt_block in adopt_map.items():
        base_block = base_map.get(key)
        case_id = _extract_field(adopt_block, _CASE_ID_RE) or key
        if not base_block:
            diffs.append({
                "case_id": case_id,
                "field": "whole_case",
                "baseline": "",
                "adopted": adopt_block[:500],
                "change_type": "added",
            })
            continue

        for field_name, pattern in (
            ("feature_point", _FEATURE_POINT_RE),
            ("steps", _STEPS_RE),
            ("expected", _EXPECTED_RE),
        ):
            b_val = _extract_field(base_block, pattern)
            a_val = _extract_field(adopt_block, pattern)
            if b_val and a_val and b_val != a_val:
                diffs.append({
                    "case_id": case_id,
                    "field": field_name,
                    "baseline": b_val[:400],
                    "adopted": a_val[:400],
                    "change_type": "modified",
                })
    return diffs


def summarize_diffs_for_rules(diffs: List[Dict[str, str]], max_items: int = 8) -> List[Dict[str, str]]:
    """将 diff 列表压缩为 generation_pattern 候选。"""
    rules: List[Dict[str, str]] = []
    for d in diffs[:max_items]:
        field = d.get("field", "")
        if field == "feature_point":
            rules.append({
                "rule_id": f"diff-fp-{hashlib.md5(d['case_id'].encode()).hexdigest()[:8]}",
                "description": f"用例 {d['case_id']} 功能点应使用 PRD 标题",
                "wrong_example": d.get("baseline", ""),
                "correct_example": d.get("adopted", ""),
                "note": "来自优化前后 diff",
            })
        elif field in ("steps", "expected"):
            rules.append({
                "rule_id": f"diff-{field}-{hashlib.md5(d['case_id'].encode()).hexdigest()[:8]}",
                "description": f"用例 {d['case_id']} 的{field}表述需更具体可执行",
                "wrong_example": d.get("baseline", ""),
                "correct_example": d.get("adopted", ""),
                "note": "来自优化前后 diff",
            })
    return rules

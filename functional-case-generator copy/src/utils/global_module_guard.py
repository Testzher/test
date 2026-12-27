"""全局规范章节（2.x）检测与兜底用例合成。"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from src.utils.prd_normalizer import extract_prd_business_modules, section_number_prefix
from src.utils.prd_testable_items import (
    extract_testable_items_from_module,
    synthesize_cases_from_items,
)

_MODULE_H3_RE = re.compile(r"^###\s+(\d+\.\d+)\s+(.+)$")


def _prefix_matches(num: str, prefix_pattern: str) -> bool:
    base = prefix_pattern.rstrip(".")
    return num == base or num.startswith(f"{base}.")


def _detect_global_modules_from_prd(
    prd_content: str,
    *,
    global_prefix_pattern: str = "2.",
) -> List[str]:
    modules = extract_prd_business_modules(
        prd_content,
        business_section_prefix="3.",
        global_section_prefix=global_prefix_pattern.rstrip("."),
    )
    titles: List[str] = []
    for title, _ in modules:
        num = section_number_prefix(title) or ""
        if num and _prefix_matches(num, global_prefix_pattern):
            titles.append(title)
    if titles:
        return titles

    for raw in (prd_content or "").splitlines():
        m = _MODULE_H3_RE.match(raw.strip())
        if not m:
            continue
        num, name = m.group(1), m.group(2).strip()
        if _prefix_matches(num, global_prefix_pattern):
            titles.append(f"{num} {name}")
    return list(dict.fromkeys(titles))


def is_global_norm_module(section_title: str, *, global_prefix_pattern: str = "2.") -> bool:
    num = section_number_prefix(section_title) or ""
    return bool(num and _prefix_matches(num, global_prefix_pattern))


def capability_guard_applies(section_title: str, module_desc: str = "") -> bool:
    if is_global_norm_module(section_title):
        return False
    num = section_number_prefix(section_title) or ""
    return bool(num.startswith("3."))


def build_fallback_case_block(
    section_title: str,
    *,
    case_id: str,
    priority: str,
    scenario: str,
    steps: str,
    expected: str,
) -> str:
    return (
        f"#### 用例ID：{case_id}\n"
        f"##### 优先级：{priority}\n"
        f"##### 功能点：{section_title}\n"
        f"##### 用例依赖：无\n"
        f"##### 操作步骤\n{steps}\n"
        f"##### 预期结果：\n{expected}"
    )


def synthesize_module_fallback_cases(
    section_title: str,
    module_desc: str,
    *,
    max_cases: int = 3,
) -> List[str]:
    items = extract_testable_items_from_module(section_title, module_desc)
    if not items:
        return []
    return synthesize_cases_from_items(section_title, items, max_cases=max_cases)


def recover_global_and_fallback_sections(
    md_text: str,
    *,
    prd_content: str,
    global_modules: Optional[List[str]] = None,
    feature_desc_map: Optional[Dict[str, str]] = None,
    global_prefix_pattern: str = "2.",
) -> Tuple[str, int]:
    if not global_modules:
        global_modules = _detect_global_modules_from_prd(
            prd_content, global_prefix_pattern=global_prefix_pattern
        )
    if not global_modules:
        return md_text, 0

    present = set()
    for raw in (md_text or "").splitlines():
        m = re.match(r"^##\s+(.+)$", raw.strip())
        if m:
            present.add(m.group(1).strip())

    recovered = 0
    parts = [md_text.rstrip()] if md_text.strip() else []
    feature_desc_map = feature_desc_map or {}

    for mod in global_modules:
        canonical = mod.strip()
        if canonical in present:
            continue
        desc = feature_desc_map.get(canonical, "")
        if not desc:
            for title, body in extract_prd_business_modules(prd_content):
                if title.strip() == canonical or canonical in title:
                    desc = body
                    break
        blocks = synthesize_module_fallback_cases(canonical, desc)
        if not blocks:
            continue
        parts.append(f"## {canonical}\n\n" + "\n\n".join(blocks))
        recovered += 1

    merged = "\n\n".join(p for p in parts if p).strip() + "\n"
    return merged, recovered

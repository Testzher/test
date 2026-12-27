"""
Normalize mall-style PRDs (modules at ### under ## 功能模块详解) for case generation.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

_MODULE_H3_RE = re.compile(r"^###\s+(\d+\.\d+)\s+(.+)$")
_MODULE_H2_RE = re.compile(r"^##\s+(\d+\.\d+)\s+(.+)$")
_SECTION_NUM_RE = re.compile(r"^(\d+(?:\.\d+)*)")


def section_number_prefix(text: str) -> Optional[str]:
    """Extract leading section number like 3.1 from a title token."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    token = stripped.split(None, 1)[0]
    m = _SECTION_NUM_RE.match(token)
    return m.group(1) if m else None


def extract_prd_business_modules(
    prd_content: str,
    *,
    include_sections: Optional[List[str]] = None,
    business_section_prefix: str = "3.",
    global_section_prefix: str = "2.",
) -> List[Tuple[str, str]]:
    """
    Extract business modules as (canonical_title, body).

    Supports:
    - ``### 3.1 首页`` under ``## 3. ...`` (business_section_prefix)
    - ``## 3.1 首页`` directly under core section
    - Optional ``### 2.x`` under ``## 2. ...`` (global_section_prefix) when listed in include_sections
    """
    if not (prd_content or "").strip():
        return []

    include_nums = set()
    if include_sections:
        for sec in include_sections:
            num = section_number_prefix(sec)
            if num:
                include_nums.add(num)

    lines = prd_content.replace("\r\n", "\n").split("\n")
    modules: List[Tuple[str, str]] = []
    current_title: Optional[str] = None
    current_body: List[str] = []
    in_function_section = False
    in_global_section = False

    def flush() -> None:
        nonlocal current_title, current_body
        if current_title is not None:
            modules.append((current_title, "\n".join(current_body).strip()))
        current_title = None
        current_body = []

    for line in lines:
        stripped = line.strip()
        # Parent section: ## 3. ...  but NOT ## 3.1 (sub-section)
        if re.match(rf"^##\s+{re.escape(business_section_prefix.rstrip('.'))}\.(?!\d)", stripped):
            in_function_section = True
            in_global_section = False
            continue
        if re.match(rf"^##\s+{re.escape(global_section_prefix.rstrip('.'))}\.(?!\d)", stripped):
            in_global_section = True
            in_function_section = False
            continue
        if in_function_section and re.match(r"^##\s+\d+\.\s+", stripped) and "功能模块" not in stripped:
            flush()
            in_function_section = False
        if in_global_section and re.match(r"^##\s+\d+\.\s+", stripped):
            flush()
            in_global_section = False

        h3 = _MODULE_H3_RE.match(stripped)
        h2 = _MODULE_H2_RE.match(stripped)
        if h3:
            num = h3.group(1)
            title = f"{h3.group(1)} {h3.group(2).strip()}"
            if in_function_section or num.startswith(business_section_prefix):
                flush()
                current_title = title
                current_body = []
                continue
            if in_global_section and num in include_nums:
                flush()
                current_title = title
                current_body = []
                continue
        if h2 and h2.group(1).startswith(business_section_prefix):
            flush()
            current_title = f"{h2.group(1)} {h2.group(2).strip()}"
            current_body = []
            continue
        if h2 and include_nums:
            num = h2.group(1)
            if num in include_nums:
                flush()
                current_title = f"{h2.group(1)} {h2.group(2).strip()}"
                current_body = []
                continue

        if current_title is not None:
            current_body.append(line)

    flush()
    return modules


def extract_prd_module_titles(
    prd_content: str,
    *,
    cross_sections: Optional[List[str]] = None,
) -> List[str]:
    titles = [
        title
        for title, _ in extract_prd_business_modules(
            prd_content, include_sections=cross_sections
        )
    ]
    # Supplement with cross_sections not already in titles
    if cross_sections:
        existing = set(titles)
        for sec in cross_sections:
            if sec not in existing:
                titles.insert(0, sec)
    return titles


def build_module_title_map(
    prd_content: str,
    *,
    cross_sections: Optional[List[str]] = None,
) -> Dict[str, str]:
    """
    Map module keys to canonical titles.

    Keys: full title, numeric prefix (3.1), normalized name (首页).
    Also includes entries for cross_sections that may not appear in prd_content.
    """
    mapping: Dict[str, str] = {}
    for title, _ in extract_prd_business_modules(
        prd_content, include_sections=cross_sections
    ):
        _add_title_to_mapping(mapping, title)
    # Supplement with cross_sections not found in prd_content
    if cross_sections:
        existing_nums = {section_number_prefix(t) for t in mapping if t and section_number_prefix(t)}
        for sec in cross_sections:
            sec_num = section_number_prefix(sec)
            if sec_num and sec_num not in existing_nums:
                _add_title_to_mapping(mapping, sec)
    return mapping


def _add_title_to_mapping(mapping: Dict[str, str], title: str) -> None:
    mapping[title] = title
    num = section_number_prefix(title)
    if num:
        mapping[num] = title
    name = re.sub(r"^\d+(?:\.\d+)+\s*", "", title).strip()
    if name:
        mapping[name] = title


def normalize_prd_for_generation(
    prd_content: str,
    *,
    cross_sections: Optional[List[str]] = None,
) -> str:
    """
    Build a generator-friendly core section when PRD lacks ``产品需求详述``.

    Promotes ``### 3.x`` modules to ``## 3.x`` under ``# 产品需求详述``.
    """
    modules = extract_prd_business_modules(
        prd_content, include_sections=cross_sections
    )
    if not modules:
        return prd_content

    parts = ["# 产品需求详述", ""]
    for title, body in modules:
        parts.append(f"## {title}")
        if body:
            parts.append(body)
        parts.append("")
    return "\n".join(parts).strip() + "\n"


def resolve_canonical_module_title(
    feature: str,
    title_map: Dict[str, str],
) -> Optional[str]:
    """Resolve a feature name / fragment heading to PRD module title."""
    feat = (feature or "").strip()
    if not feat:
        return None
    if feat in title_map:
        return title_map[feat]

    canonical = re.sub(r"（\d+/\d+）$", "", feat).strip()
    if canonical in title_map:
        return title_map[canonical]

    num = section_number_prefix(canonical)
    if num and num in title_map:
        return title_map[num]

    name = re.sub(r"^\d+(?:\.\d+)+\s*", "", canonical).strip()
    name = re.sub(r"\s*/\s*业务子节$", "", name).strip()
    if name in title_map:
        return title_map[name]

    # Fuzzy match on module names only — never substring-match bare section numbers
    # (e.g. "3.1" must not match inside "3.11 账号设置").
    for key, val in title_map.items():
        if section_number_prefix(key) == key:
            continue
        if len(key) < 2:
            continue
        if key in canonical or canonical in key:
            if section_number_prefix(val):
                return val
    return None


__all__ = [
    "section_number_prefix",
    "extract_prd_business_modules",
    "extract_prd_module_titles",
    "build_module_title_map",
    "normalize_prd_for_generation",
    "resolve_canonical_module_title",
]

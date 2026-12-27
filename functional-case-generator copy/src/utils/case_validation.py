"""
生成后校验：功能点白名单、能力守卫、按模块裁剪。
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Set, Tuple

from src.utils.requirement_structuring import (
    _case_priority,
    split_case_blocks,
    trim_excess_cases_in_block,
)
from src.utils.case_domain_guard import (
    DomainGuardContext,
    case_violates_module_domain,
    score_case_for_retention,
    should_delete_not_reassign,
)
from src.utils.case_merge import reassign_cases_by_semantic_module
from src.utils.case_scenario_guard import (
    case_scenario_incoherent,
    score_case_scenario_quality,
)
from src.utils.global_module_guard import (
    capability_guard_applies,
    is_global_norm_module,
    recover_global_and_fallback_sections,
    synthesize_module_fallback_cases,
)
from src.utils.prd_testable_items import (
    compute_module_min_total,
    compute_trim_budget_from_items,
    extract_testable_items_from_module,
    items_for_section,
    select_cases_for_item_coverage,
)

_H3_HEADING_RE = re.compile(r"^###\s+(.+)$")
# 兼容 ## 3.1 首页（两级）与 ## 4. 注册流程（一级模块 PRD）
_H2_MODULE_RE = re.compile(r"^##\s+(\d+\.(?:\d+\.)*\s*.+)$")
_MODULE_NUM_RE = re.compile(r"^(\d+(?:\.\d+)*)")
_FEATURE_POINT_RE = re.compile(r"功能点[：:]\s*(.+)", re.MULTILINE)


def extract_prd_h3_whitelist(md_content: str) -> Set[str]:
    """抽取 PRD 业务模块标题（### 3.x / ## 3.1 / ## 4. 一级模块）。"""
    headings: Set[str] = set()
    for raw in (md_content or "").splitlines():
        stripped = raw.strip()
        m = _H3_HEADING_RE.match(stripped)
        if m:
            headings.add(m.group(1).strip())
            continue
        m2 = _H2_MODULE_RE.match(stripped)
        if m2:
            headings.add(m2.group(1).strip())
    return headings


def _module_prefix(title: str) -> Optional[str]:
    m = _MODULE_NUM_RE.match((title or "").strip())
    return m.group(1) if m else None


def _heading_number_prefix(title: str) -> Optional[str]:
    token = (title or "").strip().split(None, 1)[0]
    # 「4.」与「4.1」都视为合法编号前缀
    m = re.match(r"^(\d+(?:\.\d+)*)\.?$", token)
    return m.group(1) if m else None


def feature_point_hits_whitelist(feature_point: str, whitelist: Set[str]) -> bool:
    """功能点是否命中 PRD ### 标题白名单（精确匹配，拒绝 3.1.1 类自创子编号）。"""
    fp = (feature_point or "").strip()
    if not fp:
        return False
    if fp in whitelist:
        return True

    fp_num = _heading_number_prefix(fp)
    fp_title = re.sub(r"^\d+(?:\.\d+)+\s*", "", fp).strip()

    for heading in whitelist:
        if fp == heading:
            return True
        h_num = _heading_number_prefix(heading)
        h_title = re.sub(r"^\d+(?:\.\d+)+\s*", "", heading).strip()

        if fp_num and h_num:
            # Reject invented sub-sections (3.1.1) when whitelist only has module (3.1)
            if fp_num != h_num and fp_num.startswith(h_num + "."):
                continue
            if fp_num == h_num:
                if not fp_title or fp_title == h_title or h_title in fp_title or fp_title in h_title:
                    return True

        if not fp_num and fp_title and (fp_title == h_title or h_title in fp_title):
            return True

    return False


def _extract_feature_point(block: str) -> str:
    m = _FEATURE_POINT_RE.search(block or "")
    return m.group(1).strip() if m else ""


def case_violates_capability_guard(
    block: str,
    module_desc: str,
    guard_terms: List[str],
) -> Optional[str]:
    """
    模块正文未提及的能力词出现在用例中则违规。
    返回违规词，None 表示通过。
    """
    desc = module_desc or ""
    text = block or ""
    for term in guard_terms:
        if not term:
            continue
        if term in text and term not in desc:
            return term
    return None


def _resolve_module_desc(
    section_title: str,
    feature_desc_map: Dict[str, str],
) -> str:
    """根据 ## 节标题匹配 module 正文。"""
    title = (section_title or "").strip()
    if title in feature_desc_map:
        return feature_desc_map[title]
    prefix = _module_prefix(title)
    if prefix:
        for feat, body in feature_desc_map.items():
            if _module_prefix(feat) == prefix:
                return body
    for feat, body in feature_desc_map.items():
        if feat in title or title in feat:
            return body
    return ""


def filter_cases_in_block(
    md_text: str,
    *,
    whitelist: Set[str],
    module_desc: str = "",
    section_title: str = "",
    guard_terms: Optional[List[str]] = None,
    whitelist_enabled: bool = True,
    guard_enabled: bool = True,
    domain_guard_enabled: bool = True,
    scenario_coherence_enabled: bool = True,
    domain_guard_ctx: Optional[DomainGuardContext] = None,
    incoherent_rules: Optional[List[dict]] = None,
) -> Tuple[str, Dict[str, int]]:
    """
    过滤单个模块块内的用例。
    返回 (过滤后文本, 统计)。
    """
    guard_terms = guard_terms or []
    stats = {
        "removed_whitelist": 0,
        "removed_capability": 0,
        "removed_domain": 0,
        "removed_incoherent": 0,
        "fallback_injected": 0,
        "kept": 0,
    }
    prefix, blocks = split_case_blocks(md_text)
    if not blocks:
        sec_prefix = _module_prefix(section_title)
        if section_title and (
            is_global_norm_module(section_title)
            or extract_testable_items_from_module(section_title, module_desc)
        ):
            kept = synthesize_module_fallback_cases(section_title, module_desc)
            stats["fallback_injected"] = len(kept)
            if kept:
                head = prefix.strip() or f"## {section_title}"
                parts = [head] if head else []
                parts.extend(kept)
                return "\n\n".join(p for p in parts if p).strip() + "\n", stats
        return md_text, stats

    kept: List[str] = []
    for block in blocks:
        fp = _extract_feature_point(block)
        if whitelist_enabled and whitelist:
            if not fp or not feature_point_hits_whitelist(fp, whitelist):
                stats["removed_whitelist"] += 1
                continue
        if guard_enabled and capability_guard_applies(section_title, module_desc):
            bad_term = case_violates_capability_guard(block, module_desc, guard_terms)
            if bad_term:
                stats["removed_capability"] += 1
                continue
        if domain_guard_enabled:
            sec = section_title or fp or ""
            bad_domain = case_violates_module_domain(
                block, sec, module_desc, domain_guard_ctx
            )
            if bad_domain:
                if should_delete_not_reassign(block, sec, domain_guard_ctx):
                    stats["removed_domain"] += 1
                    continue
                stats["removed_domain"] += 1
                continue
        if scenario_coherence_enabled:
            sec = section_title or fp or ""
            if case_scenario_incoherent(
                block, sec,
                domain_guard_ctx=domain_guard_ctx,
                incoherent_rules=incoherent_rules,
            ):
                stats["removed_incoherent"] += 1
                continue
        kept.append(block)
        stats["kept"] += 1

    if not kept and section_title and (
        is_global_norm_module(section_title)
        or extract_testable_items_from_module(section_title, module_desc)
    ):
        kept = synthesize_module_fallback_cases(section_title, module_desc)
        stats["fallback_injected"] = len(kept)

    if not kept:
        note = prefix or ""
        if note:
            note += "\n\n⚠️ 本模块用例经校验后无保留项。"
        return note.strip() + "\n" if note else "", stats

    parts = [prefix] if prefix else []
    parts.extend(kept)
    return "\n\n".join(p for p in parts if p).strip() + "\n", stats


def validate_and_filter_merged_cases(
    md_text: str,
    *,
    prd_content: str,
    feature_desc_map: Dict[str, str],
    whitelist_enabled: bool = True,
    guard_enabled: bool = True,
    domain_guard_enabled: bool = True,
    guard_terms: Optional[List[str]] = None,
    global_modules: Optional[List[str]] = None,
    semantic_reassign_enabled: bool = True,
    scenario_coherence_enabled: bool = True,
    domain_guard_ctx: Optional[DomainGuardContext] = None,
    incoherent_rules: Optional[List[dict]] = None,
    checkout_keywords: Optional[List[str]] = None,
    global_prefix_pattern: str = "2.",
) -> Tuple[str, Dict[str, int]]:
    """按 ## 模块节校验并过滤合并后的用例文档。"""
    guard_terms = guard_terms or ["分页", "搜索", "筛选", "排序"]
    whitelist = extract_prd_h3_whitelist(prd_content)
    # 实际参与生成的模块标题必须纳入白名单（短模块 PRD 以 ## N. 为主）
    for name in feature_desc_map or {}:
        n = (name or "").strip()
        if n:
            whitelist.add(n)
    if domain_guard_ctx is None and feature_desc_map:
        from src.utils.config import load_settings

        gen_cfg = load_settings().get("test_case_generation", {})
        min_hits = int(gen_cfg.get("module_domain_guard_min_dominant_hits", 2))
        domain_guard_ctx = DomainGuardContext.from_feature_map(
            feature_desc_map,
            min_dominant_hits=min_hits,
        )
    total_stats = {
        "removed_whitelist": 0,
        "removed_capability": 0,
        "removed_domain": 0,
        "reassigned": 0,
        "removed_incoherent": 0,
        "kept": 0,
        "sections": 0,
        "fallback_injected": 0,
        "recovered_sections": 0,
    }

    if not (md_text or "").strip():
        return md_text, total_stats

    if semantic_reassign_enabled:
        md_text, reassign_stats = reassign_cases_by_semantic_module(
            md_text,
            prd_content,
            global_modules=global_modules,
            checkout_keywords=checkout_keywords,
            global_prefix_pattern=global_prefix_pattern,
        )
        total_stats["reassigned"] = reassign_stats.get("reassigned", 0)
        total_stats["removed_incoherent"] = reassign_stats.get("removed_incoherent", 0)

    lines = md_text.replace("\r\n", "\n").split("\n")
    sections: List[Tuple[str, List[str]]] = []
    current_title = ""
    current_lines: List[str] = []

    def flush() -> None:
        nonlocal current_lines, current_title
        if current_lines or current_title:
            sections.append((current_title, current_lines))
        current_lines = []

    for line in lines:
        if re.match(r"^##\s+", line.strip()) and not line.strip().startswith("###"):
            flush()
            current_title = re.sub(r"^##\s+", "", line.strip())
            current_lines = []
        else:
            current_lines.append(line)
    flush()

    out_parts: List[str] = []
    for title, body_lines in sections:
        body = "\n".join(body_lines).strip()
        if not title:
            if body:
                out_parts.append(body)
            continue

        total_stats["sections"] += 1
        section_md = f"## {title}\n{body}".strip() if body else f"## {title}"
        module_desc = _resolve_module_desc(title, feature_desc_map)
        filtered, stats = filter_cases_in_block(
            section_md,
            whitelist=whitelist,
            module_desc=module_desc,
            section_title=title,
            guard_terms=guard_terms,
            whitelist_enabled=whitelist_enabled,
            guard_enabled=guard_enabled,
            domain_guard_enabled=domain_guard_enabled,
            scenario_coherence_enabled=scenario_coherence_enabled,
            domain_guard_ctx=domain_guard_ctx,
            incoherent_rules=incoherent_rules,
        )
        for k in (
            "removed_whitelist",
            "removed_capability",
            "removed_domain",
            "removed_incoherent",
            "kept",
        ):
            total_stats[k] += stats.get(k, 0)
        out_parts.append(filtered.rstrip())
        total_stats["fallback_injected"] += stats.get("fallback_injected", 0)

    merged = "\n\n".join(p for p in out_parts if p).strip() + "\n"
    merged, recovered = recover_global_and_fallback_sections(
        merged,
        prd_content=prd_content,
        global_modules=global_modules,
        feature_desc_map=feature_desc_map,
    )
    total_stats["recovered_sections"] = recovered
    total_stats["fallback_injected"] += recovered
    return merged, total_stats


def trim_excess_cases_ranked(
    md_text: str,
    max_p0: int = 3,
    max_p1: int = 4,
    max_total: int = 8,
    *,
    section_title: str = "",
    module_desc: str = "",
    min_p0: int = 1,
    min_total: int = 1,
    quality_rank_enabled: bool = True,
    testable_items: Optional[List] = None,
    domain_guard_ctx: Optional[DomainGuardContext] = None,
) -> Tuple[str, int]:
    """
    按 PRD 条目覆盖优先 + 质量评分裁剪；保证每模块至少保留 min_p0/min_total。
    """
    prefix, blocks = split_case_blocks(md_text)
    if not blocks:
        return md_text, 0

    if not quality_rank_enabled:
        return trim_excess_cases_in_block(
            md_text, max_p0=max_p0, max_p1=max_p1, max_total=max_total
        )

    items = testable_items
    if items is None and module_desc:
        items = extract_testable_items_from_module(section_title, module_desc)

    if items:
        kept = select_cases_for_item_coverage(
            blocks,
            items,
            max_total,
            section_title=section_title,
            module_desc=module_desc,
        )
        # Respect P0/P1 caps
        final: List[str] = []
        p0_count = p1_count = 0
        for block in kept:
            prio = _case_priority(block)
            if prio == "P0" and p0_count >= max_p0:
                continue
            if prio == "P1" and p1_count >= max_p1:
                continue
            final.append(block)
            if prio == "P0":
                p0_count += 1
            elif prio == "P1":
                p1_count += 1
        kept = final
        if len(kept) < min_total or p0_count < min_p0:
            kept_ids = {id(b) for b in kept}
            for block in blocks:
                if id(block) in kept_ids:
                    continue
                prio = _case_priority(block)
                if p0_count < min_p0 and prio == "P0":
                    kept.append(block)
                    p0_count += 1
                elif len(kept) < min_total:
                    kept.append(block)
                if len(kept) >= min_total and p0_count >= min_p0:
                    break
            if len(kept) > max_total:
                kept = kept[:max_total]
    else:
        scored: List[Tuple[float, int, str]] = []
        for idx, block in enumerate(blocks):
            score = score_case_for_retention(
                block, section_title, module_desc, domain_guard_ctx
            )
            score += score_case_scenario_quality(
                block, domain_guard_ctx=domain_guard_ctx,
            )
            scored.append((score, idx, block))
        scored.sort(key=lambda x: (-x[0], x[1]))
        kept = []
        p0_count = p1_count = 0
        for _, _, block in scored:
            if len(kept) >= max_total:
                break
            prio = _case_priority(block)
            if prio == "P0" and p0_count >= max_p0:
                continue
            if prio == "P1" and p1_count >= max_p1:
                continue
            kept.append(block)
            if prio == "P0":
                p0_count += 1
            elif prio == "P1":
                p1_count += 1

    removed = len(blocks) - len(kept)
    if removed == 0:
        return md_text, 0
    parts = [prefix] if prefix else []
    parts.extend(kept)
    return "\n\n".join(p for p in parts if p).strip() + "\n", removed


def trim_merged_by_module_budget(
    md_text: str,
    module_budgets: Dict[str, Tuple[int, int, int]],
    default_budget: Tuple[int, int, int] = (3, 4, 8),
    *,
    feature_desc_map: Optional[Dict[str, str]] = None,
    min_p0_per_module: int = 1,
    min_total_per_module: int = 1,
    quality_rank_enabled: bool = True,
    module_floor_overrides: Optional[Dict[str, Dict[str, int]]] = None,
    prd_item_index: Optional[Dict[str, List]] = None,
    item_trim_base: int = 2,
    item_trim_per_item: int = 1,
    max_module_total: int = 25,
) -> Tuple[str, int]:
    """
    合并后按模块预算裁剪（在 postprocess 之后执行）。
    module_budgets: {module_title: (max_p0, max_p1, max_total)}
    返回 (裁剪后文本, 删除条数)。
    """
    feature_desc_map = feature_desc_map or {}
    if not (md_text or "").strip():
        return md_text, 0

    lines = md_text.replace("\r\n", "\n").split("\n")
    sections: List[Tuple[str, List[str]]] = []
    current_title = ""
    current_lines: List[str] = []

    def flush() -> None:
        nonlocal current_lines, current_title
        if current_lines or current_title:
            sections.append((current_title, current_lines))
        current_lines = []

    for line in lines:
        if re.match(r"^##\s+", line.strip()) and not line.strip().startswith("###"):
            flush()
            current_title = re.sub(r"^##\s+", "", line.strip())
            current_lines = []
        else:
            current_lines.append(line)
    flush()

    module_floor_overrides = module_floor_overrides or {}
    removed_total = 0
    out_parts: List[str] = []

    for title, body_lines in sections:
        body = "\n".join(body_lines).strip()
        if not title:
            if body:
                out_parts.append(body)
            continue

        section_md = f"## {title}\n{body}".strip() if body else f"## {title}"
        mod_desc = _resolve_module_desc(title, feature_desc_map)
        items = items_for_section(title, prd_item_index or {})
        if not items and mod_desc:
            items = extract_testable_items_from_module(title, mod_desc)

        if items:
            budget = compute_trim_budget_from_items(
                len(items),
                base=item_trim_base,
                per_item=item_trim_per_item,
                max_module_total=max_module_total,
            )
        else:
            budget = default_budget
        prefix = _module_prefix(title)
        if title in module_budgets:
            budget = module_budgets[title]
        elif prefix:
            for key, b in module_budgets.items():
                if _module_prefix(key) == prefix:
                    budget = b
                    break
        if items:
            budget = (
                budget[0],
                budget[1],
                max(budget[2], compute_trim_budget_from_items(len(items), max_module_total=max_module_total)[2]),
            )

        floor = module_floor_overrides.get(prefix or "", {})
        if not floor and title in module_floor_overrides:
            floor = module_floor_overrides[title]
        mod_min_p0 = floor.get("min_p0", min_p0_per_module)
        mod_min_total = floor.get(
            "min_total",
            compute_module_min_total(len(items), budget[2]) if items else min_total_per_module,
        )

        trimmed, removed = trim_excess_cases_ranked(
            section_md,
            max_p0=budget[0],
            max_p1=budget[1],
            max_total=budget[2],
            section_title=title,
            module_desc=mod_desc,
            min_p0=mod_min_p0,
            min_total=mod_min_total,
            quality_rank_enabled=quality_rank_enabled,
            testable_items=items,
        )
        removed_total += removed
        out_parts.append(trimmed.rstrip())

    result = "\n\n".join(p for p in out_parts if p).strip()
    return (result + "\n") if result else md_text, removed_total


def build_on_demand_reference(
    feature: str,
    desc: str,
    reference_pool: str,
    *,
    glossary: str = "",
    constraints_snippet: str = "",
    max_chars: int = 2500,
) -> str:
    """按功能点关键词从 reference 池按需抽取，避免全量注入。"""
    parts: List[str] = []
    if glossary:
        parts.append(glossary[: min(600, max_chars // 4)])

    if constraints_snippet:
        parts.append(constraints_snippet[: min(800, max_chars // 3)])

    haystack = f"{feature}\n{desc}"
    keywords = set(re.findall(r"[\u4e00-\u9fff]{2,8}", haystack))
    keywords -= {"功能", "用户", "页面", "操作", "场景", "测试", "用例", "模块", "系统"}

    if reference_pool and keywords:
        sections = re.split(r"(?=^###\s+)", reference_pool, flags=re.MULTILINE)
        scored: List[Tuple[int, str]] = []
        for sec in sections:
            sec = sec.strip()
            if not sec:
                continue
            score = sum(1 for k in keywords if k in sec)
            if score > 0:
                scored.append((score, sec))
        scored.sort(key=lambda x: (-x[0], -len(x[1])))
        budget = max_chars - sum(len(p) for p in parts)
        for _, sec in scored[:6]:
            if budget <= 0:
                break
            chunk = sec[: min(len(sec), budget)]
            parts.append(chunk)
            budget -= len(chunk)

    text = "\n\n".join(p for p in parts if p).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n- ...(参考已截断)"
    return text


__all__ = [
    "extract_prd_h3_whitelist",
    "_heading_number_prefix",
    "feature_point_hits_whitelist",
    "case_violates_capability_guard",
    "filter_cases_in_block",
    "validate_and_filter_merged_cases",
    "trim_excess_cases_ranked",
    "trim_merged_by_module_budget",
    "build_on_demand_reference",
]

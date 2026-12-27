"""
Smart merge, content dedup, and structure repair for generated functional cases.
"""

from __future__ import annotations

import hashlib
import re
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple

from src.utils.prd_normalizer import (
    build_module_title_map,
    extract_prd_module_titles,
    resolve_canonical_module_title,
    section_number_prefix,
)
from src.utils.case_domain_guard import (
    DomainGuardContext,
    detect_dominant_domain,
    domain_signal_score,
    detect_exclusive_term_owner,
    has_checkout_flow_signals,
    infer_case_module,
    title_for_module_prefix,
)
from src.utils.case_scenario_guard import (
    case_scenario_incoherent,
    propose_scenario_reassignment,
)
from src.utils.requirement_structuring import split_case_blocks

_CASE_FIELD_HEADING_RE = re.compile(
    r"^#{4,6}\s*(?:用例ID|用例编号|功能点|优先级|用例依赖|前置条件|操作步骤|预期结果)",
    re.IGNORECASE,
)


def _sanitize_case_block(block: str) -> str:
    """Remove spurious document/section headings accidentally embedded in a case block."""
    lines = block.replace("\r\n", "\n").split("\n")
    out: List[str] = []
    for line in lines:
        stripped = line.strip()
        if re.match(r"^#{1,3}\s+", stripped) and not stripped.startswith("####"):
            continue
        if re.match(r"^#{4,6}\s+", stripped) and not _CASE_FIELD_HEADING_RE.match(stripped):
            continue
        out.append(line)
    return "\n".join(out).strip()


_FEATURE_POINT_RE = re.compile(r"功能点[：:]\s*(.+)", re.MULTILINE)
_META_LINE_RE = re.compile(
    r"(修正说明|修正后用例|最终输出|符合所有规则|符合上限要求|修正后用例总数)",
    re.IGNORECASE,
)
_META_HEADING_RE = re.compile(
    r"^#{1,6}\s*(修正后用例清单|最终输出)",
    re.IGNORECASE,
)


def strip_llm_meta_blocks(md_text: str) -> str:
    """Remove LLM self-correction commentary and meta section headings."""
    if not (md_text or "").strip():
        return md_text

    lines = md_text.replace("\r\n", "\n").split("\n")
    out: List[str] = []
    skip_block = False

    for line in lines:
        stripped = line.strip()
        if _META_HEADING_RE.match(stripped):
            skip_block = True
            continue
        if skip_block:
            if re.match(r"^#{1,4}\s+", stripped) and not _META_HEADING_RE.match(stripped):
                skip_block = False
            else:
                continue
        if stripped.startswith(">") and _META_LINE_RE.search(stripped):
            continue
        if _META_LINE_RE.search(stripped) and stripped.startswith(("**", ">", "-")):
            continue
        out.append(line)

    return "\n".join(out).strip() + ("\n" if out else "")


def _case_fingerprint(block: str) -> str:
    """Hash normalized steps + expected result for content-level dedup."""
    steps = re.findall(r"^\d+\.\s+(.+)$", block, re.MULTILINE)
    exp = ""
    if "预期结果" in block:
        exp = block.split("预期结果", 1)[-1]
    norm = "\n".join(s.strip() for s in steps[:8]) + "\n" + exp[:400].strip()
    norm = re.sub(r"\s+", " ", norm).strip().lower()
    return hashlib.md5(norm.encode("utf-8")).hexdigest()


def _extract_feature_point(block: str) -> str:
    m = _FEATURE_POINT_RE.search(block or "")
    return m.group(1).strip() if m else ""


def _rewrite_feature_point(block: str, canonical_title: str) -> str:
    """Ensure ##### 功能点 matches the module the case is placed under."""
    if not canonical_title:
        return block
    if _FEATURE_POINT_RE.search(block):
        return _FEATURE_POINT_RE.sub(f"功能点：{canonical_title}", block, count=1)
    lines = block.split("\n")
    insert_at = 1
    for i, line in enumerate(lines):
        if re.match(r"^#{4,6}\s+(?:用例ID|用例编号)", line.strip(), re.I):
            insert_at = i + 1
            break
    lines.insert(insert_at, f"##### 功能点：{canonical_title}")
    return "\n".join(lines)


def _resolve_block_module(
    block: str,
    title_map: Dict[str, str],
    fallback_module: Optional[str] = None,
    *,
    domain_guard_ctx: Optional["DomainGuardContext"] = None,
    checkout_keywords: Optional[List[str]] = None,
    global_prefix_pattern: str = "2.",
) -> Optional[str]:
    """
    Resolve which PRD module a case belongs to.

    Semantic content wins over mislabeled ##### 功能点; dedicated LLM-task
    fallback wins over adjacent-module mislabels (e.g. 3.4 label in 3.5 task).
    Global modules (2.x) are never overridden by domain signals since they
    naturally reference other business modules.
    """
    fp = _extract_feature_point(block)
    fp_mod = resolve_canonical_module_title(fp, title_map) if fp else None
    fallback_mod = (
        resolve_canonical_module_title(fallback_module, title_map)
        if fallback_module
        else None
    )

    # Global modules (2.x) naturally reference other modules — trust feature point or fallback
    fp_prefix = section_number_prefix(fp_mod or "")
    fb_prefix_check = section_number_prefix(fallback_mod or "")
    if fp_prefix and fp_prefix.startswith(global_prefix_pattern.rstrip(".")):
        return fp_mod
    if not fp_mod and fb_prefix_check and fb_prefix_check.startswith(global_prefix_pattern.rstrip(".")):
        return fallback_mod

    # 1. Exclusive-term owner always wins
    owner = detect_exclusive_term_owner(block, domain_guard_ctx)
    if owner:
        owned = title_for_module_prefix(owner, title_map)
        if owned:
            return owned

    # 2. Strong semantic domain overrides wrong feature-point label
    min_hits = domain_guard_ctx.min_dominant_hits if domain_guard_ctx else 2
    dominant = detect_dominant_domain(block, domain_guard_ctx, min_hits=1)
    if dominant:
        dom_score = domain_signal_score(block, dominant, domain_guard_ctx)
        if dom_score >= min_hits:
            dom_mod = title_for_module_prefix(dominant, title_map)
            if dom_mod:
                if not fp_mod or fp_prefix != dominant:
                    return dom_mod

    # 3. LLM task fallback beats mislabel when fallback module owns exclusive terms
    if fallback_mod and fp_mod:
        fb_prefix = section_number_prefix(fallback_mod)
        fp_prefix = section_number_prefix(fp_mod)
        if fb_prefix and fp_prefix and fb_prefix != fp_prefix:
            fb_terms = (
                (domain_guard_ctx.exclusive_index.get(fb_prefix, []) if domain_guard_ctx else [])
            )
            if fb_terms and any(t in block for t in fb_terms):
                return fallback_mod
            if has_checkout_flow_signals(block, domain_guard_ctx, checkout_keywords=checkout_keywords):
                return fallback_mod

    # 4. Weaker semantic inference
    inferred = infer_case_module(block, title_map, domain_guard_ctx)
    if inferred:
        if not fp_mod or section_number_prefix(fp_mod) != section_number_prefix(inferred):
            return inferred

    if fp_mod:
        return fp_mod
    if fallback_mod:
        return fallback_mod
    if inferred:
        return inferred

    for token in re.findall(r"[\u4e00-\u9fff]{2,10}", block[:500]):
        if token in title_map:
            val = title_map[token]
            if section_number_prefix(val):
                return val
    return None


def _build_document_from_module_blocks(
    module_blocks: Dict[str, List[str]],
    module_order: List[str],
    *,
    document_title: str = "功能测试用例",
    unassigned: Optional[List[str]] = None,
) -> str:
    parts = [f"# {document_title}", ""]
    for mod in module_order:
        blocks = module_blocks.get(mod) or []
        if not blocks:
            continue
        parts.append(f"## {mod}")
        parts.append("")
        parts.extend(blocks)
        parts.append("")

    extra = unassigned or []
    if extra:
        parts.append("## 未归类用例")
        parts.append("")
        parts.extend(extra)
        parts.append("")

    body = "\n".join(parts).strip()
    return (body + "\n") if body else ""


def reassign_cases_by_semantic_module(
    md_text: str,
    prd_content: str,
    *,
    document_title: str = "功能测试用例",
    global_modules: Optional[List[str]] = None,
    drop_incoherent: bool = True,
    feature_desc_map: Optional[Dict[str, str]] = None,
    checkout_keywords: Optional[List[str]] = None,
    global_prefix_pattern: str = "2.",
) -> Tuple[str, Dict[str, int]]:
    """
    Rebuild document assigning each case to its semantic module.

    Fixes the root cause where wrong ##### 功能点 leaves checkout cases under 3.4.
    """
    md_text = strip_llm_meta_blocks(md_text)
    _, blocks = split_case_blocks(md_text)
    if not blocks:
        return md_text, {"reassigned": 0, "blocks": 0, "removed_incoherent": 0}

    title_map = build_module_title_map(prd_content, cross_sections=global_modules)
    module_order = extract_prd_module_titles(prd_content, cross_sections=global_modules)
    if global_modules:
        for mod in global_modules:
            if mod not in module_order:
                module_order.insert(0, mod)

    desc_map = feature_desc_map
    if desc_map is None:
        from src.utils.prd_normalizer import extract_prd_business_modules

        desc_map = {
            title: body
            for title, body in extract_prd_business_modules(
                prd_content, include_sections=list(global_modules) if global_modules else None
            )
        }
    domain_guard_ctx = DomainGuardContext.from_feature_map(desc_map or {})

    module_blocks: Dict[str, List[str]] = OrderedDict((m, []) for m in module_order)
    unassigned: List[str] = []
    reassigned = 0
    removed_incoherent = 0

    for block in blocks:
        block = _sanitize_case_block(block)
        fp = _extract_feature_point(block)
        fp_mod = resolve_canonical_module_title(fp, title_map) if fp else None
        current_title = fp_mod or ""

        scenario_target = propose_scenario_reassignment(
            current_title, block,
            domain_guard_ctx=domain_guard_ctx,
            prd_content=prd_content,
        )
        target = scenario_target or _resolve_block_module(
            block, title_map, domain_guard_ctx=domain_guard_ctx,
            checkout_keywords=checkout_keywords, global_prefix_pattern=global_prefix_pattern
        )

        if drop_incoherent and target and case_scenario_incoherent(
            target, block,
            domain_guard_ctx=domain_guard_ctx,
        ):
            removed_incoherent += 1
            continue

        if not target:
            unassigned.append(block)
            continue

        if scenario_target or not fp_mod or fp_mod != target:
            block = _rewrite_feature_point(block, target)
            reassigned += 1

        module_blocks.setdefault(target, []).append(block)

    for mod, blks in list(module_blocks.items()):
        deduped, _ = dedupe_case_blocks(blks)
        module_blocks[mod] = deduped

    if unassigned:
        deduped, _ = dedupe_case_blocks(unassigned)
        unassigned = deduped

    text = _build_document_from_module_blocks(
        module_blocks,
        module_order,
        document_title=document_title,
        unassigned=unassigned,
    )
    return text, {
        "reassigned": reassigned,
        "blocks": len(blocks),
        "removed_incoherent": removed_incoherent,
    }


def dedupe_case_blocks(blocks: List[str]) -> Tuple[List[str], int]:
    """Remove blocks with identical content fingerprint; keep first occurrence."""
    seen: set[str] = set()
    kept: List[str] = []
    removed = 0
    for block in blocks:
        fp = _case_fingerprint(block)
        if fp in seen:
            removed += 1
            continue
        seen.add(fp)
        kept.append(block)
    return kept, removed


def dedupe_markdown_cases(md_text: str) -> Tuple[str, int]:
    """Remove duplicate case blocks while preserving ``#`` / ``##`` document structure."""
    if not (md_text or "").strip():
        return md_text, 0

    lines = md_text.replace("\r\n", "\n").split("\n")
    has_h2_sections = any(
        line.startswith("## ") and not line.startswith("### ") for line in lines
    )
    if not has_h2_sections:
        prefix, blocks = split_case_blocks(md_text)
        kept, removed = dedupe_case_blocks(blocks)
        if removed == 0:
            return md_text, 0
        parts = [prefix] if prefix else []
        parts.extend(kept)
        result = "\n\n".join(p for p in parts if p).strip()
        return (result + "\n") if result else md_text, removed

    removed_total = 0
    doc_prefix: List[str] = []
    out_parts: List[str] = []
    section_title: Optional[str] = None
    section_body_lines: List[str] = []

    def flush_section() -> None:
        nonlocal removed_total, section_title, section_body_lines
        if section_title is None:
            return
        body = "\n".join(section_body_lines).strip()
        _, blocks = split_case_blocks(body)
        if blocks:
            kept, removed = dedupe_case_blocks(blocks)
            removed_total += removed
            out_parts.append(f"## {section_title}")
            out_parts.append("")
            if kept:
                out_parts.extend(kept)
                out_parts.append("")
        elif body:
            out_parts.append(f"## {section_title}")
            out_parts.append("")
            out_parts.append(body)
            out_parts.append("")
        section_title = None
        section_body_lines = []

    for line in lines:
        if line.startswith("## ") and not line.startswith("### "):
            flush_section()
            section_title = line[3:].strip()
            continue
        if section_title is None:
            doc_prefix.append(line)
        else:
            section_body_lines.append(line)

    flush_section()

    if removed_total == 0:
        return md_text, 0

    prefix_text = "\n".join(doc_prefix).strip()
    body = "\n".join(out_parts).strip()
    result = "\n\n".join(p for p in [prefix_text, body] if p).strip()
    return (result + "\n") if result else md_text, removed_total


def normalize_feature_points_in_document(
    md_text: str,
    title_map: Dict[str, str],
) -> Tuple[str, int]:
    """Rewrite ##### 功能点 to canonical PRD module title."""
    if not (md_text or "").strip():
        return md_text, 0

    fixed = 0
    lines = md_text.replace("\r\n", "\n").split("\n")
    out: List[str] = []
    current_block: List[str] = []
    in_case = False

    def flush_block() -> None:
        nonlocal fixed, in_case, current_block
        if not current_block:
            return
        block = "\n".join(current_block)
        fp = _extract_feature_point(block)
        if fp:
            canonical = resolve_canonical_module_title(fp, title_map)
            if canonical and canonical != fp:
                block = _FEATURE_POINT_RE.sub(
                    f"功能点：{canonical}",
                    block,
                    count=1,
                )
                fixed += 1
        out.extend(block.split("\n"))
        current_block = []
        in_case = False

    for line in lines:
        if re.match(r"^#{4,6}\s+(?:用例ID|用例编号)", line.strip(), re.I):
            flush_block()
            in_case = True
            current_block = [line]
        elif in_case:
            if re.match(r"^#{1,3}\s+", line.strip()) and "用例" not in line:
                flush_block()
                out.append(line)
            else:
                current_block.append(line)
        else:
            out.append(line)

    flush_block()
    return "\n".join(out).strip() + "\n", fixed


def extract_case_blocks_from_fragment(fragment: str) -> List[str]:
    """Extract case blocks from a single feature LLM output; ignore outer headings."""
    if not (fragment or "").strip():
        return []
    if "❌" in fragment or "⚠️ 该模块" in fragment:
        return []
    _, blocks = split_case_blocks(fragment)
    cleaned = [_sanitize_case_block(b) for b in blocks]
    return [b for b in cleaned if "用例ID" in b or "优先级" in b]


def merge_feature_results_by_module(
    feature_results: Dict[str, str],
    feature_order: List[str],
    prd_content: str,
    *,
    document_title: str = "功能测试用例",
    global_modules: Optional[List[str]] = None,
    checkout_keywords: Optional[List[str]] = None,
    global_prefix_pattern: str = "2.",
) -> Tuple[str, Dict[str, int]]:
    """
    Merge per-feature LLM fragments into one PRD-aligned document.

    Returns (markdown, stats).
    """
    title_map = build_module_title_map(prd_content, cross_sections=global_modules)
    module_order = extract_prd_module_titles(prd_content, cross_sections=global_modules)
    if global_modules:
        for mod in global_modules:
            if mod not in module_order:
                module_order.insert(0, mod)

    from src.utils.prd_normalizer import extract_prd_business_modules

    desc_map = {
        title: body
        for title, body in extract_prd_business_modules(
            prd_content, include_sections=list(global_modules) if global_modules else None
        )
    }
    domain_guard_ctx = DomainGuardContext.from_feature_map(desc_map)

    module_blocks: Dict[str, List[str]] = OrderedDict(
        (m, []) for m in module_order
    )
    unassigned: List[str] = []
    stats = {
        "fragments": 0,
        "blocks_in": 0,
        "blocks_out": 0,
        "deduped": 0,
        "unassigned": 0,
    }

    for feature in feature_order:
        fragment = feature_results.get(feature) or ""
        if not fragment.strip():
            continue
        stats["fragments"] += 1
        fragment = strip_llm_meta_blocks(fragment)
        blocks = extract_case_blocks_from_fragment(fragment)
        stats["blocks_in"] += len(blocks)
        fallback = resolve_canonical_module_title(feature, title_map)

        for block in blocks:
            block = _sanitize_case_block(block)
            mod = _resolve_block_module(
                block, title_map, fallback, domain_guard_ctx=domain_guard_ctx,
                checkout_keywords=checkout_keywords, global_prefix_pattern=global_prefix_pattern
            )
            # 生成任务所属模块作为兜底，避免大量落入「未归类」
            if not mod and fallback:
                mod = resolve_canonical_module_title(fallback, title_map) or fallback
            if mod and fallback:
                # 统一功能点到模块标题，便于后续测点层级重建
                canonical_fp = (
                    resolve_canonical_module_title(mod, title_map) or mod
                )
                block = _rewrite_feature_point(block, canonical_fp)
            if mod and mod in module_blocks:
                module_blocks[mod].append(block)
            elif mod:
                # mod 不在 module_blocks 中，可能是功能点不带编号（如"异常处理"），
                # 而 module_blocks 的 key 带编号（如"2.3 异常处理"）。
                # 通过 title_map 反查带编号的完整标题
                canonical = resolve_canonical_module_title(mod, title_map)
                if canonical and canonical in module_blocks:
                    module_blocks[canonical].append(block)
                else:
                    module_blocks.setdefault(mod, []).append(block)
            else:
                unassigned.append(block)
                stats["unassigned"] += 1

    parts = [f"# {document_title}", ""]
    total_out = 0
    for mod, blocks in module_blocks.items():
        if not blocks:
            continue
        deduped, removed = dedupe_case_blocks(blocks)
        stats["deduped"] += removed
        if not deduped:
            continue
        parts.append(f"## {mod}")
        parts.append("")
        parts.extend(deduped)
        parts.append("")
        total_out += len(deduped)

    if unassigned:
        deduped, removed = dedupe_case_blocks(unassigned)
        stats["deduped"] += removed
        if deduped:
            parts.append("## 未归类用例")
            parts.append("")
            parts.extend(deduped)
            parts.append("")
            total_out += len(deduped)

    stats["blocks_out"] = total_out
    body = "\n".join(parts).strip()
    merged = (body + "\n") if body else ""
    # 语义归位统一在 validate_and_filter_merged_cases 中执行，此处不再重复
    return merged, stats


def reorganize_merged_markdown(
    md_text: str,
    prd_content: str,
    *,
    document_title: str = "功能测试用例",
    global_modules: Optional[List[str]] = None,
    checkout_keywords: Optional[List[str]] = None,
    global_prefix_pattern: str = "2.",
) -> Tuple[str, Dict[str, int]]:
    """Rebuild an already-merged messy document into PRD module order."""
    md_text = strip_llm_meta_blocks(md_text)
    _, blocks = split_case_blocks(md_text)
    if not blocks:
        return md_text, {"reorganized": 0, "deduped": 0, "feature_points_fixed": 0}

    title_map = build_module_title_map(prd_content, cross_sections=global_modules)
    module_order = extract_prd_module_titles(prd_content, cross_sections=global_modules)
    module_blocks: Dict[str, List[str]] = OrderedDict((m, []) for m in module_order)
    unassigned: List[str] = []

    for block in blocks:
        block = _sanitize_case_block(block)
        mod = _resolve_block_module(block, title_map, checkout_keywords=checkout_keywords, global_prefix_pattern=global_prefix_pattern)
        if mod and mod in module_blocks:
            module_blocks[mod].append(block)
        elif mod:
            module_blocks.setdefault(mod, []).append(block)
        else:
            unassigned.append(block)

    parts = [f"# {document_title}", ""]
    total = 0
    deduped_total = 0
    for mod, blks in module_blocks.items():
        if not blks:
            continue
        deduped, removed = dedupe_case_blocks(blks)
        deduped_total += removed
        if not deduped:
            continue
        parts.append(f"## {mod}")
        parts.append("")
        parts.extend(deduped)
        parts.append("")
        total += len(deduped)

    if unassigned:
        deduped, removed = dedupe_case_blocks(unassigned)
        deduped_total += removed
        if deduped:
            parts.append("## 未归类用例")
            parts.append("")
            parts.extend(deduped)
            parts.append("")
            total += len(deduped)

    body = "\n".join(parts).strip()
    text, fp_fixed = normalize_feature_points_in_document(
        (body + "\n") if body else md_text,
        title_map,
    )
    # 语义归位统一在 validate_and_filter_merged_cases 中执行，
    # 此处不再重复调用 reassign_cases_by_semantic_module
    return text, {
        "reorganized": total,
        "deduped": deduped_total,
        "feature_points_fixed": fp_fixed,
        "reassigned": 0,
    }


def collapse_duplicate_module_sections(md_text: str) -> Tuple[str, int]:
    """Merge ``##`` sections that share the same module number prefix (e.g. duplicate 3.2)."""
    if not (md_text or "").strip():
        return md_text, 0

    lines = md_text.replace("\r\n", "\n").split("\n")
    h1_lines: List[str] = []
    sections: List[Tuple[str, List[str]]] = []
    current_title = ""
    current_lines: List[str] = []

    def flush() -> None:
        nonlocal current_lines, current_title
        if current_title or current_lines:
            sections.append((current_title, current_lines))
        current_lines = []

    for line in lines:
        if line.startswith("# ") and not line.startswith("##"):
            h1_lines.append(line)
            continue
        if re.match(r"^##\s+", line.strip()) and not line.strip().startswith("###"):
            flush()
            current_title = re.sub(r"^##\s+", "", line.strip())
            current_lines = []
        else:
            current_lines.append(line)
    flush()

    merged: Dict[str, Dict[str, object]] = OrderedDict()
    order: List[str] = []
    collapsed = 0
    for title, body_lines in sections:
        if not title:
            continue
        num = section_number_prefix(title)
        key = num if num else title
        if key not in merged:
            merged[key] = {"title": title, "lines": []}
            order.append(key)
        else:
            collapsed += 1
            existing = merged[key]["title"]
            if section_number_prefix(title) and (
                not section_number_prefix(existing)
                or len(title) < len(existing)
            ):
                merged[key]["title"] = title
        merged[key]["lines"].extend(body_lines)

    parts = h1_lines + ([""] if h1_lines else [])
    if not parts and sections:
        parts = ["# 功能测试用例", ""]
    for key in order:
        entry = merged[key]
        parts.append(f"## {entry['title']}")
        parts.append("")
        parts.extend(entry["lines"])
        parts.append("")

    body = "\n".join(parts).strip()
    return (body + "\n") if body else md_text, collapsed


def repair_generated_cases(
    md_text: str,
    prd_content: str,
    *,
    document_title: str = "功能测试用例",
    default_budget: Tuple[int, int, int] = (3, 4, 8),
    module_budgets: Optional[Dict[str, Tuple[int, int, int]]] = None,
    global_modules: Optional[List[str]] = None,
    global_prefix_pattern: str = "2.",
) -> Tuple[str, Dict[str, int]]:
    """End-to-end repair for an existing generated case file."""
    from src.utils.case_validation import (
        trim_merged_by_module_budget,
        validate_and_filter_merged_cases,
    )
    from src.utils.functional_case_markdown import postprocess_merged_functional_case_body

    from src.utils.prd_normalizer import extract_prd_business_modules

    stats: Dict[str, int] = {}
    text = strip_llm_meta_blocks(md_text)
    text, org_stats = reorganize_merged_markdown(
        text, prd_content, document_title=document_title, global_modules=global_modules,
        global_prefix_pattern=global_prefix_pattern,
    )
    stats.update(org_stats)
    text = postprocess_merged_functional_case_body(text, content_dedup_enabled=True)

    title_map = build_module_title_map(prd_content, cross_sections=global_modules)
    feature_desc_map = {
        re.sub(r"^\d+(?:\.\d+)+\s*", "", title).strip() or title: body
        for title, body in extract_prd_business_modules(
            prd_content, include_sections=global_modules
        )
    }
    for title, body in extract_prd_business_modules(
        prd_content, include_sections=global_modules
    ):
        feature_desc_map[title] = body

    text, fp_fixed = normalize_feature_points_in_document(text, title_map)
    stats["feature_points_fixed"] = stats.get("feature_points_fixed", 0) + fp_fixed

    text, reassign_stats = reassign_cases_by_semantic_module(
        text,
        prd_content,
        document_title=document_title,
        global_modules=global_modules,
        global_prefix_pattern=global_prefix_pattern,
    )
    stats["reassigned"] = reassign_stats.get("reassigned", 0)
    stats["removed_incoherent"] = reassign_stats.get("removed_incoherent", 0)

    from src.utils.config import load_settings
    from src.utils.prd_testable_items import build_prd_item_index

    gen = load_settings().get("test_case_generation", {}) or {}
    prd_item_index = build_prd_item_index(prd_content, title_bodies=feature_desc_map)
    text, vstats = validate_and_filter_merged_cases(
        text,
        prd_content=prd_content,
        feature_desc_map=feature_desc_map,
        whitelist_enabled=True,
        guard_enabled=False,
        domain_guard_enabled=True,
        global_modules=global_modules,
        semantic_reassign_enabled=False,
        scenario_coherence_enabled=bool(
            gen.get("scenario_coherence_guard_enabled", True)
        ),
        checkout_keywords=list(gen.get("checkout_keywords", []) or []),
    )
    stats["removed_whitelist"] = vstats.get("removed_whitelist", 0)
    stats["removed_domain"] = vstats.get("removed_domain", 0)
    stats["removed_incoherent"] = stats.get("removed_incoherent", 0) + vstats.get(
        "removed_incoherent", 0
    )

    text, trimmed = trim_merged_by_module_budget(
        text,
        module_budgets or {},
        default_budget=default_budget,
        feature_desc_map=feature_desc_map,
        min_p0_per_module=1,
        min_total_per_module=1,
        quality_rank_enabled=True,
        prd_item_index=prd_item_index,
        item_trim_base=int(gen.get("item_trim_base", 2)),
        item_trim_per_item=int(gen.get("item_trim_per_item", 1)),
        max_module_total=int(gen.get("max_cases_per_module_total", 25)),
        module_floor_overrides=dict(gen.get("module_floor_overrides", {}) or {}),
    )
    stats["trimmed"] = trimmed

    text, deduped = dedupe_markdown_cases(text)
    stats["content_deduped"] = deduped

    text, collapsed = collapse_duplicate_module_sections(text)
    stats["sections_collapsed"] = collapsed

    return text, stats


__all__ = [
    "strip_llm_meta_blocks",
    "dedupe_case_blocks",
    "dedupe_markdown_cases",
    "normalize_feature_points_in_document",
    "extract_case_blocks_from_fragment",
    "merge_feature_results_by_module",
    "reorganize_merged_markdown",
    "reassign_cases_by_semantic_module",
    "collapse_duplicate_module_sections",
    "repair_generated_cases",
]

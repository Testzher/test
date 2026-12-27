"""
功能点颗粒度：按业务模块生成，避免按 PRD 模板子标题（用户故事/页面布局）机械拆分。
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple

# 仅作 reference 注入，不单独调 LLM 的功能点（全局规范 / 术语 / 角色等）
# 通用排除项（非功能性章节），2.x 全局模块由 global_cross_section_prefix 自动识别
DEFAULT_GENERATION_EXCLUDE: List[str] = [
    "文档引言",
    "项目背景",
    "项目背景与目标",
    "用户角色画像",
    "名词解释",
    "全局交互规范",
]

# 禁止作为「切段边界」的 PRD 模板子标题（#### 级）
DEFAULT_TEMPLATE_SUBHEADINGS: List[str] = [
    "用户故事",
    "进入方式",
    "触发入口",
    "页面布局与元素",
    "页面结构",
    "业务流程",
    "业务流程与交互逻辑",
    "异常场景处理",
    "数据埋点",
    "子节",
    "调整后用例清单",
]

_MODULE_NUMBER_RE = re.compile(r"^(\d+)\.(\d+)(?:\.\d+)?\s*")
_MODULE_NUM_RE = re.compile(r"^(\d+\.\d+)")
_SPLIT_BOUNDARY_RE = re.compile(
    r"^(?:#{1,3}\s+)?(\d+\.\d+(?:\.\d+)?)\s+.+$",
)


def _module_id_from_title(title: str) -> Optional[str]:
    m = _MODULE_NUM_RE.match(_normalize_title(title))
    return m.group(1) if m else None


def _split_by_char_budget(desc: str, max_chars: int) -> List[str]:
    """按字符预算切分超长模块，保持同一 PRD 标题。"""
    if len(desc) <= max_chars:
        return [desc]
    chunks: List[str] = []
    lines = desc.split("\n")
    current: List[str] = []
    current_len = 0
    for line in lines:
        line_len = len(line) + 1
        if current and current_len + line_len > max_chars:
            chunks.append("\n".join(current).strip())
            current = [line]
            current_len = line_len
        else:
            current.append(line)
            current_len += line_len
    if current:
        chunks.append("\n".join(current).strip())
    return [c for c in chunks if c]


def _normalize_title(title: str) -> str:
    return re.sub(r"^#+\s*", "", (title or "").strip())


def _bare_title(title: str) -> str:
    return re.sub(r"^\d+(?:\.\d+)+\s*", "", _normalize_title(title)).strip()


def _title_matches_any(title: str, keywords: Sequence[str]) -> bool:
    t = _normalize_title(title)
    if not t:
        return False
    t_bare = _bare_title(t)
    for kw in keywords:
        if not kw:
            continue
        kw_norm = _normalize_title(kw)
        kw_bare = _bare_title(kw_norm)
        if t == kw_norm or t.startswith(f"{kw_norm} ") or t.startswith(f"{kw_norm}：") or t.startswith(f"{kw_norm}:"):
            return True
        if t_bare and kw_bare and t_bare == kw_bare:
            return True
        if kw_norm in t and len(t) <= len(kw_norm) + 20:
            return True
        if kw_bare and kw_bare in t_bare and len(t_bare) <= len(kw_bare) + 20:
            return True
    return False


def is_forced_generation_feature(
    feature: str,
    forced_generation_modules: Sequence[str],
) -> bool:
    """Modules that must receive a dedicated LLM task even if marked reference/exclude."""
    return _title_matches_any(feature, forced_generation_modules)


def is_generation_excluded_feature(
    feature: str,
    generation_exclude: Sequence[str],
    reference_section_indicators: Sequence[str],
    forced_generation_modules: Optional[Sequence[str]] = None,
) -> bool:
    """是否应移出并发任务，仅并入 reference。"""
    if is_forced_generation_feature(feature, forced_generation_modules or ()):
        return False
    if _title_matches_any(feature, generation_exclude):
        return True
    if _title_matches_any(feature, reference_section_indicators):
        return True
    # 纯三级编号小节（3.1.1）且名称像模板子节 → 不单独生成
    m = _MODULE_NUM_RE.match(_normalize_title(feature))
    if m and m.group(0).count(".") >= 2:
        bare = re.sub(r"^\d+(?:\.\d+)+\s*", "", _normalize_title(feature))
        if _title_matches_any(bare, DEFAULT_TEMPLATE_SUBHEADINGS):
            return True
    return False


def partition_features_for_generation(
    feature_titles: List[str],
    feature_desc_map: Dict[str, str],
    generation_exclude: Sequence[str],
    reference_section_indicators: Sequence[str],
    forced_generation_modules: Optional[Sequence[str]] = None,
) -> Tuple[List[str], List[str], str]:
    """
    将功能点分为：参与 LLM 并发的模块列表、仅 reference 的列表，并拼接 reference 附录文本。
    """
    gen: List[str] = []
    ref_only: List[str] = []
    ref_parts: List[str] = []

    forced_generation_modules = forced_generation_modules or ()
    for feat in feature_titles:
        if is_generation_excluded_feature(
            feat,
            generation_exclude,
            reference_section_indicators,
            forced_generation_modules=forced_generation_modules,
        ):
            ref_only.append(feat)
            body = (feature_desc_map.get(feat) or "").strip()
            if body:
                ref_parts.append(f"### {feat}\n{body}")
        else:
            gen.append(feat)

    appendix = ""
    if ref_parts:
        appendix = (
            "## 全局与术语参考（不单独生成用例，仅供模块用例引用）\n"
            + "\n\n".join(ref_parts)
        )
    return gen, ref_only, appendix


def _is_template_subheading(title: str, template_subheadings: Sequence[str]) -> bool:
    bare = _normalize_title(title)
    bare = re.sub(r"^\d+(?:\.\d+)+\s*", "", bare)
    for t in template_subheadings:
        if bare == t or bare.startswith(t):
            return True
    return False


def _split_by_numbered_subsections(
    desc: str,
    max_splits: int,
    template_subheadings: Sequence[str],
    parent_module_id: Optional[str] = None,
) -> List[Tuple[str, str]]:
    """
    仅按同一 3.x 模块内的带编号子节（如 3.4.1）拆分；禁止跨 3.x 边界。
    """
    if not desc:
        return []

    parent = parent_module_id or ""
    lines = desc.split("\n")
    chunks: List[Tuple[str, str]] = []
    cur_title = ""
    cur_lines: List[str] = []

    def flush() -> None:
        nonlocal cur_lines, cur_title
        if not cur_lines:
            return
        text = "\n".join(cur_lines).strip()
        if text:
            chunks.append((cur_title or "", text))
        cur_lines = []

    for raw in lines:
        line = raw.strip()
        m = _SPLIT_BOUNDARY_RE.match(line)
        if m:
            num = m.group(1)
            title_text = re.sub(r"^#+\s*", "", line)
            title_text = re.sub(r"^\d+(?:\.\d+)+\s*", "", title_text).strip()
            if _is_template_subheading(title_text, template_subheadings):
                cur_lines.append(raw)
                continue
            # 仅允许同一 3.x 模块内的子编号（3.4.1），拒绝 3.5 等跨模块编号
            if parent:
                if not num.startswith(f"{parent}."):
                    cur_lines.append(raw)
                    continue
            elif num.count(".") < 2:
                cur_lines.append(raw)
                continue
            flush()
            cur_title = _normalize_title(line)
            cur_lines = [raw]
            continue
        cur_lines.append(raw)

    flush()

    if len(chunks) < 2:
        return []
    return chunks[:max_splits]


def balance_processing_units(
    feature_titles: List[str],
    feature_desc_map: Dict[str, str],
    *,
    min_feature_chars: int = 800,
    max_feature_chars: int = 8000,
    max_feature_splits: int = 2,
    generation_exclude: Optional[Sequence[str]] = None,
    reference_section_indicators: Optional[Sequence[str]] = None,
    template_subheadings: Optional[Sequence[str]] = None,
    merge_short_features: bool = False,
    forced_generation_modules: Optional[Sequence[str]] = None,
) -> Tuple[List[Tuple[str, str]], List[str], List[str], str]:
    """
    返回 (processing_units, generation_features, reference_features, reference_appendix)。
    processing_units: [(unit_name, desc_text), ...]
    """
    generation_exclude = list(generation_exclude or DEFAULT_GENERATION_EXCLUDE)
    reference_section_indicators = list(reference_section_indicators or [])
    template_subheadings = list(template_subheadings or DEFAULT_TEMPLATE_SUBHEADINGS)

    gen_features, ref_features, ref_appendix = partition_features_for_generation(
        feature_titles,
        feature_desc_map,
        generation_exclude,
        reference_section_indicators,
        forced_generation_modules=forced_generation_modules,
    )

    units: List[Tuple[str, str]] = []
    pending_short: List[Tuple[str, str]] = []
    pending_len = 0

    def flush_pending() -> None:
        nonlocal pending_short, pending_len
        if not pending_short:
            return
        if len(pending_short) == 1:
            name, text = pending_short[0]
            units.append((name, text))
        elif merge_short_features:
            merged_name = " + ".join(n for n, _ in pending_short)
            merged_text = "\n\n".join(t for _, t in pending_short).strip()
            units.append((merged_name, merged_text))
        else:
            for name, text in pending_short:
                units.append((name, text))
        pending_short = []
        pending_len = 0

    for feat in gen_features:
        desc = feature_desc_map.get(feat, "") or ""
        module_id = _module_id_from_title(feat)

        if len(desc) > max_feature_chars:
            flush_pending()
            split_chunks = _split_by_numbered_subsections(
                desc,
                max_feature_splits,
                template_subheadings,
                parent_module_id=module_id,
            )
            if split_chunks:
                for _sub_title, sub_text in split_chunks:
                    units.append((feat, sub_text))
            else:
                char_chunks = _split_by_char_budget(desc, max_feature_chars)
                if len(char_chunks) > 1:
                    for i, chunk in enumerate(char_chunks, 1):
                        units.append((f"{feat}（{i}/{len(char_chunks)}）", chunk))
                else:
                    units.append((feat, desc))
            continue

        if merge_short_features and 0 < len(desc) < min_feature_chars:
            pending_short.append((feat, desc))
            pending_len += len(desc)
            if pending_len >= min_feature_chars:
                flush_pending()
            continue

        flush_pending()
        units.append((feat, desc))

    flush_pending()

    return units, gen_features, ref_features, ref_appendix


def load_granularity_settings() -> Dict[str, object]:
    from src.utils.config import load_settings

    gen = load_settings().get("test_case_generation", {}) or {}
    filt = load_settings().get("requirement_filtering", {}) or {}
    return {
        "min_feature_chars": int(gen.get("feature_balance_min_chars", 800)),
        "max_feature_chars": int(gen.get("feature_balance_max_chars", 8000)),
        "max_feature_splits": int(gen.get("feature_balance_max_splits", 2)),
        "merge_short_features": bool(gen.get("feature_balance_merge_short", False)),
        "generation_exclude": gen.get("feature_generation_exclude") or DEFAULT_GENERATION_EXCLUDE,
        "template_subheadings": gen.get("feature_template_subheadings") or DEFAULT_TEMPLATE_SUBHEADINGS,
        "reference_section_indicators": filt.get("reference_section_indicators") or [],
        "forced_generation_modules": gen.get("forced_generation_modules") or [],
        "global_prefix_pattern": str(gen.get("global_cross_section_prefix", "2.")),
    }


__all__ = [
    "balance_processing_units",
    "partition_features_for_generation",
    "is_generation_excluded_feature",
    "is_forced_generation_feature",
    "load_granularity_settings",
    "DEFAULT_GENERATION_EXCLUDE",
    "DEFAULT_TEMPLATE_SUBHEADINGS",
]

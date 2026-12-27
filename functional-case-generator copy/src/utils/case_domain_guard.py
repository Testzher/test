"""
Module-domain guard: reject cases whose steps belong to a different PRD module.

Signals and exclusive terms are derived from PRD module bodies at runtime,
not from product-specific hardcoded dictionaries.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from src.utils.requirement_structuring import _case_priority

_MODULE_PREFIX_RE = re.compile(r"^(\d+\.\d+)")
_AUTH_FORM_HINTS = re.compile(
    r"登录|注册|验证码|密码|账号或密码|手机号已注册|邮箱已注册|账号已存在",
    re.I,
)


@dataclass
class DomainGuardContext:
    """PRD-derived domain guard state (built once per generation run)."""

    signal_index: Dict[str, List[str]] = field(default_factory=dict)
    exclusive_index: Dict[str, List[str]] = field(default_factory=dict)
    min_dominant_hits: int = 2
    auth_module_prefixes: Set[str] = field(default_factory=set)

    @classmethod
    def from_feature_map(
        cls,
        feature_desc_map: Dict[str, str],
        *,
        min_dominant_hits: int = 2,
    ) -> "DomainGuardContext":
        from src.utils.prd_testable_items import (
            build_prd_domain_signal_index,
            build_prd_exclusive_terms_index,
            detect_auth_module_prefixes,
        )

        exclusive = build_prd_exclusive_terms_index(feature_desc_map)
        return cls(
            signal_index=build_prd_domain_signal_index(feature_desc_map),
            exclusive_index=exclusive,
            min_dominant_hits=min_dominant_hits,
            auth_module_prefixes=detect_auth_module_prefixes(exclusive),
        )


def _module_prefix(title: str) -> Optional[str]:
    m = _MODULE_PREFIX_RE.match((title or "").strip())
    return m.group(1) if m else None


def _case_text(block: str) -> str:
    return (block or "").replace("\r\n", "\n")


def _signals_for_prefix(
    prefix: str,
    module_desc: str,
    ctx: Optional[DomainGuardContext],
) -> List[str]:
    if ctx and ctx.signal_index.get(prefix):
        return ctx.signal_index[prefix]
    if ctx and module_desc:
        from src.utils.prd_testable_items import _signals_from_module_body

        return _signals_from_module_body(module_desc)
    if module_desc:
        from src.utils.prd_testable_items import _signals_from_module_body

        return _signals_from_module_body(module_desc)
    return []


def _exclusive_map(ctx: Optional[DomainGuardContext]) -> Dict[str, List[str]]:
    if ctx and ctx.exclusive_index:
        return ctx.exclusive_index
    return {}


def domain_signal_score(
    block: str,
    prefix: str,
    ctx: Optional[DomainGuardContext] = None,
    *,
    module_desc: str = "",
) -> int:
    """Count domain signal hits for a module prefix."""
    text = _case_text(block)
    signals = _signals_for_prefix(prefix, module_desc, ctx)
    return sum(1 for s in signals if s in text)


def detect_dominant_domain(
    block: str,
    ctx: Optional[DomainGuardContext] = None,
    *,
    module_desc: str = "",
    min_hits: int = 1,
) -> Optional[str]:
    """Return module prefix with highest PRD-derived signal hit count."""
    text = _case_text(block)
    index = (ctx.signal_index if ctx else {}) or {}
    if not index and module_desc:
        prefix = _module_prefix(module_desc) or ""
        if prefix:
            index = {prefix: _signals_for_prefix(prefix, module_desc, ctx)}

    best_prefix: Optional[str] = None
    best_score = 0
    second_score = 0
    threshold = ctx.min_dominant_hits if ctx else min_hits
    scored: List[Tuple[int, str]] = []
    for prefix, signals in index.items():
        score = sum(1 for s in signals if s in text)
        if score > 0:
            scored.append((score, prefix))
    scored.sort(reverse=True)
    if scored:
        best_score, best_prefix = scored[0]
        if len(scored) > 1:
            second_score = scored[1][0]
    if best_score < 1:
        return None
    # Clear winner with one hit can still dominate when runner-up is weaker
    if best_score >= threshold:
        return best_prefix
    if best_score > second_score:
        return best_prefix
    return None


def detect_exclusive_term_owner(
    text: str,
    ctx: Optional[DomainGuardContext] = None,
) -> Optional[str]:
    """Return module prefix that owns the longest matching exclusive term."""
    body = _case_text(text)
    best_owner: Optional[str] = None
    best_len = 0
    for owner, terms in _exclusive_map(ctx).items():
        for term in terms:
            if term in body and len(term) > best_len:
                best_len = len(term)
                best_owner = owner
    return best_owner


def has_checkout_flow_signals(
    block: str,
    ctx: Optional[DomainGuardContext] = None,
    *,
    checkout_keywords: Optional[List[str]] = None,
) -> bool:
    """True when steps describe settlement/checkout flow (configurable via checkout_keywords)."""
    text = _case_text(block)
    kw_list = checkout_keywords or []
    if not kw_list:
        return False
    if any(kw in text for kw in kw_list):
        return True
    return False


def title_for_module_prefix(prefix: str, title_map: Dict[str, str]) -> Optional[str]:
    """Resolve canonical ``##`` title for a numeric module prefix."""
    if not prefix:
        return None
    for title in title_map.values():
        if _module_prefix(title) == prefix:
            return title
    return title_map.get(prefix)


def infer_case_module(
    block: str,
    title_map: Dict[str, str],
    ctx: Optional[DomainGuardContext] = None,
    *,
    module_desc: str = "",
) -> Optional[str]:
    """
    Infer best PRD module from case content.

    Priority: exclusive-term owner > strong dominant domain (score≥2) > weak dominant.
    """
    text = _case_text(block)
    min_hits = ctx.min_dominant_hits if ctx else 2

    owner = detect_exclusive_term_owner(text, ctx)
    if owner:
        return title_for_module_prefix(owner, title_map)

    dominant = detect_dominant_domain(block, ctx, module_desc=module_desc, min_hits=1)
    if not dominant:
        return None

    score = domain_signal_score(block, dominant, ctx, module_desc=module_desc)
    if score >= min_hits:
        return title_for_module_prefix(dominant, title_map)

    if score == 1 and not detect_exclusive_term_owner(text, ctx):
        return title_for_module_prefix(dominant, title_map)

    if _AUTH_FORM_HINTS.search(text) and ctx and ctx.auth_module_prefixes:
        best_auth: Optional[str] = None
        best_auth_score = 0
        for prefix in ctx.auth_module_prefixes:
            s = domain_signal_score(block, prefix, ctx, module_desc=module_desc)
            if s > best_auth_score:
                best_auth_score = s
                best_auth = prefix
        if best_auth and best_auth_score >= 1:
            return title_for_module_prefix(best_auth, title_map)

    return None


def should_delete_not_reassign(
    block: str,
    section_title: str,
    ctx: Optional[DomainGuardContext] = None,
) -> bool:
    """Auth/form scenarios under non-auth modules are noise — delete instead of reassign."""
    section_prefix = _module_prefix(section_title)
    auth_modules = ctx.auth_module_prefixes if ctx else set()
    if section_prefix and section_prefix in auth_modules:
        return False
    text = _case_text(block)
    owner = detect_exclusive_term_owner(text, ctx)
    if owner and owner in auth_modules and section_prefix != owner:
        return True
    if auth_modules and _AUTH_FORM_HINTS.search(text) and section_prefix not in auth_modules:
        return True
    return False


def _is_global_norm_prefix(prefix: str, *, global_prefix_pattern: str = "2.") -> bool:
    """Cross-cutting modules matching the configured global prefix pattern."""
    return bool(prefix and prefix.startswith(global_prefix_pattern))


def case_violates_module_domain(
    block: str,
    section_title: str,
    module_desc: str = "",
    ctx: Optional[DomainGuardContext] = None,
) -> Optional[str]:
    """
    Return violation reason if case steps clearly belong to another module.

    Rules (in order):
    1. Exclusive terms owned by module X must not appear under module Y (Y != X).
    2. If dominant domain from PRD signals != section prefix, reject (unless signal in module body).
    3. Auth/form exclusive terms under non-auth modules always reject.
    """
    section_prefix = _module_prefix(section_title)
    if not section_prefix:
        return None

    text = _case_text(block)
    exclusive = _exclusive_map(ctx)

    for owner, terms in exclusive.items():
        if owner == section_prefix:
            continue
        for term in terms:
            if term in text:
                return f"专属术语「{term}」应属于 {owner}，非 {section_prefix}"

    if _is_global_norm_prefix(section_prefix):
        auth_modules = ctx.auth_module_prefixes if ctx else set()
        if auth_modules and _AUTH_FORM_HINTS.search(text):
            if section_prefix not in auth_modules:
                return "登录/注册表单场景不应出现在全局规范模块"
        return None

    dominant = detect_dominant_domain(block, ctx, module_desc=module_desc, min_hits=1)
    if dominant and dominant != section_prefix:
        desc = module_desc or ""
        owner_signals = _signals_for_prefix(dominant, desc, ctx)
        hits_in_case = [s for s in owner_signals if s in text]
        min_hits = ctx.min_dominant_hits if ctx else 2
        if len(hits_in_case) >= min_hits and not any(s in desc for s in hits_in_case):
            return f"场景信号指向 {dominant}（{hits_in_case[0]}…），与模块 {section_prefix} 不一致"

    return None


def score_case_for_retention(
    block: str,
    section_title: str,
    module_desc: str = "",
    ctx: Optional[DomainGuardContext] = None,
) -> float:
    """
    Higher score = keep during budget trim.
    Domain-mismatch cases should already be filtered; this ranks survivors.
    """
    text = _case_text(block)
    desc = module_desc or ""
    score = 0.0

    prio = _case_priority(block)
    if prio == "P0":
        score += 20.0
    elif prio == "P1":
        score += 10.0
    else:
        score += 2.0

    prefix = _module_prefix(section_title) or ""
    if prefix:
        signals = _signals_for_prefix(prefix, desc, ctx)
        hits = sum(1 for s in signals if s in text)
        score += min(hits * 3.0, 15.0)

    desc_keywords = set(re.findall(r"[\u4e00-\u9fff]{2,6}", desc))
    desc_keywords -= {"用户", "页面", "功能", "操作", "场景", "系统"}
    if desc_keywords:
        kw_hits = sum(1 for k in desc_keywords if k in text)
        score += min(kw_hits * 1.5, 12.0)

    if case_violates_module_domain(block, section_title, module_desc, ctx):
        score -= 200.0

    if re.search(r"边界[/／]阈值校验", text):
        score -= 3.0
    if re.search(r"用例ID[：:].*_(014|015)\b", text):
        score -= 5.0

    if "预期结果" in text:
        exp = text.split("预期结果", 1)[-1].strip()
        if len(exp) > 40:
            score += 4.0

    return score


__all__ = [
    "DomainGuardContext",
    "detect_dominant_domain",
    "domain_signal_score",
    "detect_exclusive_term_owner",
    "has_checkout_flow_signals",
    "title_for_module_prefix",
    "infer_case_module",
    "should_delete_not_reassign",
    "case_violates_module_domain",
    "score_case_for_retention",
]

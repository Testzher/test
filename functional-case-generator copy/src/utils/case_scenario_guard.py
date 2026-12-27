"""
Scenario coherence guard: reject or reassign cases whose steps contradict the module task.

Complements module-domain guard (keyword ownership) with action-logic checks.
Uses DomainGuardContext for dynamic term detection — no product-specific hardcoding.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple

from src.utils.case_domain_guard import (
    DomainGuardContext,
    detect_dominant_domain,
    domain_signal_score,
    infer_case_module,
    _module_prefix,
)


# ── 场景不一致检测 ───────────────────────────────────────────────────


def case_scenario_incoherent(
    section_title: str,
    case_text: str,
    *,
    domain_guard_ctx: Optional[DomainGuardContext] = None,
    incoherent_rules: Optional[Sequence[dict]] = None,
) -> Optional[str]:
    """检查用例步骤与所属模块的场景逻辑是否矛盾。

    Args:
        section_title: 当前模块标题
        case_text: 用例全文
        domain_guard_ctx: 域守卫上下文（用于动态术语检测）
        incoherent_rules: 可配置的场景矛盾规则列表，每条规则格式：
            {"section_prefix": "3.9", "pattern": "正则", "reason": "原因"}
    """
    prefix = _module_prefix(section_title) or ""

    # 1. 执行可配置的场景矛盾规则
    if incoherent_rules:
        for rule in incoherent_rules:
            rule_prefix = rule.get("section_prefix", "")
            pattern = rule.get("pattern", "")
            reason = rule.get("reason", "")
            if not pattern:
                continue
            if prefix.startswith(rule_prefix):
                if re.search(pattern, case_text, re.IGNORECASE):
                    return reason or f"场景矛盾（规则: {rule_prefix}）"

    # 2. 基于专属术语的通用矛盾检测
    if domain_guard_ctx and domain_guard_ctx.exclusive_index:
        # 退出登录步骤中混入了其他模块的专属术语
        has_logout = bool(re.search(r"(退出登录|退出登录确认|注销登录)", case_text))
        if has_logout:
            for other_prefix, terms in domain_guard_ctx.exclusive_index.items():
                if other_prefix == prefix:
                    continue
                hit_count = sum(1 for t in terms if t in case_text)
                if hit_count >= 2:
                    other_title = other_prefix
                    return f"退出登录场景混入了{other_title}的专属术语"

    # 3. 基于域信号的通用矛盾检测（退出登录 + 其他模块步骤）
    has_logout = bool(re.search(r"(退出登录|退出登录确认)", case_text))
    if has_logout and domain_guard_ctx:
        other_signal_hits: Dict[str, int] = {}
        for other_prefix, signals in domain_guard_ctx.signal_index.items():
            if other_prefix == prefix:
                continue
            hit_count = sum(1 for s in signals if s in case_text)
            if hit_count >= 2:
                other_signal_hits[other_prefix] = hit_count
        if other_signal_hits:
            best_prefix = max(other_signal_hits, key=other_signal_hits.get)
            return f"退出登录场景混入了{best_prefix}模块的步骤"
    elif has_logout:
        # 无 domain_guard_ctx 时，用通用规则检测：
        # 退出登录后出现的表单校验步骤通常不属于退出登录场景
        form_signals = re.search(r"(编辑|修改|输入|填写|选择|校验|验证).+(页|表单|框)", case_text)
        if form_signals and not any(k in section_title for k in ("登录", "注册", "账号", "设置")):
            return "退出登录场景混入了表单操作步骤"

    return None


def _find_term_owner(ctx: DomainGuardContext, term: str) -> Optional[str]:
    """在 DomainGuardContext 的专属术语索引中查找 term 属于哪个模块。"""
    for owner_prefix, terms in ctx.exclusive_index.items():
        if term in terms or any(term in t for t in terms):
            return owner_prefix
    # 也检查信号索引
    for module_prefix, signals in ctx.signal_index.items():
        if any(term in s or s in term for s in signals):
            return module_prefix
    return None


# ── 场景重归位建议 ───────────────────────────────────────────────────


def propose_scenario_reassignment(
    section_title: str,
    case_text: str,
    *,
    domain_guard_ctx: Optional[DomainGuardContext] = None,
    prd_content: str = "",
) -> Optional[str]:
    """建议将用例重新分配到哪个模块（基于域信号和专属术语动态判断）。"""
    prefix = _module_prefix(section_title) or ""
    text = case_text

    if not domain_guard_ctx:
        return None

    # 1. 用例中出现了其他模块的专属术语（>=2个命中），且不属于当前模块
    other_prefix_hits: Dict[str, int] = {}
    for other_prefix, terms in domain_guard_ctx.exclusive_index.items():
        if other_prefix == prefix:
            continue
        hit_count = sum(1 for t in terms if t in text)
        if hit_count >= 2:
            other_prefix_hits[other_prefix] = hit_count

    if other_prefix_hits:
        # 找到命中最多的模块
        best_prefix = max(other_prefix_hits, key=other_prefix_hits.get)
        best_title = best_prefix
        return best_title

    # 2. 基于 infer_case_module 的推断（利用域信号得分）
    inf_result = infer_case_module(text, prd_content or "")
    if inf_result:
        inf_prefix, inf_title, inf_score = inf_result
        if inf_prefix and inf_prefix != prefix and inf_score >= 2:
            current_score = domain_signal_score(text, domain_guard_ctx.signal_index.get(prefix, []))
            if inf_score > current_score:
                return inf_title or inf_prefix

    return None


# ── 场景质量评分 ─────────────────────────────────────────────────────


def score_case_scenario_quality(
    case_text: str,
    *,
    domain_guard_ctx: Optional[DomainGuardContext] = None,
) -> float:
    """对用例的场景质量打分（0-10），惩罚场景内矛盾和逻辑混乱。"""
    score = 10.0

    # 步骤-结果对应
    steps = re.findall(r"^\d+\.\s+(.+)$", case_text, re.MULTILINE)
    exp_match = re.search(r"预期结果[：:]\s*(.+)", case_text, re.DOTALL)
    if steps and not exp_match:
        score -= 2.0

    # 重复操作步骤
    step_texts = [s.strip().lower() for s in steps]
    if len(step_texts) != len(set(step_texts)) and len(step_texts) > 3:
        score -= 1.5

    # 场景矛盾惩罚（使用域信号动态检测）
    if domain_guard_ctx:
        for other_prefix, terms in domain_guard_ctx.exclusive_index.items():
            hit_count = sum(1 for t in terms if t in case_text)
            if hit_count >= 3:
                score -= 2.0
                break

    # 异常/失败场景加分（合理场景）
    desc = case_text.lower()
    if any(k in desc for k in ("异常：", "失败", "错误")):
        if any(k in desc for k in ("异常", "失败", "错误")):
            score += 3.0

    return score


__all__ = [
    "case_scenario_incoherent",
    "propose_scenario_reassignment",
    "score_case_scenario_quality",
]

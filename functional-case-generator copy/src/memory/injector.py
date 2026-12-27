"""将记忆格式化为 prompt 块并按模块 relevance 筛选。"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from src.memory.store import MemoryStore, resolve_memory_dir
from src.utils.config import load_settings


def _module_matches(module_title: str, entry_module: str) -> bool:
    if not entry_module:
        return True
    a = (module_title or "").strip().lower()
    b = entry_module.strip().lower()
    if not a or not b:
        return False
    return a == b or a.startswith(b) or b.startswith(a) or _section_prefix(a) == _section_prefix(b)


def _section_prefix(title: str) -> str:
    m = re.match(r"^(\d+(?:\.\d+)*)", title.strip())
    return m.group(1) if m else ""


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 20].rstrip() + "\n- ...(已截断)"


def build_memory_block(
    module_title: str,
    *,
    category: str = "",
    prd_headings: Optional[List[str]] = None,
    memory_dir: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
) -> str:
    """
    为当前模块构建记忆注入块。未启用或无可注入内容时返回空字符串。
    """
    cfg = config or load_settings().get("memory", {}) or {}
    if not cfg.get("enabled", True) or not cfg.get("inject_enabled", True):
        return ""

    store = MemoryStore(resolve_memory_dir(memory_dir_setting=cfg.get("memory_dir", "memory")))
    max_chars = int(cfg.get("inject_max_chars", 3000))
    failure_max = int(cfg.get("failure_case_max_items", 5))

    sections: List[str] = []
    budget = max_chars

    # 1) generation_patterns — ~30% 预算
    if cfg.get("inject_generation_patterns", True):
        gen_budget = max(200, int(budget * 0.3))
        lines = ["### 生成规则"]
        used = len(lines[0]) + 1
        for p in store.list_generation_patterns():
            mod = p.get("module") or ""
            if mod and not _module_matches(module_title, mod):
                continue
            if p.get("well_learned"):
                line = f"- [{p.get('rule_id', '')}] {p.get('description', '')}"
            else:
                wrong = p.get("wrong_example", "")
                correct = p.get("correct_example", "")
                desc = p.get("description", "")
                line = f"- {desc}"
                if wrong and correct:
                    line += f"：× {wrong[:80]} → ✓ {correct[:80]}"
            if used + len(line) > gen_budget:
                break
            lines.append(line)
            used += len(line) + 1
        if len(lines) > 1:
            sections.append("\n".join(lines))
            budget -= used

    # 2) failure_cases
    if cfg.get("inject_failure_cases", True) and budget > 100:
        lines = ["### 常见错误（勿重犯）"]
        used = len(lines[0]) + 1
        count = 0
        for c in store.list_failure_cases():
            mod = c.get("module") or ""
            if mod and not _module_matches(module_title, mod):
                continue
            wrong = c.get("what_wrong", "")
            fixed = c.get("how_fixed", "")
            line = f"- × {wrong[:100]}"
            if fixed:
                line += f" → ✓ {fixed[:100]}"
            if used + len(line) > budget * 0.4:
                break
            lines.append(line)
            used += len(line) + 1
            count += 1
            if count >= failure_max:
                break
        if len(lines) > 1:
            sections.append("\n".join(lines))
            budget -= used

    # 3) dependency_chain_patterns
    if cfg.get("inject_chain_patterns", True) and budget > 80:
        lines = ["### 依赖链模式"]
        used = len(lines[0]) + 1
        for p in store.list_chain_patterns():
            mod = p.get("module") or ""
            if mod and not _module_matches(module_title, mod):
                continue
            steps = p.get("steps") or []
            step_text = "→".join(str(s) for s in steps) if steps else p.get("description", "")
            line = f"- {p.get('pattern_name', p.get('pattern_id', ''))}：{step_text[:120]}"
            if used + len(line) > budget * 0.25:
                break
            lines.append(line)
            used += len(line) + 1
        if len(lines) > 1:
            sections.append("\n".join(lines))
            budget -= used

    # 4) module_case_patterns — 最多 2 条
    if cfg.get("inject_module_patterns", True) and budget > 80:
        lines = ["### 参考样例（同模块）"]
        used = len(lines[0]) + 1
        count = 0
        for p in store.list_module_patterns():
            if not _module_matches(module_title, p.get("module", "")):
                continue
            cid = p.get("case_id", "")
            summary = p.get("summary", "") or p.get("steps_snippet", "")[:120]
            line = f"- 用例ID：{cid} — {summary[:150]}"
            if used + len(line) > budget:
                break
            lines.append(line)
            used += len(line) + 1
            count += 1
            if count >= 2:
                break
        if len(lines) > 1:
            sections.append("\n".join(lines))

    # 5) case adoption feedback
    if cfg.get("inject_case_adoption_feedback", True) and budget > 60:
        pos_max = int(cfg.get("case_adoption_positive_max", 2))
        neg_max = int(cfg.get("case_adoption_negative_max", 3))
        pos_lines = ["### 用例采纳经验（正向）"]
        neg_lines = ["### 用例采纳经验（负向，勿重犯）"]
        pos_used = len(pos_lines[0]) + 1
        neg_used = len(neg_lines[0]) + 1
        pos_count = neg_count = 0
        for e in store.list_case_adoption_positive():
            if not _module_matches(module_title, e.get("module", "")):
                continue
            line = f"- ✓ {e.get('case_id', '')}：{e.get('reason', '')[:80]}"
            if pos_used + len(line) > budget * 0.15:
                break
            pos_lines.append(line)
            pos_used += len(line) + 1
            pos_count += 1
            if pos_count >= pos_max:
                break
        for e in store.list_case_adoption_negative():
            if not _module_matches(module_title, e.get("module", "")):
                continue
            wrong = e.get("what_wrong", "") or e.get("reason", "")
            line = f"- × {e.get('case_id', '')}：{wrong[:100]}"
            if neg_used + len(line) > budget * 0.15:
                break
            neg_lines.append(line)
            neg_used += len(line) + 1
            neg_count += 1
            if neg_count >= neg_max:
                break
        if len(pos_lines) > 1:
            sections.append("\n".join(pos_lines))
            budget -= pos_used
        if len(neg_lines) > 1:
            sections.append("\n".join(neg_lines))
            budget -= neg_used

    # 6) kb adoption feedback
    if cfg.get("inject_kb_adoption_feedback", True) and budget > 60:
        kb_pos_max = int(cfg.get("kb_adoption_positive_max", 2))
        kb_neg_max = int(cfg.get("kb_adoption_negative_max", 3))
        kb_pos = ["### 知识库采纳经验（可信来源）"]
        kb_neg = ["### 知识库采纳经验（慎用/已屏蔽）"]
        kp_used = len(kb_pos[0]) + 1
        kn_used = len(kb_neg[0]) + 1
        kp_count = kn_count = 0
        for e in store.list_kb_adoption_positive(category=category, query=module_title):
            line = f"- ✓ [{e.get('kb_source', '')}] {e.get('reason', '')[:80]}"
            if kp_used + len(line) > budget * 0.12:
                break
            kb_pos.append(line)
            kp_used += len(line) + 1
            kp_count += 1
            if kp_count >= kb_pos_max:
                break
        for e in store.list_kb_adoption_negative(category=category, query=module_title):
            avoid = e.get("how_avoid", "") or e.get("what_wrong", "")
            suppress_tag = " [已屏蔽]" if e.get("suppress") else ""
            line = f"- × [{e.get('kb_source', '')}]{suppress_tag} {avoid[:90]}"
            if kn_used + len(line) > budget * 0.12:
                break
            kb_neg.append(line)
            kn_used += len(line) + 1
            kn_count += 1
            if kn_count >= kb_neg_max:
                break
        if len(kb_pos) > 1:
            sections.append("\n".join(kb_pos))
        if len(kb_neg) > 1:
            sections.append("\n".join(kb_neg))

    if not sections:
        return ""

    body = "\n\n".join(sections)
    header = "## 历史经验与反馈（必须遵守）"
    block = f"{header}\n{body}"
    return _truncate(block, max_chars)

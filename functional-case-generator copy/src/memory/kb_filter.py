"""根据 kb_adoption_feedback 过滤/降权知识库检索结果。"""

from __future__ import annotations

from typing import List, Tuple

from src.memory.store import MemoryStore, resolve_memory_dir
from src.utils.config import load_settings


def filter_kb_by_suppressed_sources(
    answer: str,
    context: str,
    *,
    category: str = "",
    query: str = "",
) -> Tuple[str, str]:
    """
    若 answer/context 含被 suppress 的 kb_source 片段，尝试移除或标注警告。
    """
    cfg = load_settings().get("memory", {}) or {}
    if not cfg.get("enabled", True) or not cfg.get("kb_suppress_on_negative", True):
        return answer, context

    store = MemoryStore(resolve_memory_dir(memory_dir_setting=cfg.get("memory_dir", "memory")))
    suppressed = store.list_suppressed_kb_sources(category=category, query=query)
    if not suppressed:
        return answer, context

    filtered_answer = answer
    warnings: List[str] = []
    for src in suppressed:
        if src and src in (answer or ""):
            filtered_answer = filtered_answer.replace(src, "")
            warnings.append(src)
        if src and src in (context or ""):
            warnings.append(f"context:{src}")

    if warnings:
        note = "【注意】以下知识库来源已标记为误导，生成时以 PRD 为准：" + "；".join(warnings[:3])
        if filtered_answer.strip():
            filtered_answer = f"{note}\n\n{filtered_answer.strip()}"
        else:
            filtered_answer = note

    return filtered_answer.strip(), context

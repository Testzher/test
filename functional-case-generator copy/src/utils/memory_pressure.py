"""低内存模式运行时开关。"""

from __future__ import annotations

import gc
from typing import Any, Dict, Optional


def apply_memory_efficient_runtime(
    generation_settings: Dict[str, Any],
    format_settings: Dict[str, Any],
    *,
    agent: Optional[object] = None,
) -> Dict[str, Any]:
    enabled = bool(generation_settings.get("memory_efficient_mode", False))
    flags = {
        "enabled": enabled,
        "clear_kb_each_feature": bool(
            generation_settings.get("memory_clear_kb_each_feature", False)
        ),
        "release_after_merge": bool(
            generation_settings.get("memory_release_after_merge", True)
        ),
    }
    if not enabled:
        return flags

    max_prompt = int(generation_settings.get("memory_max_prompt_length", 55000))
    max_tokens = int(generation_settings.get("memory_max_tokens", 16384))
    format_settings["max_prompt_length"] = max_prompt
    format_settings["max_tokens"] = max_tokens

    if agent is not None and hasattr(agent, "generator"):
        gen = agent.generator
        gen.max_prompt_length = max_prompt
        gen.max_tokens = max_tokens

    return flags


def release_gc(label: str = "") -> None:
    gc.collect()
    if label:
        print(f"🧹 GC 已执行（{label}）")

"""
内置提示词注册表：枚举与展示，不参与运行时解析链。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Iterator, List

BodyFn = Callable[[], str]


@dataclass(frozen=True)
class _Entry:
    slot_id: str
    module: str
    role: str
    title: str
    placeholders: tuple[str, ...]
    body_fn: BodyFn


def _body_functional_case_generation() -> str:
    from src.prompts.prompt_builder import FUNCTIONAL_CASE_GENERATION_SYSTEM_PROMPT
    return FUNCTIONAL_CASE_GENERATION_SYSTEM_PROMPT


def _body_functional_case_optimization() -> str:
    from src.prompts.prompt_builder import FUNCTIONAL_CASE_OPTIMIZE_SYSTEM_PROMPT
    return FUNCTIONAL_CASE_OPTIMIZE_SYSTEM_PROMPT


def _body_functional_case_user() -> str:
    from src.prompts.prompt_builder import build_test_case_prompt
    return build_test_case_prompt(
        answer="（示例知识库内容）",
        context="（示例知识库来源）",
        content="（示例核心需求内容）",
        reference_content="（示例参考内容）",
    )


def _body_functional_case_memory() -> str:
    from src.memory.injector import build_memory_block
    return build_memory_block("3.1 示例模块", category="demo_category") or "（当前无记忆注入内容）"


def _body_case_adoption_feedback() -> str:
    from src.memory.store import MemoryStore, resolve_memory_dir
    store = MemoryStore(resolve_memory_dir())
    pos = store.list_case_adoption_positive()[:2]
    neg = store.list_case_adoption_negative()[:2]
    lines = ["用例采纳正反馈:", *[f"- {p.get('case_id')}" for p in pos], "用例采纳负反馈:", *[f"- {n.get('case_id')}" for n in neg]]
    return "\n".join(lines) if pos or neg else "（暂无采纳反馈）"


def _body_kb_adoption_feedback() -> str:
    from src.memory.store import MemoryStore, resolve_memory_dir
    store = MemoryStore(resolve_memory_dir())
    pos = store.list_kb_adoption_positive(category="demo_category", query="3.1 示例模块")[:2]
    neg = store.list_kb_adoption_negative(category="demo_category", query="3.1 示例模块")[:2]
    lines = ["KB正反馈:", *[f"- {p.get('kb_source')}" for p in pos], "KB负反馈:", *[f"- {n.get('kb_source')}" for n in neg]]
    return "\n".join(lines) if pos or neg else "（暂无 KB 采纳反馈）"


def _body_functional_case_optimization_user() -> str:
    from src.prompts.prompt_builder import build_optimization_prompt
    return build_optimization_prompt(
        test_cases_content="（示例测试用例内容）",
        category="示例产品",
    )


_ENTRIES: List[_Entry] = [
    _Entry(
        slot_id="functional_case_generation.system",
        module="prompt_builder",
        role="system",
        title="功能用例生成 - 系统提示词",
        placeholders=(),
        body_fn=_body_functional_case_generation,
    ),
    _Entry(
        slot_id="functional_case_generation.user",
        module="prompt_builder",
        role="user",
        title="功能用例生成 - 用户提示词",
        placeholders=("answer", "context", "content", "reference_content", "memory_block"),
        body_fn=_body_functional_case_user,
    ),
    _Entry(
        slot_id="functional_case_generation.memory",
        module="memory_injector",
        role="context",
        title="功能用例生成 - 记忆注入块",
        placeholders=("module_title", "category"),
        body_fn=_body_functional_case_memory,
    ),
    _Entry(
        slot_id="functional_case_generation.case_adoption",
        module="memory_store",
        role="context",
        title="功能用例生成 - 用例采纳反馈",
        placeholders=("module",),
        body_fn=_body_case_adoption_feedback,
    ),
    _Entry(
        slot_id="functional_case_generation.kb_adoption",
        module="memory_store",
        role="context",
        title="功能用例生成 - 知识库采纳反馈",
        placeholders=("category", "query"),
        body_fn=_body_kb_adoption_feedback,
    ),
    _Entry(
        slot_id="functional_case_optimization.system",
        module="prompt_builder",
        role="system",
        title="功能用例优化 - 系统提示词",
        placeholders=(),
        body_fn=_body_functional_case_optimization,
    ),
    _Entry(
        slot_id="functional_case_optimization.user",
        module="prompt_builder",
        role="user",
        title="功能用例优化 - 用户提示词",
        placeholders=("category", "test_cases_content"),
        body_fn=_body_functional_case_optimization_user,
    ),
]


def get_prompt_by_slot(slot_id: str) -> Dict[str, str]:
    for e in _ENTRIES:
        if e.slot_id == slot_id:
            return {
                "slot_id": e.slot_id,
                "module": e.module,
                "role": e.role,
                "title": e.title,
                "placeholders": list(e.placeholders),
                "body_preview": e.body_fn(),
            }
    raise KeyError(f"Unknown slot_id: {slot_id}")


def list_prompts() -> Iterator[Dict[str, str]]:
    for e in _ENTRIES:
        yield {
            "slot_id": e.slot_id,
            "module": e.module,
            "role": e.role,
            "title": e.title,
            "placeholders": list(e.placeholders),
            "body_preview": e.body_fn(),
        }


def list_prompt_slot_ids() -> List[str]:
    return [e.slot_id for e in _ENTRIES]

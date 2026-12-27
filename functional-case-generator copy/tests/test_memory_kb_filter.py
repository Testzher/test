"""KB 过滤单元测试。"""

from __future__ import annotations

import pytest

from src.memory.kb_filter import filter_kb_by_suppressed_sources
from src.memory.store import MemoryStore


@pytest.fixture
def memory_dir(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    for name, content in (
        ("module_case_patterns.yaml", "patterns: []\n"),
        ("dependency_chain_patterns.yaml", "patterns: []\n"),
        ("generation_patterns.yaml", "patterns: []\n"),
        ("failure_cases.yaml", "cases: []\n"),
        ("case_adoption_feedback.yaml", "positive: []\nnegative: []\n"),
        ("kb_adoption_feedback.yaml", "positive: []\nnegative: []\n"),
    ):
        (d / name).write_text(content, encoding="utf-8")
    return d


def test_filter_kb_suppressed_source(memory_dir, monkeypatch):
    import src.memory.kb_filter as kbf

    store = MemoryStore(memory_dir)
    store.upsert_kb_adoption_negative(
        "kbf-1",
        category="demo_category",
        query="2.2 示例模块",
        kb_source="误导片段内容",
        what_wrong="过时",
        suppress=True,
    )

    monkeypatch.setattr(
        kbf,
        "load_settings",
        lambda: {
            "memory": {
                "enabled": True,
                "kb_suppress_on_negative": True,
                "memory_dir": str(memory_dir),
            }
        },
    )

    answer, context = filter_kb_by_suppressed_sources(
        "这是误导片段内容里的历史用例",
        "demo_category/示例模块",
        category="demo_category",
        query="2.2 示例模块",
    )
    assert "注意" in answer or "误导" not in answer

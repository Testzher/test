"""记忆注入器单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.memory.injector import build_memory_block
from src.memory.store import MemoryStore


@pytest.fixture
def seeded_memory(tmp_path, monkeypatch):
    mem = tmp_path / "memory"
    mem.mkdir()
    store = MemoryStore(mem)
    store.upsert_generation_pattern(
        "test-rule",
        description="功能点必须写 PRD 标题",
        wrong_example="分页查看",
        correct_example="2.2 示例模块",
    )
    store.upsert_failure_case(
        "fc-1",
        context="测试",
        what_wrong="功能点错位",
        how_fixed="写 PRD 模块标题",
        module="2.2 示例模块",
    )
    store.upsert_module_pattern(
        "2.2 示例模块",
        case_id="勾选记录_001",
        summary="勾选第一条可见记录",
        steps_snippet="1. 勾选记录",
    )
    store.upsert_case_adoption_positive(
        "caf-test",
        case_id="勾选记录_001",
        module="2.2 示例模块",
        reason="评审通过",
    )
    store.upsert_case_adoption_negative(
        "caf-neg-test",
        case_id="批量删除_003",
        module="2.2 示例模块",
        what_wrong="P0 批量操作",
    )
    store.upsert_kb_adoption_positive(
        "kbf-pos",
        category="demo_category",
        query="2.2 示例模块",
        kb_source="demo_category/示例模块",
        reason="主流程正确",
    )
    store.upsert_kb_adoption_negative(
        "kbf-neg",
        category="demo_category",
        query="2.2 示例模块",
        kb_source="过时批量删除",
        what_wrong="含废弃流程",
        suppress=True,
    )

    import src.memory.injector as inj

    def fake_load():
        return {
            "memory": {
                "enabled": True,
                "inject_enabled": True,
                "memory_dir": str(mem),
                "inject_max_chars": 3000,
                "inject_generation_patterns": True,
                "inject_failure_cases": True,
                "inject_chain_patterns": True,
                "inject_module_patterns": True,
                "inject_case_adoption_feedback": True,
                "inject_kb_adoption_feedback": True,
                "case_adoption_positive_max": 2,
                "case_adoption_negative_max": 3,
                "kb_adoption_positive_max": 2,
                "kb_adoption_negative_max": 3,
                "failure_case_max_items": 5,
            }
        }

    monkeypatch.setattr(inj, "load_settings", fake_load)
    return mem


def test_build_memory_block_contains_adoption_sections(seeded_memory, monkeypatch):
    import src.memory.injector as inj

    def fake_load():
        return {
            "memory": {
                "enabled": True,
                "inject_enabled": True,
                "memory_dir": str(seeded_memory),
                "inject_max_chars": 5000,
                "inject_generation_patterns": True,
                "inject_failure_cases": True,
                "inject_chain_patterns": True,
                "inject_module_patterns": True,
                "inject_case_adoption_feedback": True,
                "inject_kb_adoption_feedback": True,
                "failure_case_max_items": 5,
            }
        }

    monkeypatch.setattr(inj, "load_settings", fake_load)
    block = build_memory_block("2.2 示例模块", category="demo_category")
    assert "用例采纳经验" in block
    assert "知识库采纳经验" in block
    assert "批量删除_003" in block or "P0" in block


def test_build_memory_block_contains_sections(seeded_memory):
    block = build_memory_block("2.2 示例模块")
    assert "历史经验与反馈" in block
    assert "生成规则" in block
    assert "常见错误" in block
    assert "参考样例" in block
    assert "2.2 示例模块" in block or "勾选" in block


def test_build_memory_block_disabled(monkeypatch):
    import src.memory.injector as inj

    monkeypatch.setattr(inj, "load_settings", lambda: {"memory": {"enabled": False}})
    assert build_memory_block("2.2 示例模块") == ""


def test_build_memory_block_truncation(seeded_memory, monkeypatch):
    import src.memory.injector as inj

    def fake_load():
        return {
            "memory": {
                "enabled": True,
                "inject_enabled": True,
                "memory_dir": str(seeded_memory),
                "inject_max_chars": 200,
                "inject_generation_patterns": True,
                "inject_failure_cases": True,
                "inject_chain_patterns": True,
                "inject_module_patterns": True,
                "failure_case_max_items": 5,
            }
        }

    monkeypatch.setattr(inj, "load_settings", fake_load)
    block = build_memory_block("2.2 示例模块")
    assert len(block) <= 220
    assert "已截断" in block or len(block) <= 200


def test_module_filter_excludes_other_module(seeded_memory, monkeypatch):
    import src.memory.injector as inj

    def fake_load():
        return {
            "memory": {
                "enabled": True,
                "inject_enabled": True,
                "memory_dir": str(seeded_memory),
                "inject_max_chars": 3000,
                "inject_generation_patterns": True,
                "inject_failure_cases": True,
                "inject_chain_patterns": False,
                "inject_module_patterns": True,
                "failure_case_max_items": 5,
            }
        }

    monkeypatch.setattr(inj, "load_settings", fake_load)
    block = build_memory_block("4.1 其他模块")
    # failure case is scoped to 2.2 示例模块 — should not appear
    assert "功能点错位" not in block

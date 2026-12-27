"""记忆提取器单元测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from src.memory.extractor import (
    extract_from_quality_report,
    extract_from_case_diff,
    extract_rejected_cases_from_md,
    ingest_feedback,
    record_kb_feedback,
)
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


def test_extract_from_quality_report_lifecycle(memory_dir):
    store = MemoryStore(memory_dir)
    report = {
        "lifecycle_order_violations": 3,
        "removed_by_capability_guard": 2,
        "removed_by_domain_guard": 1,
        "feature_point_heading_hit_rate": 0.9,
        "feature_points_total": 10,
        "feature_point_heading_hits": 9,
        "output_target": "out.md",
    }
    n = extract_from_quality_report(report, store=store)
    assert n >= 3
    failures = store.list_failure_cases()
    assert any("生命周期" in c.get("what_wrong", "") for c in failures)


def test_extract_from_case_diff_feature_point(memory_dir):
    store = MemoryStore(memory_dir)
    baseline = """
### 2.2 示例模块
#### 用例ID：勾选记录_001
##### 功能点：分页查看
##### 操作步骤：
1. 点击勾选
##### 预期结果：
1. 展示结算栏
"""
    adopted = """
### 2.2 示例模块
#### 用例ID：勾选记录_001
##### 功能点：2.2 示例模块
##### 操作步骤：
1. 在列表中勾选第一条可见记录
##### 预期结果：
1. 页面底部展示结算栏
"""
    n = extract_from_case_diff(baseline, adopted, store=store, module_hint="2.2 示例模块")
    assert n >= 1
    patterns = store.list_generation_patterns()
    assert any("功能点" in p.get("description", "") for p in patterns)


def test_ingest_feedback_with_quality_report(memory_dir, tmp_path, monkeypatch):
    import src.memory.extractor as ext

    monkeypatch.setattr(
        ext,
        "load_settings",
        lambda: {"memory": {"enabled": True, "memory_dir": str(memory_dir)}},
    )
    report_path = tmp_path / "report.json"
    report_path.write_text(
        json.dumps({"lifecycle_order_violations": 1, "output_target": "x.md"}),
        encoding="utf-8",
    )
    stats = ingest_feedback(
        quality_report_path=str(report_path),
        module="首页",
        project_root=memory_dir.parent,
    )
    assert stats["quality_report"] >= 1


def test_ingest_feedback_module_patterns(memory_dir, monkeypatch):
    import src.memory.extractor as ext

    def fake_load():
        return {"memory": {"enabled": True, "memory_dir": str(memory_dir)}}

    monkeypatch.setattr(ext, "load_settings", fake_load)

    adopted = memory_dir.parent / "adopted.md"
    adopted.write_text(
        """
### 2.2 示例模块
#### 用例ID：勾选记录_001
##### 功能点：2.2 示例模块
##### 操作步骤：
1. 勾选第一条记录
##### 预期结果：
1. 展示结算栏
""",
        encoding="utf-8",
    )

    stats = ingest_feedback(
        adopted_path=str(adopted),
        module="2.2 示例模块",
        project_root=memory_dir.parent,
    )
    assert stats["module_patterns"] >= 1
    assert stats["case_adoption_positive"] >= 1


def test_extract_rejected_cases(memory_dir, monkeypatch):
    import src.memory.extractor as ext
    monkeypatch.setattr(ext, "load_settings", lambda: {"memory": {"enabled": True, "memory_dir": str(memory_dir)}})
    store = MemoryStore(memory_dir)
    rejected = """
### 2.2 示例模块
#### 用例ID：批量删除_003
##### 功能点：2.2 示例模块
##### 操作步骤：
1. 勾选多条记录后点击删除
##### 预期结果：
1. 删除成功
"""
    n = extract_rejected_cases_from_md(rejected, store=store, module_filter="2.2 示例模块")
    assert n >= 1
    assert len(store.list_case_adoption_negative()) >= 1
    assert len(store.list_failure_cases()) >= 1


def test_record_kb_feedback(memory_dir):
    store = MemoryStore(memory_dir)
    data = {
        "positive": [{"category": "demo_category", "query": "2.2 示例模块", "kb_source": "kb/a", "reason": "好用"}],
        "negative": [{"category": "demo_category", "query": "2.2 示例模块", "kb_source": "kb/b", "what_wrong": "过时", "suppress": True}],
    }
    stats = record_kb_feedback(data, store=store)
    assert stats["kb_positive"] == 1
    assert stats["kb_negative"] == 1
    assert store.list_suppressed_kb_sources(category="demo_category", query="2.2 示例模块") == ["kb/b"]


def test_ingest_kb_feedback_json(memory_dir, tmp_path, monkeypatch):
    import src.memory.extractor as ext
    monkeypatch.setattr(ext, "load_settings", lambda: {"memory": {"enabled": True, "memory_dir": str(memory_dir)}})
    kb_path = tmp_path / "kb_feedback.json"
    kb_path.write_text(
        '{"positive":[{"category":"demo_category","query":"首页","kb_source":"s1","reason":"ok"}],"negative":[]}',
        encoding="utf-8",
    )
    stats = ingest_feedback(kb_feedback_path=str(kb_path), project_root=memory_dir.parent)
    assert stats["kb_positive"] == 1

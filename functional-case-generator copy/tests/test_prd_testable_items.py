"""Tests for dynamic PRD testable item extraction and item-based trim."""

from pathlib import Path

from src.utils.prd_testable_items import (
    case_covers_item,
    compute_trim_budget_from_items,
    extract_checkpoints_from_prd,
    extract_testable_items_from_module,
    select_cases_for_item_coverage,
)


SAMPLE_TABLE_MODULE = """
### 2.3 异常处理

| 场景 | 提示文案 |
|------|----------|
| 网络无法连接 | 「网络连接失败，请检查您的网络后重试」 |
| 登录已过期 | 「登录已过期，请重新登录」 |
"""


def test_extract_quotes_and_table_rows():
    items = extract_testable_items_from_module("2.3 异常处理", SAMPLE_TABLE_MODULE)
    assert len(items) >= 2
    literals = [lit for it in items for lit in it.literals]
    assert any("登录已过期" in x for x in literals)
    assert any("网络连接失败" in x for x in literals)


def test_trim_budget_scales_with_items():
    b4 = compute_trim_budget_from_items(4, base=2, per_item=1, max_module_total=25)
    b12 = compute_trim_budget_from_items(12, base=2, per_item=1, max_module_total=25)
    assert b4[2] < b12[2]
    assert b12[2] >= 12


def test_select_cases_prefers_item_coverage():
    items = extract_testable_items_from_module("2.3 异常处理", SAMPLE_TABLE_MODULE)
    generic = "\n".join(
        [
            "#### 用例ID：g1",
            "##### 功能点：2.3 异常处理",
            "##### 操作步骤",
            "1. 随便点",
            "##### 预期结果",
            "成功",
        ]
    )
    specific = "\n".join(
        [
            "#### 用例ID：g2",
            "##### 功能点：2.3 异常处理",
            "##### 操作步骤",
            "1. 过期登录态访问",
            "##### 预期结果",
            "页面提示「登录已过期，请重新登录」",
        ]
    )
    kept = select_cases_for_item_coverage(
        [generic, specific],
        items,
        max_total=4,
        section_title="2.3 异常处理",
        module_desc=SAMPLE_TABLE_MODULE,
    )
    assert any(
        any(case_covers_item(b, it) for it in items if "登录已过期" in it.title or "登录已过期" in it.literals)
        for b in kept
    )
    assert any("登录已过期" in b for b in kept)


def test_dynamic_checkpoints_from_example_prd():
    prd_path = Path(__file__).resolve().parents[1] / "docs" / "example_prd.md"
    if not prd_path.exists():
        return
    prd = prd_path.read_text(encoding="utf-8")
    rows = extract_checkpoints_from_prd(prd)
    assert len(rows) >= 20
    mods = {r[0] for r in rows}
    assert "3.1" in mods or "3.2" in mods

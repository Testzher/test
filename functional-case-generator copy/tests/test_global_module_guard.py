"""Tests for global norm module guards and fallbacks."""

from pathlib import Path

from src.utils.case_domain_guard import case_violates_module_domain
from src.utils.case_validation import filter_cases_in_block
from src.utils.global_module_guard import (
    capability_guard_applies,
    is_global_norm_module,
    recover_global_and_fallback_sections,
    synthesize_module_fallback_cases,
)


def test_is_global_norm_module():
    assert is_global_norm_module("2.3 全局异常")
    assert not is_global_norm_module("3.1 列表管理")


def test_capability_guard_skipped_for_2_3():
    assert not capability_guard_applies("2.3 全局异常", "短正文")
    assert capability_guard_applies("3.2 列表筛选", "支持搜索与分页")


def test_domain_guard_allows_loading_in_2_3():
    block = "\n".join(
        [
            "#### 用例ID：x",
            "##### 功能点：2.3 全局异常提示规范",
            "##### 操作步骤",
            "1. 触发加载中状态",
            "##### 预期结果",
            "显示加载中",
        ]
    )
    assert case_violates_module_domain(block, "2.3 全局异常提示规范", "") is None


def test_synthesize_from_prd_table_not_hardcoded():
    body = """
| 场景 | 提示 |
|------|------|
| 登录已过期 | 「登录已过期，请重新登录」 |
"""
    blocks = synthesize_module_fallback_cases("2.3 异常处理", body)
    assert blocks
    assert "登录已过期" in "\n".join(blocks)


def test_filter_injects_fallback_when_all_removed():
    block = "\n".join(
        [
            "#### 用例ID：bad",
            "##### 功能点：9.9 虚构模块",
            "##### 操作步骤",
            "1. x",
            "##### 预期结果",
            "y",
        ]
    )
    body = "| 场景 | 提示 |\n| 登录已过期 | 「登录已过期，请重新登录」 |"
    md = "## 2.3 异常处理\n\n" + block
    out, stats = filter_cases_in_block(
        md,
        whitelist={"2.3 异常处理"},
        section_title="2.3 异常处理",
        module_desc=body,
        whitelist_enabled=True,
        guard_enabled=True,
        domain_guard_enabled=True,
    )
    assert stats["fallback_injected"] >= 1
    assert "登录已过期" in out


def test_recover_inserts_missing_2_3_between_2_2_and_2_4():
    prd_path = (
        Path(__file__).resolve().parents[1] / "docs" / "example_prd.md"
    )
    if not prd_path.exists():
        return
    prd = prd_path.read_text(encoding="utf-8")
    md = "\n".join(
        [
            "# 功能测试用例",
            "",
            "## 2.2 通用反馈机制",
            "",
            "#### 用例ID：a",
            "##### 功能点：2.2 通用反馈机制",
            "##### 操作步骤",
            "1. x",
            "##### 预期结果",
            "y",
            "",
            "## 2.4 权限与登录",
            "",
            "#### 用例ID：b",
            "##### 功能点：2.4 权限与登录",
            "##### 操作步骤",
            "1. z",
            "##### 预期结果",
            "w",
            "",
        ]
    )
    out, n = recover_global_and_fallback_sections(md, prd_content=prd)
    assert n >= 1
    assert "2.3" in out or "异常" in out
    idx_22 = out.find("## 2.2")
    idx_24 = out.find("## 2.4")
    idx_23 = out.find("2.3")
    assert idx_22 >= 0 and idx_24 >= 0 and idx_23 >= 0
    assert idx_22 < idx_23 < idx_24

"""Tests for case merge / PRD normalize / trim fixes."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.case_validation import feature_point_hits_whitelist
from src.utils.case_merge import (
    dedupe_case_blocks,
    dedupe_markdown_cases,
    strip_llm_meta_blocks,
    reorganize_merged_markdown,
)
from src.utils.prd_normalizer import (
    extract_prd_module_titles,
    normalize_prd_for_generation,
    resolve_canonical_module_title,
    build_module_title_map,
)
from src.utils.requirement_structuring import trim_excess_cases_in_block


SAMPLE_PRD = """
## 2. 全局交互规范
### 2.1 页面导航体系
导航三层结构。
### 2.2 通用反馈机制
Toast 3 秒消失。

## 3. 功能模块详解
### 3.1 首页
轮播 4 秒切换。
### 3.4 数据暂存
全选，去提交。
### 3.5 表单提交
提交记录，实付金额。
"""


def test_normalize_prd_promotes_modules():
    out = normalize_prd_for_generation(
        SAMPLE_PRD,
        cross_sections=["2.1 页面导航体系", "2.2 通用反馈机制"],
    )
    assert "## 3.1 首页" in out
    assert "## 2.1 页面导航体系" in out
    assert "### 3.1 首页" not in out


def test_extract_module_titles():
    titles = extract_prd_module_titles(
        SAMPLE_PRD, cross_sections=["2.1 页面导航体系"]
    )
    assert "3.1 首页" in titles
    assert "2.1 页面导航体系" in titles


def test_strict_whitelist_rejects_subsection():
    wl = {"3.1 首页", "3.2 列表与搜索"}
    assert feature_point_hits_whitelist("3.1 首页", wl)
    assert not feature_point_hits_whitelist("3.1.1 首页功能测试用例", wl)
    assert not feature_point_hits_whitelist("", wl)


def test_trim_enforces_p0_even_under_total_cap():
    md = """
#### 用例ID：a_001
##### 优先级：P0
##### 操作步骤
1. step
##### 预期结果
1. ok

#### 用例ID：b_002
##### 优先级：P0
##### 操作步骤
1. step2
##### 预期结果
1. ok2

#### 用例ID：c_003
##### 优先级：P0
##### 操作步骤
1. step3
##### 预期结果
1. ok3

#### 用例ID：d_004
##### 优先级：P1
##### 操作步骤
1. step4
##### 预期结果
1. ok4
"""
    trimmed, removed = trim_excess_cases_in_block(md, max_p0=2, max_p1=2, max_total=8)
    assert removed == 1
    assert trimmed.count("用例ID") == 3


def test_strip_llm_meta():
    md = """
### 修正后用例清单（P0 ≤ 3）
#### 用例ID：x_001
##### 优先级：P0
"""
    out = strip_llm_meta_blocks(md)
    assert "修正后用例" not in out
    assert "x_001" in out


def test_dedupe_identical_blocks():
    block = "#### 用例ID：t_001\n##### 操作步骤\n1. 进入个人中心\n##### 预期结果\n1. ok"
    kept, removed = dedupe_case_blocks([block, block, block])
    assert len(kept) == 1
    assert removed == 2


def test_reorganize_by_module():
    messy = """
## 3.1 登录与注册
#### 用例ID：首页轮播_001
##### 功能点：3.1.1 首页功能测试用例
##### 优先级：P0
##### 操作步骤
1. 观察轮播
##### 预期结果
1. 4秒切换

#### 用例ID：搜索_001
##### 功能点：3.2 列表与搜索
##### 优先级：P0
##### 操作步骤
1. 搜索
##### 预期结果
1. 有结果
"""
    out, stats = reorganize_merged_markdown(messy, SAMPLE_PRD)
    assert "## 3.1 首页" in out
    assert "首页轮播_001" in out
    assert "3.1 登录与注册" not in out
    assert stats["reorganized"] >= 1


def test_resolve_module_distinguishes_3_1_and_3_11():
    prd = SAMPLE_PRD + """
### 3.11 账号设置
修改昵称与密码。
"""
    title_map = build_module_title_map(prd)
    assert resolve_canonical_module_title("3.11 账号设置", title_map) == "3.11 账号设置"
    assert resolve_canonical_module_title("3.1 首页", title_map) == "3.1 首页"
    assert resolve_canonical_module_title("账号设置", title_map) == "3.11 账号设置"


def test_merge_fallback_assigns_checkout_to_35():
    from src.utils.case_merge import merge_feature_results_by_module

    fragment = """
#### 用例ID：submit_001
##### 功能点：3.4 数据暂存
##### 优先级：P0
##### 操作步骤
1. 进入表单提交页
2. 点击提交查看实付金额
##### 预期结果
1. 弹窗提交成功
"""
    out, stats = merge_feature_results_by_module(
        {"表单提交": fragment},
        ["表单提交"],
        SAMPLE_PRD,
    )
    assert "## 3.5 表单提交" in out
    assert "submit_001" in out
    assert stats["blocks_out"] >= 1


def test_dedupe_preserves_module_sections():
    block_a = (
        "#### 用例ID：a_001\n##### 功能点：3.10 联系信息管理\n"
        "##### 操作步骤\n1. 进入联系信息页\n##### 预期结果\n1. ok"
    )
    block_b = (
        "#### 用例ID：b_001\n##### 功能点：3.11 账号设置\n"
        "##### 操作步骤\n1. 进入设置页\n##### 预期结果\n1. ok"
    )
    md = f"# 功能测试用例\n\n## 3.10 联系信息管理\n\n{block_a}\n\n## 3.11 账号设置\n\n{block_b}\n"
    out, removed = dedupe_markdown_cases(md)
    assert removed == 0
    assert "## 3.10 联系信息管理" in out
    assert "## 3.11 账号设置" in out
    assert out.count("用例ID") == 2

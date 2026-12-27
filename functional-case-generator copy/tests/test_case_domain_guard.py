"""Tests for module domain guard and quality-ranked trim."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.case_domain_guard import (
    DomainGuardContext,
    case_violates_module_domain,
    score_case_for_retention,
)
from src.utils.case_validation import trim_excess_cases_ranked, validate_and_filter_merged_cases

SAMPLE_PRD = """
## 3. 功能模块详解
### 3.2 列表与搜索
每页 10 条，支持搜索、筛选、排序与分页。
### 3.4 数据暂存
全选，去提交，小计。
### 3.5 表单提交
提交记录，实付金额，联系信息卡片。
### 3.7 记录列表
待处理，取消记录，列表 Tab。
### 3.12 登录与注册
登录页，立即登录，密码长度为 6-16 位。
"""


def _sample_ctx() -> DomainGuardContext:
    return DomainGuardContext.from_feature_map(
        {
            "3.2 列表与搜索": "每页 10 条，支持搜索、筛选、排序与分页。",
            "3.4 数据暂存": "全选，去提交，小计。",
            "3.5 表单提交": "提交记录，实付金额，联系信息卡片。",
            "3.7 记录列表": "待处理，取消记录，列表 Tab。",
            "3.12 登录与注册": "登录页，立即登录，密码长度为 6-16 位。",
        }
    )


def test_reject_login_case_under_product_list():
    block = """
#### 用例ID：密码长度不符_001
##### 功能点：3.2 列表与搜索
##### 优先级：P1
##### 前置条件：用户已进入注册页面
##### 操作步骤
1. 在密码输入框中输入5位字符
2. 点击「注册」按钮
##### 预期结果
1. 页面提示「密码长度为 6-16 位」
"""
    reason = case_violates_module_domain(
        block,
        "3.2 列表与搜索",
        "每页 10 条，支持搜索、筛选、排序与分页。",
        _sample_ctx(),
    )
    assert reason is not None


def test_keep_valid_list_case():
    block = """
#### 用例ID：排序_001
##### 功能点：3.2 列表与搜索
##### 优先级：P0
##### 操作步骤
1. 点击排序按钮中的「价格」选项
2. 验证列表按价格升序排列
##### 预期结果
1. 列表按价格升序排列
"""
    assert case_violates_module_domain(
        block,
        "3.2 列表与搜索",
        "每页 10 条，支持搜索、筛选、排序与分页。",
        _sample_ctx(),
    ) is None


def test_trim_keeps_module_floor():
    md = """
## 3.5 表单提交
#### 用例ID：a_p0
##### 优先级：P0
##### 操作步骤
1. 进入表单提交页
2. 点击提交
##### 预期结果
1. 提交成功

#### 用例ID：b_p1
##### 优先级：P1
##### 操作步骤
1. 边界校验
##### 预期结果
1. ok

#### 用例ID：c_p1
##### 优先级：P1
##### 操作步骤
1. 其他
##### 预期结果
1. ok
"""
    out, removed = trim_excess_cases_ranked(
        md,
        max_p0=1,
        max_p1=0,
        max_total=1,
        section_title="3.5 表单提交",
        module_desc="提交记录，实付金额",
        min_p0=1,
        min_total=1,
    )
    assert removed >= 1
    assert "a_p0" in out
    assert out.count("用例ID") >= 1


def test_validate_filters_domain_mismatch():
    md = """## 3.7 记录列表

#### 用例ID：错配_001
##### 功能点：3.7 记录列表
##### 优先级：P1
##### 操作步骤
1. 在登录页输入错误密码
2. 点击立即登录
##### 预期结果
1. 账号或密码错误
"""
    out, stats = validate_and_filter_merged_cases(
        md,
        prd_content=SAMPLE_PRD,
        feature_desc_map={
            "3.7 记录列表": "待处理，取消记录",
            "3.12 登录与注册": "登录页，立即登录，密码长度为 6-16 位",
        },
        domain_guard_enabled=True,
        guard_enabled=False,
    )
    assert stats.get("reassigned", 0) >= 1
    assert "错配_001" in out
    assert "## 3.12 登录与注册" in out
    assert "错配_001" not in out.split("## 3.7 记录列表", 1)[-1] if "## 3.7 记录列表" in out else True


def test_checkout_mislabeled_as_cart_reassigned_to_35():
    """Mislabeled submit-flow cases must land under 3.5, not deleted."""
    md = textwrap.dedent(
        """
        ## 3.4 数据暂存

        #### 用例ID：stash_submit_001
        ##### 功能点：3.4 数据暂存
        ##### 优先级：P0
        ##### 操作步骤
        1. 勾选记录点击提交进入表单页
        2. 点击提交
        ##### 预期结果
        1. 提交成功

        #### 用例ID：form_contact_001
        ##### 功能点：3.5 表单提交
        ##### 优先级：P0
        ##### 操作步骤
        1. 进入表单页选择联系信息
        2. 查看金额并点击提交
        ##### 预期结果
        1. 成功

        #### 用例ID：stash_stock_001
        ##### 功能点：3.4 数据暂存
        ##### 优先级：P1
        ##### 操作步骤
        1. 暂存区提交后在表单页提示库存不足
        ##### 预期结果
        1. 返回提交页
        """
    ).strip()
    out, stats = validate_and_filter_merged_cases(
        md,
        prd_content=SAMPLE_PRD,
        feature_desc_map={
            "3.4 数据暂存": "全选，去提交，小计",
            "3.5 表单提交": "提交记录，实付金额，联系信息卡片",
        },
        domain_guard_enabled=True,
        guard_enabled=False,
    )
    assert stats.get("reassigned", 0) >= 1
    assert "## 3.5 表单提交" in out
    assert "stash_submit_001" in out
    assert "form_contact_001" in out

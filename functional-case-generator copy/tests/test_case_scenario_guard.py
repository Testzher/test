"""Tests for scenario coherence guard."""

from __future__ import annotations

from src.utils.case_scenario_guard import (
    case_scenario_incoherent,
    propose_scenario_reassignment,
    score_case_scenario_quality,
)
from src.utils.prd_testable_items import (
    PrdTestableItem,
    score_case_item_coverage,
)
from src.utils.feature_granularity import (
    is_forced_generation_feature,
    is_generation_excluded_feature,
    partition_features_for_generation,
)


def _sample_block(title: str, steps: str) -> str:
    return f"""##### 功能点：{title}
##### 用例标题：测试
##### 优先级：P1
##### 前置条件：已登录
##### 操作步骤
{steps}
##### 预期结果
正常
"""


def test_incoherent_exit_login_with_phone_validation():
    block = _sample_block(
        "3.3 用户中心",
        "1. 点击退出登录\n2. 请输入正确的手机号码\n3. 确认退出",
    )
    reason = case_scenario_incoherent(block, "3.9 个人中心")
    assert reason is not None


def test_reassign_order_detail_from_checkout():
    block = _sample_block(
        "3.5 表单提交",
        "1. 进入详情页\n2. 查看状态卡片\n3. 查看操作记录",
    )
    title_map = {
        "3.5": "3.5 表单提交",
        "3.8": "3.8 详情页",
        "表单提交": "3.5 表单提交",
        "详情页": "3.8 详情页",
    }
    target = propose_scenario_reassignment(block, "3.5 表单提交", title_map)
    assert target == "3.8 详情页"


def test_reassign_address_form_from_payment():
    block = _sample_block(
        "3.6 支付",
        "1. 进入地址编辑页\n2. 请选择所在地区\n3. 保存",
    )
    title_map = {
        "3.6": "3.6 支付",
        "3.10": "3.10 联系信息管理",
        "支付": "3.6 支付",
        "联系信息管理": "3.10 联系信息管理",
    }
    target = propose_scenario_reassignment(block, "3.6 支付", title_map)
    assert target == "3.10 联系信息管理"


def test_scenario_quality_bonus_for_item_coverage():
    block = _sample_block(
        "3.2 列表筛选",
        "1. 游客输入搜索关键词\n2. 页面提示请输入搜索关键词",
    )
    items = [
        PrdTestableItem(
            item_id="3.2-01",
            module_prefix="3.2",
            title="关键词为空",
            keywords=["请输入搜索关键词"],
            literals=["请输入搜索关键词"],
        )
    ]
    score = score_case_scenario_quality(
        block, "3.2 列表筛选", "", testable_items=items
    )
    assert score >= score_case_item_coverage(block, items)


def test_forced_modules_bypass_exclude():
    forced = ["2.3 异常处理", "2.4 权限与登录"]
    assert is_forced_generation_feature("异常处理", forced)
    assert not is_generation_excluded_feature(
        "异常处理",
        generation_exclude=["异常处理", "权限与登录"],
        reference_section_indicators=["异常处理"],
        forced_generation_modules=forced,
    )


def test_item_coverage_bonus_from_prd_literal():
    block = _sample_block(
        "2.3 异常处理",
        "1. 模拟登录已过期\n2. 提示「登录已过期，请重新登录」",
    )
    items = [
        PrdTestableItem(
            item_id="2.3-01",
            module_prefix="2.3",
            title="登录已过期",
            literals=["登录已过期，请重新登录"],
            keywords=["登录已过期"],
        )
    ]
    assert score_case_item_coverage(block, items) >= 16.0


def test_partition_includes_forced_modules():
    titles = ["首页", "异常处理", "权限与登录", "示例模块"]
    desc_map = {t: f"{t} 描述" for t in titles}
    gen, ref, _ = partition_features_for_generation(
        titles,
        desc_map,
        generation_exclude=["异常处理", "权限与登录"],
        reference_section_indicators=["异常处理", "权限与登录"],
        forced_generation_modules=["2.3 异常处理", "2.4 权限与登录"],
    )
    assert "异常处理" in gen
    assert "权限与登录" in gen

"""测点清单：从 PRD 动态推导字段/场景测试点。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.test_point_planner import (
    build_test_point_plan,
    rebuild_hierarchy_markdown,
    render_test_point_plan,
)

FORM_SECTION = """
| 字段 | 校验规则 |
|------|----------|
| 手机号 | 必填，11 位，1 开头数字 |
| 密码（注册） | 必填，6-16 位字符 |
| 确认密码 | 必填，须与密码完全一致 |
"""

EXCEPTION_SECTION = """
| 场景 | 用户可见提示 |
|------|-------------|
| 手机号格式错误 | 「请输入正确的手机号码」|
| 密码为空 | 「请输入密码」|
| 手机号已注册 | 「该手机号已注册，请直接登录」|
| 密码长度不符 | 「密码长度为 6-16 位」|
| 两次密码不一致 | 「两次输入的密码不一致」|
| 请求失败（网络）| 「网络错误，请稍后重试」|
"""

FLOW_SECTION = """
1. 切换至「注册」Tab
2. 输入手机号 + 密码（6-16 位）+ 确认密码
3. 校验通过后提交
4. 成功 → 提示「注册成功，请登录」→ 自动切换至登录 Tab 并填入手机号
"""


def test_form_section_builds_field_test_points():
    plan = build_test_point_plan("5. 表单校验规则（注册）", FORM_SECTION)
    l2 = {e.l2_node for e in plan}
    assert "手机号" in l2
    assert "密码（注册）" in l2 or "密码" in l2
    phone_points = {e.test_point for e in plan if e.l2_node == "手机号"}
    assert "正向" in phone_points
    assert any("长度" in p for p in phone_points)
    assert any("格式" in p or "号段" in p for p in phone_points)
    assert all(e.section == "5. 表单校验规则（注册）" for e in plan)


def test_exception_section_as_flow_test_points():
    plan = build_test_point_plan("6. 异常场景处理（注册相关）", EXCEPTION_SECTION)
    points = {e.test_point for e in plan}
    assert any("格式" in p or "手机号" in p for p in points)
    assert any("已注册" in p for p in points)
    assert any("网络" in p for p in points)
    # 流程/异常章：二级即测试点，l2_node 与 test_point 相同或 l2 为空用 test_point
    assert all(e.l2_node for e in plan)


def test_flow_section_has_positive_main_path():
    plan = build_test_point_plan("4. 注册流程", FLOW_SECTION)
    points = " ".join(e.test_point for e in plan)
    assert "正向" in points or "主流程" in points


def test_render_plan_lists_hierarchy():
    plan = build_test_point_plan("5. 表单校验规则（注册）", FORM_SECTION)
    text = render_test_point_plan(plan)
    assert "### 手机号" in text
    assert "正向" in text
    assert "每条清单最多 1 用例" in text


def test_rebuild_hierarchy_markdown_groups_by_field_and_point():
    section = "5. 表单校验规则（注册）"
    plan = build_test_point_plan(section, FORM_SECTION)
    flat = f"""
##### 用例ID：手机号合法_01
##### 功能点：{section}
##### 归类节点：手机号
##### 测试点：正向
##### 操作步骤：
1. 输入合法手机号

##### 用例ID：手机号过短_02
##### 功能点：{section}
##### 归类节点：手机号
##### 测试点：反向-长度边界
##### 操作步骤：
1. 输入过短手机号
"""
    out = rebuild_hierarchy_markdown(flat, {section: plan}, document_title="注册")
    assert "## 5. 表单校验规则（注册）" in out
    assert "### 手机号" in out
    assert "#### 正向" in out
    assert "#### 反向-长度边界" in out
    assert "未归类用例" not in out

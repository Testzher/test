"""Tests for Markdown → XMind Zen export."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.xmind_exporter import (
    count_case_ids,
    markdown_to_topic_tree,
    write_xmind_bytes,
)


SAMPLE_MD = """# 功能测试用例

## 4. 注册流程

#### 用例ID：游客完成注册_1
##### 优先级：P0
##### 功能点：4. 注册流程
##### 用例依赖：无
##### 前置条件：未登录
##### 操作步骤：
1. 打开注册页
2. 填写手机号与密码并提交
##### 预期结果：
1. 提示注册成功
2. 自动切换到登录 Tab

## 5. 表单校验规则（注册）

#### 用例ID：手机号格式校验_1
##### 优先级：P1
##### 功能点：5. 表单校验规则（注册）
##### 用例依赖：无
##### 前置条件：在注册 Tab
##### 操作步骤：
1. 输入非法手机号并提交
##### 预期结果：
1. 提示请输入正确的手机号码
"""


def test_markdown_to_topic_tree_hierarchy():
    tree = markdown_to_topic_tree(SAMPLE_MD, root_title="注册模块需求")
    assert tree["title"] == "注册模块需求"
    modules = tree["children"]
    assert [m["title"] for m in modules] == ["4. 注册流程", "5. 表单校验规则（注册）"]
    case = modules[0]["children"][0]
    assert case["title"] == "游客完成注册_1"
    field_titles = [c["title"] for c in case["children"]]
    assert any(t.startswith("优先级") for t in field_titles)
    assert any(t.startswith("前置条件") for t in field_titles)
    steps = next(c for c in case["children"] if c["title"] == "操作步骤")
    assert len(steps["children"]) == 2
    assert steps["children"][0]["title"].startswith("1.")


def test_write_xmind_bytes_roundtrip(tmp_path):
    data = write_xmind_bytes(SAMPLE_MD, root_title="注册模块需求")
    assert isinstance(data, (bytes, bytearray))
    assert len(data) > 100

    out = tmp_path / "cases.xmind"
    out.write_bytes(data)

    with zipfile.ZipFile(out, "r") as zf:
        names = zf.namelist()
        assert "content.json" in names
        content = json.loads(zf.read("content.json").decode("utf-8"))

    assert isinstance(content, list)
    root = content[0]["rootTopic"]
    assert root["title"] == "注册模块需求"
    assert len(root["children"]["attached"]) == 2

    from xmindparser import xmind_to_dict

    parsed = xmind_to_dict(str(out))
    assert parsed
    sheet = parsed[0]
    topic = sheet["topic"]
    assert topic["title"] == "注册模块需求"
    assert len(topic["topics"]) == 2


HIERARCHY_MD = """# 注册模块需求

## 5. 表单校验规则（注册）

### 手机号

#### 正向

##### 用例ID：手机号合法注册_01
##### 优先级：P0
##### 功能点：5. 表单校验规则（注册）
##### 用例依赖：无
##### 操作步骤：
1. 切换至注册 Tab
2. 输入合法手机号并提交
##### 预期结果：
1. 校验通过

#### 反向-长度边界

##### 用例ID：手机号长度不符_02
##### 优先级：P1
##### 功能点：5. 表单校验规则（注册）
##### 用例依赖：无
##### 操作步骤：
1. 输入非 11 位手机号并提交
##### 预期结果：
1. 提示请输入正确的手机号码

## 4. 注册流程

### 正向主流程

##### 用例ID：注册成功主流程_03
##### 优先级：P0
##### 功能点：4. 注册流程
##### 用例依赖：无
##### 操作步骤：
1. 完成注册提交
##### 预期结果：
1. 提示注册成功
"""


def test_markdown_to_topic_tree_field_testpoint_hierarchy():
    tree = markdown_to_topic_tree(HIERARCHY_MD, root_title="注册模块需求")
    modules = {m["title"]: m for m in tree["children"]}
    form = modules["5. 表单校验规则（注册）"]
    phone = next(c for c in form["children"] if c["title"] == "手机号")
    assert [c["title"] for c in phone["children"]] == ["正向", "反向-长度边界"]
    positive = phone["children"][0]
    assert positive["children"][0]["title"] == "手机号合法注册_01"
    flow = modules["4. 注册流程"]
    assert flow["children"][0]["title"] == "正向主流程"
    assert flow["children"][0]["children"][0]["title"] == "注册成功主流程_03"


def test_count_case_ids():
    assert count_case_ids(SAMPLE_MD) == 2
    assert count_case_ids("# 功能测试用例\n") == 0
    assert count_case_ids(HIERARCHY_MD) == 3


def test_empty_markdown_raises():
    import pytest

    with pytest.raises(ValueError, match="为空"):
        write_xmind_bytes("# 功能测试用例\n", root_title="空")

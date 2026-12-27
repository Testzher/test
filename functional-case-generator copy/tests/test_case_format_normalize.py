"""步骤分行编号与全局用例序号。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.case_format_normalize import (
    normalize_case_document,
    normalize_case_steps,
    renumber_case_ids_global,
)


def test_normalize_steps_split_inline_and_number():
    md = """##### 操作步骤：
切换至注册 Tab，输入手机号并提交
##### 预期结果：
页面提示错误；按钮保持可点
"""
    out = normalize_case_steps(md)
    assert "1. 切换至注册 Tab" in out or "1." in out
    step_lines = [
        ln.strip()
        for ln in out.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    # 操作步骤与预期结果区域内应有编号行
    assert any(ln.startswith("1.") for ln in out.splitlines())
    assert any(ln.startswith("2.") for ln in out.splitlines())


def test_renumber_case_ids_global_sequential():
    md = """#### 用例ID：注册成功反馈_23
##### 优先级：P0
#### 用例ID：手机号格式错误提示文案_09
##### 优先级：P1
#### 用例ID：密码为空提示文案_11
##### 优先级：P1
"""
    out, n = renumber_case_ids_global(md)
    assert n == 3
    assert "注册成功反馈_01" in out
    assert "手机号格式错误提示文案_02" in out
    assert "密码为空提示文案_03" in out
    assert "_23" not in out
    assert "_09" not in out


def test_normalize_case_document_combines():
    md = """#### 用例ID：样例_99
##### 操作步骤：
打开页面并填写
##### 预期结果：
成功
"""
    out = normalize_case_document(md)
    assert "样例_01" in out
    assert "1." in out

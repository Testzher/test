"""Tests for standalone H2 module extraction fallback."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.feature_module_extract import extract_standalone_h2_modules


REG_PRD = """# 新蜂商城 · 注册模块需求

## 1. 模块概述

### 1.1 目标

游客通过手机号完成账号注册。

### 1.2 相关用户角色

游客、注册会员。

### 1.3 用户故事

作为游客我想要快速完成注册。

## 2. 进入方式

- 顶部导航「免费注册」

## 3. 页面布局（登录/注册共用页）

独立页面，渐变色背景。

## 4. 注册流程

1. 切换至注册 Tab
2. 提交

## 5. 表单校验规则（注册）

| 字段 | 规则 |
|------|------|
| 手机号 | 11 位 |

## 6. 异常场景处理（注册相关）

手机号已注册提示。

## 7. 数据埋点（建议）

注册成功事件。
"""


def test_extract_h2_modules_skips_overview_and_tracking():
    titles = extract_standalone_h2_modules(
        REG_PRD,
        reference_keywords=[
            "概述",
            "目标",
            "用户故事",
            "相关用户角色",
            "进入方式",
            "数据埋点",
            "埋点",
        ],
    )
    assert "1. 模块概述" not in titles
    assert "7. 数据埋点（建议）" not in titles
    assert "4. 注册流程" in titles
    assert "5. 表单校验规则（注册）" in titles
    assert "6. 异常场景处理（注册相关）" in titles
    # 页面布局也是可测模块，应保留
    assert "3. 页面布局（登录/注册共用页）" in titles


def test_extract_h2_empty_when_no_h2():
    assert extract_standalone_h2_modules("### 3.1 首页\n内容") == []

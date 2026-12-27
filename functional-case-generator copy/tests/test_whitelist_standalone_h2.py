"""短模块 PRD（## N. 标题）白名单应覆盖可测模块，而非仅 ### 1.1 概述子标题。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.case_validation import (
    extract_prd_h3_whitelist,
    feature_point_hits_whitelist,
    validate_and_filter_merged_cases,
)


REG_PRD = """# 新蜂商城 · 注册模块需求

## 1. 模块概述

### 1.1 目标

游客注册。

## 4. 注册流程

1. 切换至注册 Tab

## 5. 表单校验规则（注册）

手机号必填。
"""


SAMPLE_CASES = """# 功能测试用例

## 4. 注册流程

#### 用例ID：游客完成注册_1
##### 优先级：P0
##### 功能点：4. 注册流程
##### 前置条件：未登录
##### 操作步骤：
1. 打开注册页并提交
##### 预期结果：
1. 提示注册成功

## 5. 表单校验规则（注册）

#### 用例ID：手机号格式校验_1
##### 优先级：P1
##### 功能点：5. 表单校验规则（注册）
##### 前置条件：在注册 Tab
##### 操作步骤：
1. 输入非法手机号
##### 预期结果：
1. 提示格式错误
"""


def test_whitelist_includes_standalone_h2_modules():
    wl = extract_prd_h3_whitelist(REG_PRD)
    assert "4. 注册流程" in wl
    assert "5. 表单校验规则（注册）" in wl
    assert feature_point_hits_whitelist("4. 注册流程", wl)
    assert feature_point_hits_whitelist("5. 表单校验规则（注册）", wl)


def test_validate_keeps_cases_for_standalone_h2_modules():
    feature_map = {
        "4. 注册流程": "切换至注册 Tab",
        "5. 表单校验规则（注册）": "手机号必填",
    }
    out, stats = validate_and_filter_merged_cases(
        SAMPLE_CASES,
        prd_content=REG_PRD,
        feature_desc_map=feature_map,
        whitelist_enabled=True,
        guard_enabled=False,
        domain_guard_enabled=False,
        semantic_reassign_enabled=False,
        scenario_coherence_enabled=False,
    )
    assert stats["removed_whitelist"] == 0
    assert stats["kept"] >= 2
    assert "游客完成注册_1" in out
    assert "手机号格式校验_1" in out

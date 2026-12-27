"""Tests for remove_duplicate_operation_steps (local_dedup)."""

from __future__ import annotations

import time

from src.utils.read_file import remove_duplicate_operation_steps


def test_dedup_case_id_line_does_not_hang():
    md = """#### 用例ID：test_001
##### 优先级：P0
##### 操作步骤
1. 点击首页
##### 预期结果
- 进入首页
"""
    start = time.time()
    out = remove_duplicate_operation_steps(md)
    assert time.time() - start < 2.0
    assert "test_001" in out
    assert out.count("点击首页") == 1


def test_dedup_skips_repeated_steps():
    md = """#### 用例ID：test_002
##### 操作步骤
1. 点击A
1. 点击A
2. 点击B
##### 预期结果
- ok
"""
    out = remove_duplicate_operation_steps(md)
    assert out.count("点击A") == 1
    assert "点击B" in out


def test_dedup_duplicate_operation_steps_header():
    md = """#### 用例ID：test_003
##### 操作步骤
1. 第一步
##### 操作步骤
2. 不应保留
##### 预期结果
- 成功
"""
    out = remove_duplicate_operation_steps(md)
    assert "不应保留" not in out
    assert "第一步" in out


def test_dedup_large_block_finishes_quickly():
    block = """#### 用例ID：bulk_001
##### 操作步骤
1. 点击登录
##### 预期结果
- 成功
"""
    md = "\n\n".join([block.replace("bulk_001", f"bulk_{i:03d}") for i in range(200)])
    start = time.time()
    out = remove_duplicate_operation_steps(md)
    assert time.time() - start < 5.0
    assert out.count("用例ID") == 200

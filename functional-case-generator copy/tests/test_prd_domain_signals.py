"""Tests for PRD-derived domain signals (product-agnostic)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.prd_testable_items import (
    build_prd_domain_signal_index,
    build_prd_exclusive_terms_index,
    extract_testable_items_from_module,
)


def test_extract_threshold_items():
    body = "列表角标超过 99 条显示「99+」；轮播 4 秒自动切换。"
    items = extract_testable_items_from_module("2.1 导航", body)
    titles = " ".join(i.title for i in items)
    assert "99" in titles or any("99" in (lit or "") for i in items for lit in i.literals)


def test_exclusive_terms_single_module():
    feature_map = {
        "3.1 模块A": "提示「仅模块A可见」",
        "3.2 模块B": "提示「模块B文案」",
    }
    exclusive = build_prd_exclusive_terms_index(feature_map)
    assert "3.1" in exclusive
    assert "仅模块A可见" in exclusive["3.1"]


def test_domain_signal_index_from_prd():
    feature_map = {
        "3.5 表单提交": "提交记录，实付金额，联系信息卡片。",
        "3.4 数据暂存": "全选，去提交，小计。",
    }
    index = build_prd_domain_signal_index(feature_map)
    assert "3.5" in index
    assert any("提交记录" in s for s in index["3.5"])

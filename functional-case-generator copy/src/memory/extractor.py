"""从 quality_report、用例 diff、人工采纳中提取记忆。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.memory.diff_utils import diff_case_documents, summarize_diffs_for_rules
from src.memory.store import MemoryStore, resolve_memory_dir
from src.utils.config import load_settings
from src.utils.requirement_structuring import split_case_blocks

_CASE_ID_RE = re.compile(
    r"(?:####|#####)\s*(?:用例ID|用例编号)[：:]\s*(.+)",
    re.IGNORECASE,
)
_STEPS_RE = re.compile(r"操作步骤[：:]\s*\n([\s\S]*?)(?=\n#{4,6}\s*预期结果|\Z)", re.MULTILINE)
_EXPECTED_RE = re.compile(r"预期结果[：:]\s*\n([\s\S]*?)(?=\n#{3,6}\s|\Z)", re.MULTILINE)
_FEATURE_POINT_RE = re.compile(r"功能点[：:]\s*(.+)", re.MULTILINE)


def _rule_id_from_text(prefix: str, text: str) -> str:
    h = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{h}"


def extract_from_quality_report(
    report: Dict[str, Any],
    *,
    store: MemoryStore,
    module_hint: str = "",
) -> int:
    """从 quality_report 写入 failure_cases / chain patterns。返回写入条数。"""
    count = 0
    lifecycle_v = int(report.get("lifecycle_order_violations", 0))
    if lifecycle_v > 0:
        store.upsert_failure_case(
            _rule_id_from_text("lifecycle", str(lifecycle_v)),
            context="生成质量报告",
            what_wrong=f"P0 用例生命周期顺序违规 {lifecycle_v} 处",
            why_wrong="删除类用例或步骤未置尾，或新建/编辑/查询顺序颠倒",
            how_fixed="同模块 P0 遵循：新建→编辑→查询→状态类→删除；删除步骤置末",
            linked_rule="lifecycle-default",
            module=module_hint,
            source=f"quality_report:{report.get('output_target', '')}",
        )
        store.upsert_chain_pattern(
            "lifecycle-violation-reminder",
            pattern_name="生命周期顺序（反例提醒）",
            description="quality_report 检测到 lifecycle_order_violations",
            steps=["新建", "编辑", "查询或搜索", "状态类操作", "删除"],
            module=module_hint,
            source=f"quality_report:{report.get('output_target', '')}",
        )
        count += 1

    cap_removed = int(report.get("removed_by_capability_guard", 0))
    if cap_removed > 0:
        store.upsert_failure_case(
            _rule_id_from_text("cap-guard", str(cap_removed)),
            context="capability_guard 剔除",
            what_wrong=f"{cap_removed} 条用例将分页/搜索/筛选等通用能力误标为独立业务功能点",
            how_fixed="能力点守卫过滤；功能点应写 PRD 业务模块标题",
            linked_rule="feature-point-prd-heading",
            module=module_hint,
            source=f"quality_report:{report.get('output_target', '')}",
        )
        count += 1

    domain_removed = int(report.get("removed_by_domain_guard", 0))
    if domain_removed > 0:
        store.upsert_failure_case(
            _rule_id_from_text("domain-guard", str(domain_removed)),
            context="domain_guard 剔除",
            what_wrong=f"{domain_removed} 条用例步骤/前置出现跨模块幻觉",
            how_fixed="前置与步骤仅写当前功能点所属 PRD 小节相关内容",
            module=module_hint,
            source=f"quality_report:{report.get('output_target', '')}",
        )
        count += 1

    hit_rate = float(report.get("feature_point_heading_hit_rate", 1.0))
    if hit_rate < 1.0:
        misses = int(report.get("feature_points_total", 0)) - int(report.get("feature_point_heading_hits", 0))
        store.upsert_failure_case(
            _rule_id_from_text("fp-hit", str(misses)),
            context="功能点白名单命中率不足",
            what_wrong=f"{misses} 条用例功能点未命中 PRD 标题白名单",
            how_fixed="##### 功能点 必须从 PRD 标题列表拷贝完整文本（含编号）",
            linked_rule="feature-point-prd-heading",
            module=module_hint,
            source=f"quality_report:{report.get('output_target', '')}",
        )
        count += 1

    return count


def extract_from_case_diff(
    baseline_md: str,
    adopted_md: str,
    *,
    store: MemoryStore,
    module_hint: str = "",
) -> int:
    """对比 baseline 与 adopted，写入 generation_patterns。"""
    diffs = diff_case_documents(baseline_md, adopted_md)
    rules = summarize_diffs_for_rules(diffs)
    count = 0
    for r in rules:
        store.upsert_generation_pattern(
            r["rule_id"],
            description=r.get("description", ""),
            correct_example=r.get("correct_example", ""),
            wrong_example=r.get("wrong_example", ""),
            note=r.get("note", ""),
            module=module_hint,
            source="case_diff",
        )
        count += 1
    return count


def extract_module_patterns_from_adopted(
    adopted_md: str,
    *,
    store: MemoryStore,
    module_filter: str = "",
    max_per_module: int = 3,
) -> int:
    """从采纳用例中提取 module_case_patterns。"""
    _, blocks = split_case_blocks(adopted_md)
    per_module: Dict[str, int] = {}
    count = 0
    for block in blocks:
        fp_m = _FEATURE_POINT_RE.search(block)
        module = fp_m.group(1).strip() if fp_m else ""
        if module_filter and not _module_matches_simple(module, module_filter):
            continue
        cid_m = _CASE_ID_RE.search(block)
        case_id = cid_m.group(1).strip() if cid_m else f"case-{count}"
        if per_module.get(module, 0) >= max_per_module:
            continue
        steps_m = _STEPS_RE.search(block)
        exp_m = _EXPECTED_RE.search(block)
        steps = (steps_m.group(1).strip()[:200] if steps_m else "")
        expected = (exp_m.group(1).strip()[:120] if exp_m else "")
        summary = steps.split("\n")[0][:100] if steps else case_id
        store.upsert_module_pattern(
            module or module_filter or "未知模块",
            case_id=case_id,
            summary=summary,
            steps_snippet=steps,
            expected_snippet=expected,
            source="adopted_ingest",
        )
        mod_key = module or module_filter or "未知模块"
        fb_id = _rule_id_from_text("caf-pos", f"{mod_key}::{case_id}")
        store.upsert_case_adoption_positive(
            fb_id,
            case_id=case_id,
            module=mod_key,
            reason="人工采纳",
            source_run="adopted_ingest",
        )
        per_module[module] = per_module.get(module, 0) + 1
        count += 1
    return count


def extract_rejected_cases_from_md(
    rejected_md: str,
    *,
    store: MemoryStore,
    module_filter: str = "",
    max_per_module: int = 10,
) -> int:
    """从驳回用例中提取负向采纳反馈与 failure_cases。"""
    _, blocks = split_case_blocks(rejected_md)
    per_module: Dict[str, int] = {}
    count = 0
    for block in blocks:
        fp_m = _FEATURE_POINT_RE.search(block)
        module = fp_m.group(1).strip() if fp_m else ""
        if module_filter and not _module_matches_simple(module, module_filter):
            continue
        cid_m = _CASE_ID_RE.search(block)
        case_id = cid_m.group(1).strip() if cid_m else f"rejected-{count}"
        mod_key = module or module_filter or "未知模块"
        if per_module.get(mod_key, 0) >= max_per_module:
            continue
        steps_m = _STEPS_RE.search(block)
        what_wrong = (steps_m.group(1).strip()[:200] if steps_m else case_id)
        fb_id = _rule_id_from_text("caf-neg", f"{mod_key}::{case_id}")
        store.upsert_case_adoption_negative(
            fb_id,
            case_id=case_id,
            module=mod_key,
            reason="人工驳回",
            what_wrong=what_wrong[:200],
            linked_rule="",
        )
        store.upsert_failure_case(
            fb_id,
            context="用例采纳负反馈",
            what_wrong=what_wrong[:200],
            how_fixed="参考 PRD 与 P0 规范重写该场景",
            module=mod_key,
            source="case_reject",
        )
        per_module[mod_key] = per_module.get(mod_key, 0) + 1
        count += 1
    return count


def record_kb_feedback(
    kb_feedback: Dict[str, Any],
    *,
    store: MemoryStore,
) -> Dict[str, int]:
    """从 kb_feedback.json 写入 kb_adoption_feedback。"""
    stats = {"kb_positive": 0, "kb_negative": 0}
    for i, item in enumerate(kb_feedback.get("positive") or []):
        if not isinstance(item, dict):
            continue
        cat = str(item.get("category", ""))
        q = str(item.get("query", ""))
        src = str(item.get("kb_source", ""))
        fid = item.get("feedback_id") or _rule_id_from_text("kbf-pos", f"{cat}::{q}::{src}::{i}")
        store.upsert_kb_adoption_positive(
            fid,
            category=cat,
            query=q,
            kb_source=src,
            snippet_preview=str(item.get("snippet_preview", "")),
            reason=str(item.get("reason", "")),
        )
        stats["kb_positive"] += 1
    for i, item in enumerate(kb_feedback.get("negative") or []):
        if not isinstance(item, dict):
            continue
        cat = str(item.get("category", ""))
        q = str(item.get("query", ""))
        src = str(item.get("kb_source", ""))
        fid = item.get("feedback_id") or _rule_id_from_text("kbf-neg", f"{cat}::{q}::{src}::{i}")
        store.upsert_kb_adoption_negative(
            fid,
            category=cat,
            query=q,
            kb_source=src,
            what_wrong=str(item.get("what_wrong", "")),
            how_avoid=str(item.get("how_avoid", "")),
            suppress=bool(item.get("suppress", False)),
        )
        stats["kb_negative"] += 1
    return stats


def _module_matches_simple(a: str, b: str) -> bool:
    a, b = a.strip().lower(), b.strip().lower()
    return a == b or a.startswith(b) or b.startswith(a)


def run_auto_extract_after_generation(
    *,
    quality_report: Dict[str, Any],
    baseline_md: str = "",
    adopted_md: str = "",
    project_root: Optional[Path] = None,
) -> Dict[str, int]:
    """
    生成流程末尾调用：根据配置自动提取记忆。
    返回各来源写入条数统计。
    """
    cfg = load_settings().get("memory", {}) or {}
    if not cfg.get("enabled", True) or not cfg.get("auto_extract_after_run", True):
        return {"skipped": 1}

    store = MemoryStore(resolve_memory_dir(project_root, cfg.get("memory_dir", "memory")))
    stats = {"quality_report": 0, "case_diff": 0, "module_patterns": 0}

    stats["quality_report"] = extract_from_quality_report(quality_report, store=store)

    if baseline_md and adopted_md and baseline_md != adopted_md:
        stats["case_diff"] = extract_from_case_diff(baseline_md, adopted_md, store=store)

    return stats


def ingest_feedback(
    *,
    adopted_path: Optional[str] = None,
    baseline_path: Optional[str] = None,
    quality_report_path: Optional[str] = None,
    rejected_path: Optional[str] = None,
    kb_feedback_path: Optional[str] = None,
    module: str = "",
    project_root: Optional[Path] = None,
) -> Dict[str, int]:
    """人工摄取 CLI 入口。"""
    cfg = load_settings().get("memory", {}) or {}
    store = MemoryStore(resolve_memory_dir(project_root, cfg.get("memory_dir", "memory")))
    stats: Dict[str, int] = {
        "quality_report": 0,
        "case_diff": 0,
        "module_patterns": 0,
        "case_adoption_positive": 0,
        "case_adoption_negative": 0,
        "kb_positive": 0,
        "kb_negative": 0,
    }

    if quality_report_path:
        with open(quality_report_path, encoding="utf-8") as f:
            report = json.load(f)
        stats["quality_report"] = extract_from_quality_report(
            report, store=store, module_hint=module
        )

    adopted_md = ""
    baseline_md = ""
    if adopted_path:
        adopted_md = Path(adopted_path).read_text(encoding="utf-8")
    if baseline_path:
        baseline_md = Path(baseline_path).read_text(encoding="utf-8")

    if baseline_md and adopted_md:
        stats["case_diff"] = extract_from_case_diff(
            baseline_md, adopted_md, store=store, module_hint=module
        )

    if adopted_md:
        stats["module_patterns"] = extract_module_patterns_from_adopted(
            adopted_md, store=store, module_filter=module
        )
        stats["case_adoption_positive"] = stats["module_patterns"]

    if rejected_path:
        rejected_md = Path(rejected_path).read_text(encoding="utf-8")
        stats["case_adoption_negative"] = extract_rejected_cases_from_md(
            rejected_md, store=store, module_filter=module
        )

    if kb_feedback_path:
        with open(kb_feedback_path, encoding="utf-8") as f:
            kb_data = json.load(f)
        kb_stats = record_kb_feedback(kb_data, store=store)
        stats["kb_positive"] = kb_stats["kb_positive"]
        stats["kb_negative"] = kb_stats["kb_negative"]

    return stats

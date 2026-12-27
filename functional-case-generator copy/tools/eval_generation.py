"""
Evaluate generated functional test cases against PRD changes.

Features:
- Extract feature titles from latest PRD and (optionally) previous PRD.
- Parse generated markdown test cases and map them back to features.
- Compute coverage, precision, added/modified handling, conflict-mislead, duplicate, adoption (optional).
- Emit markdown (always) and lightweight HTML (optional) reports.

Usage:
python tools/eval_generation.py \
  --latest-prd tests/temp_requirements_XXXX.md \
  --generated tests/测试用例_xxx.md \
  [--prev-prd tests/prev.md] \
  [--adoption-csv output/adoption.csv] \
  [--html]
"""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import os
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# 不再使用 DocumentAnalyzer，直接解析 Markdown 标题

import sys
import os

# 添加项目根目录到 Python 路径
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.insert(0, parent_dir)


# 不再使用 DocumentAnalyzer，直接解析 Markdown 标题


# ---------- IO helpers ----------
def read_text(path) -> str:
    # 支持Path对象或字符串路径
    path_str = str(path) if isinstance(path, Path) else path
    with open(path_str, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, content: str) -> None:
    # 支持Path对象或字符串路径
    path_str = str(path) if isinstance(path, Path) else path
    path_obj = Path(path_str)
    path_obj.parent.mkdir(parents=True, exist_ok=True)
    with open(path_str, "w", encoding="utf-8") as f:
        f.write(content)


# ---------- PRD feature extraction ----------
def extract_feature_titles(md_content: str) -> List[str]:
    """
    从 PRD Markdown 提取业务模块标题（### X.Y …），过滤引言/附录等非测试章节。
    """
    skip_re = re.compile(
        r"目录|引言|概述|附录|决策|修订|全局说明|功能模块详解|文档信息|名词解释|用户角色",
        re.I,
    )
    titles: List[str] = []
    seen: set = set()
    for line in md_content.splitlines():
        m = re.match(r"^###\s+(\d+\.\d+(?:\.\d+)?\s+.+)$", line.strip())
        if not m:
            continue
        title = m.group(1).strip()
        if skip_re.search(title):
            continue
        if title not in seen:
            seen.add(title)
            titles.append(title)
    return titles


def build_section_map(md_content: str) -> Dict[str, str]:
    """
    Roughly map headings (##/###) to their following content.
    """
    lines = md_content.splitlines()
    current = None
    buf: Dict[str, List[str]] = collections.defaultdict(list)
    for line in lines:
        if re.match(r"^##\s+", line) or re.match(r"^###\s+", line):
            current = line.strip("# ").strip()
            continue
        if current:
            buf[current].append(line)
    return {k: "\n".join(v).strip() for k, v in buf.items()}


def detect_added_modified(
    latest_titles: Sequence[str],
    prev_titles: Sequence[str],
    prev_sections: Dict[str, str],
    latest_sections: Dict[str, str],
    similarity_threshold: float = 0.85,
) -> Tuple[set, set]:
    """
    Return (added, modified) title sets.
    Modified means same title exists but section text changed beyond threshold.
    
    优化：使用归一化后的标题（去掉编号）进行匹配，避免因编号变化误判为新增。
    例如：3.2 用户中心 和 3.8 用户中心 会被识别为同一功能点的修改。
    """
    # 构建归一化标题到原始标题的映射
    latest_norm_map = {_normalize(t): t for t in latest_titles}
    prev_norm_map = {_normalize(t): t for t in prev_titles}
    
    latest_norm_set = set(latest_norm_map.keys())
    prev_norm_set = set(prev_norm_map.keys())
    
    # 基于归一化标题判断新增和修改
    added_norm = latest_norm_set - prev_norm_set
    common_norm = latest_norm_set & prev_norm_set
    
    # 新增功能点：归一化后不存在于上一版的
    added = {latest_norm_map[norm] for norm in added_norm}
    
    # 修改功能点：归一化后存在，但内容发生变化
    modified = set()
    for norm_title in common_norm:
        latest_title = latest_norm_map[norm_title]
        prev_title = prev_norm_map[norm_title]
        latest_text = latest_sections.get(latest_title, "").strip()
        prev_text = prev_sections.get(prev_title, "").strip()
        
        # 如果标题编号不同（如 3.2 vs 3.8），即使内容相似，也认为是修改
        # 因为编号变化通常意味着版本更新，即使内容只有细微变化
        if latest_title != prev_title:
            modified.add(latest_title)
            continue
        
        # 如果标题相同，检查内容相似度
        if not latest_text or not prev_text:
            continue
        
        score = SequenceMatcher(None, latest_text, prev_text).ratio()
        if score < similarity_threshold:
            modified.add(latest_title)
    
    return added, modified


# ---------- Generated cases parsing ----------
Case = Dict[str, str]


def extract_priority(case: Case) -> str:
    """从用例中提取优先级（P0/P1/P2）"""
    raw_text = "\n".join(case.get("raw", []))
    priority_match = re.search(r'优先级[：:]\s*(P[012])', raw_text)
    return priority_match.group(1) if priority_match else "未知"


def parse_cases(md_content: str) -> List[Case]:
    """
    Parse generated markdown cases by headings and explicit fields.
    Assumes structure:
    # 模块
    ## 功能
    ### 子功能
    #### 用例ID：...
    ##### 功能点：<PRD功能点标题>  (优先使用此字段进行匹配)
    ##### 优先级：...
    """
    lines = md_content.splitlines()
    module = feature = sub = ""
    cases: List[Case] = []
    current: Case = {}

    def flush():
        nonlocal current
        if current:
            cases.append(current)
        current = {}

    for line in lines:
        if line.startswith("# "):
            module = line[2:].strip()
        elif line.startswith("## "):
            feature = line[3:].strip()
        elif line.startswith("### "):
            sub = line[4:].strip()
        elif (line.startswith("#### ") or line.startswith("##### ")) and "用例ID" in line:
            flush()
            # 提取用例ID，支持中英文冒号
            cid = line.split("：", 1)[-1].split(":", 1)[-1].strip()
            # 移除用例ID末尾的[new]/[mod]标注
            cid = re.sub(r'\[(new|mod)\]$', '', cid).strip()
            current = {
                "case_id": cid,
                "module": module,
                "feature": feature or sub,
                "sub": sub,
                "feature_point": "",  # 功能点标识行，优先使用
                "raw": [],
            }
        elif (line.startswith("##### ") or line.startswith("###### ")) and "功能点" in line:
            # 解析功能点标识行：##### 功能点：3.2 用户中心
            if current:
                fp_match = re.search(r'功能点[：:]\s*(.+)', line)
                if fp_match:
                    current["feature_point"] = fp_match.group(1).strip()
        else:
            if current:
                current["raw"].append(line)

    flush()
    for c in cases:
        c["text"] = "\n".join(c.get("raw", []))
        c["priority"] = extract_priority(c)
    return cases


# ---------- Mapping & metrics ----------
_PUNCT_PATTERN = re.compile(r"[`~!@#$%^&*()_\-+=\[\]{}\\|;:'\",.<>/?·~！@#￥%……&*（）——\-+=【】、；：''""，。《》？\\s]")

# 同义词映射表：用例中的标识 -> PRD 中的关键词（可按业务域扩展）
_SYNONYM_MAP: dict[str, str] = {}


def _expand_synonyms(text: str) -> List[str]:
    """
    扩展同义词，返回原始文本和可能的同义词列表。
    """
    candidates = [text]
    # 检查是否包含同义词映射中的关键词
    for key, synonym in _SYNONYM_MAP.items():
        if key in text:
            # 替换关键词为同义词
            expanded = text.replace(key, synonym)
            candidates.append(expanded)
            # 也添加同义词本身
            candidates.append(synonym)
    return candidates


def _normalize(text: str) -> str:
    """Lowercase + strip digits/leading dots/punctuation for fuzzy match."""
    t = (text or "").strip()
    # 去掉开头的数字与点号，例如 "3.1 用户管理" -> "用户管理"
    t = re.sub(r"^[\d\.\s]+", "", t)
    # 全部小写，去掉常见标点和空白
    t = _PUNCT_PATTERN.sub("", t.lower())
    return t


def best_match_feature(case_feature: str, feature_titles: Sequence[str], extra_candidates: Sequence[str] = ()) -> Optional[str]:
    """
    Fuzzy match case feature/module/sub to PRD feature titles.
    - Normalizes both sides (remove numbering/punct/space, lowercase)
    - Tries direct and combined candidates
    - Supports synonym expansion
    - Uses lower threshold (0.3) for better matching
    """
    if not feature_titles:
        return None

    # 扩展同义词候选
    synonym_candidates = _expand_synonyms(case_feature)
    candidates = synonym_candidates + list(extra_candidates)
    
    # 去重保持顺序
    seen = set()
    norm_candidates = []
    for c in candidates:
        nc = _normalize(c)
        if nc and nc not in seen:
            seen.add(nc)
            norm_candidates.append((c, nc))

    norm_titles = [(_normalize(ft), ft) for ft in feature_titles]

    best = None
    best_score = 0.0
    for raw_c, nc in norm_candidates:
        for nt, raw_title in norm_titles:
            if not nc or not nt:
                continue
            score = SequenceMatcher(None, nc, nt).ratio()
            if score > best_score:
                best_score = score
                best = raw_title
    
    # 降低阈值从0.5到0.3，提高匹配成功率
    return best if best_score >= 0.3 else None


def compute_metrics(
    latest_titles: Sequence[str],
    added: set,
    modified: set,
    cases: List[Case],
    latest_sections: Dict[str, str],
    prev_sections: Dict[str, str],
    adoption_map: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    covered_features: set = set()
    mapped_cases = 0
    misled_conflicts = 0
    modified_checked = 0
    modified_use_latest = 0
    
    # 新增：功能点用例分布统计
    feature_case_distribution: Dict[str, Dict[str, object]] = {}
    for title in latest_titles:
        feature_case_distribution[title] = {
            "count": 0,
            "case_ids": [],
            "priorities": {"P0": 0, "P1": 0, "P2": 0, "未知": 0}
        }
    
    # 新增：用例优先级分布统计
    priority_distribution = {"P0": 0, "P1": 0, "P2": 0, "未知": 0}
    
    # 新增：功能点标识行验证
    feature_point_warnings = []
    case_to_feature_map: Dict[str, str] = {}  # 用例ID到功能点的映射

    for c in cases:
        # 优先使用功能点标识行进行精确匹配
        feature_point = c.get("feature_point", "").strip()
        module = c.get("module", "")
        feature = c.get("feature", "")
        sub = c.get("sub", "")
        
        ft = None
        # 如果用例中有功能点标识行，优先使用它进行精确匹配
        if feature_point:
            # 先尝试精确匹配（包括编号）
            for title in latest_titles:
                if feature_point == title or feature_point in title or title in feature_point:
                    ft = title
                    break
            # 如果精确匹配失败，使用归一化后的文本匹配（去掉编号后匹配）
            if not ft:
                ft = best_match_feature(
                    case_feature=feature_point,
                    feature_titles=latest_titles,
                    extra_candidates=[],
                )
        
        # 如果功能点标识行匹配失败，回退到原有的模块/功能/子功能匹配
        if not ft:
            ft = best_match_feature(
                case_feature=feature or sub or module,
                feature_titles=latest_titles,
                extra_candidates=[
                    f"{module}{feature}",
                    f"{module}{sub}",
                    f"{feature}{sub}",
                    module,
                    feature,
                    sub,
                ],
            )
        
        if not ft:
            # 调试（可选）
            # print(f"⚠️ 用例未匹配: case_id={c.get('case_id')}, feature_point={feature_point}, module={module}, feature={feature}")
            continue
        
        mapped_cases += 1
        covered_features.add(ft)
        case_id = c.get("case_id", "")
        
        # 统计功能点用例分布
        if ft in feature_case_distribution:
            feature_case_distribution[ft]["count"] += 1
            feature_case_distribution[ft]["case_ids"].append(case_id)
            priority = c.get("priority", "未知")
            feature_case_distribution[ft]["priorities"][priority] = feature_case_distribution[ft]["priorities"].get(priority, 0) + 1
        
        # 统计用例优先级分布
        priority = c.get("priority", "未知")
        priority_distribution[priority] = priority_distribution.get(priority, 0) + 1
        
        # 记录用例到功能点的映射
        case_to_feature_map[case_id] = ft
        
        # 验证功能点标识行
        # 注意：由于匹配逻辑已经使用归一化后的标题进行匹配（忽略序号），
        # 如果匹配成功（ft不为空），说明标题内容匹配，不需要再检查编号是否一致
        # 只有当功能点标识行缺失时才报警告
        if not feature_point:
            feature_point_warnings.append(f"用例「{case_id}」缺少功能点标识行")
        
        # 调试（可选）
        # if feature_point:
        #     print(f"✅ 功能点标识匹配: {feature_point} -> {ft}")
        if ft in modified:
            modified_checked += 1
            latest_txt = latest_sections.get(ft, "")
            prev_txt = prev_sections.get(ft, "")
            case_txt = c.get("text", "")
            score_latest = SequenceMatcher(None, case_txt, latest_txt).ratio() if latest_txt else 0
            score_prev = SequenceMatcher(None, case_txt, prev_txt).ratio() if prev_txt else 0
            if score_latest >= score_prev:
                modified_use_latest += 1
            else:
                misled_conflicts += 1

    coverage_recall = len(covered_features) / len(latest_titles) if latest_titles else 0
    precision = mapped_cases / len(cases) if cases else 0
    added_recall = len(covered_features & added) / len(added) if added else None
    modified_update_rate = modified_use_latest / modified_checked if modified_checked else None
    conflict_mislead_rate = misled_conflicts / modified_checked if modified_checked else None

    dup_ratio = duplicate_ratio(cases)

    # 采纳与人效相关指标
    adoption_rate = None
    high_quality_adopt_rate = None
    discard_rate = None
    avg_review_seconds = None
    total_review_hours = None

    if adoption_map:
        total_cases = len(cases)
        adopted_cnt = 0
        high_quality_cnt = 0
        discard_cnt = 0
        review_seconds_sum = 0.0
        review_seconds_cnt = 0

        for c in cases:
            cid = c.get("case_id", "")
            if not cid:
                continue
            info = adoption_map.get(cid)
            if info is None:
                continue

            # 兼容旧版：值为 int(0/1)
            if isinstance(info, dict):
                adopted_flag = info.get("adopted", 0)
                try:
                    adopted_flag = int(adopted_flag)
                except (TypeError, ValueError):
                    adopted_flag = 0

                level = info.get("adopt_level")
                try:
                    level_int = int(level) if level not in (None, "") else None
                except (TypeError, ValueError):
                    level_int = None

                review_seconds = info.get("review_seconds")
                try:
                    review_seconds_val = float(review_seconds) if review_seconds not in (None, "") else None
                except (TypeError, ValueError):
                    review_seconds_val = None
            else:
                # 仅有采纳标记
                try:
                    adopted_flag = int(info)
                except (TypeError, ValueError):
                    adopted_flag = 0
                level_int = None
                review_seconds_val = None

            adopted_cnt += 1 if adopted_flag else 0

            if level_int is not None:
                if level_int >= 2:
                    high_quality_cnt += 1
                if level_int == 0:
                    discard_cnt += 1

            if review_seconds_val is not None and review_seconds_val >= 0:
                review_seconds_sum += review_seconds_val
                review_seconds_cnt += 1

        if total_cases:
            adoption_rate = adopted_cnt / total_cases
            high_quality_adopt_rate = high_quality_cnt / total_cases if high_quality_cnt else 0.0
            discard_rate = discard_cnt / total_cases if discard_cnt else 0.0
        if review_seconds_cnt:
            avg_review_seconds = review_seconds_sum / review_seconds_cnt
            total_review_hours = review_seconds_sum / 3600.0

    return {
        "total_cases": len(cases),
        "mapped_cases": mapped_cases,
        "features_total": len(latest_titles),
        "features_covered": len(covered_features),
        "covered_features": covered_features,
        "coverage_recall": round(coverage_recall, 4),
        "precision": round(precision, 4),
        "added_recall": round(added_recall, 4) if added_recall is not None else None,
        "modified_update_rate": round(modified_update_rate, 4) if modified_update_rate is not None else None,
        "conflict_mislead_rate": round(conflict_mislead_rate, 4) if conflict_mislead_rate is not None else None,
        "duplicate_ratio": round(dup_ratio, 4),
        "adoption_rate": round(adoption_rate, 4) if adoption_rate is not None else None,
        "high_quality_adopt_rate": round(high_quality_adopt_rate, 4) if high_quality_adopt_rate is not None else None,
        "discard_rate": round(discard_rate, 4) if discard_rate is not None else None,
        "avg_review_seconds": round(avg_review_seconds, 2) if avg_review_seconds is not None else None,
        "total_review_hours": round(total_review_hours, 2) if total_review_hours is not None else None,
        "added_count": len(added),
        "modified_count": len(modified),
        # 新增统计信息
        "feature_case_distribution": feature_case_distribution,
        "priority_distribution": priority_distribution,
        "feature_point_warnings": feature_point_warnings,
        "case_to_feature_map": case_to_feature_map,
    }


def duplicate_ratio(cases: List[Case]) -> float:
    seen = set()
    dup = 0
    for c in cases:
        key = (c.get("case_id", ""), c.get("feature", ""))
        if key in seen:
            dup += 1
        else:
            seen.add(key)
    return dup / len(cases) if cases else 0.0


def load_adoption_csv(path) -> Optional[Dict[str, int]]:
    if not path:
        return None
    import csv
    import io

    path_str = str(path) if isinstance(path, Path) else path

    # 兼容不同编码的 CSV（优先 UTF-8，其次 GBK / GB18030）
    text = None
    for enc in ("utf-8-sig", "gbk", "gb18030"):
        try:
            with open(path_str, "r", encoding=enc) as f:
                text = f.read()
            break
        except UnicodeDecodeError:
            continue

    # 如果以上编码都失败，最后退化为忽略非法字节，尽量不让评估中断
    if text is None:
        with open(path_str, "r", errors="ignore") as f:
            text = f.read()

    reader = csv.DictReader(io.StringIO(text))
    result = {}
    for row in reader:
        cid = (row.get("case_id") or row.get("id") or "").strip()
        if not cid:
            continue

        # 基础采纳标记（兼容旧字段）
        adopted_raw = row.get("adopted") or row.get("accept") or row.get("采纳")
        adopted_flag = 1 if str(adopted_raw).strip() in {"1", "true", "yes", "Y", "是"} else 0

        # 新增：多级采纳等级（0/1/2/3）
        adopt_level_raw = (
            row.get("adopt_level")
            or row.get("adoptLevel")
            or row.get("采纳等级")
        )
        try:
            adopt_level = int(adopt_level_raw) if adopt_level_raw not in (None, "") else None
        except (TypeError, ValueError):
            adopt_level = None

        # 新增：评审耗时（秒）
        review_seconds_raw = (
            row.get("review_seconds")
            or row.get("review_time")
            or row.get("review_secs")
            or row.get("评审秒数")
        )
        try:
            review_seconds = float(review_seconds_raw) if review_seconds_raw not in (None, "") else None
        except (TypeError, ValueError):
            review_seconds = None

        result[cid] = {
            "adopted": adopted_flag,
            "adopt_level": adopt_level,
            "review_seconds": review_seconds,
        }
    return result


# ---------- Reporting ----------
def fmt_pct(x: Optional[float]) -> str:
    return "-" if x is None else f"{x*100:.1f}%"


def build_markdown_report(
    metrics: Dict[str, object],
    added: set,
    modified: set,
    missing_features: set,
    baseline_hours: Optional[float] = None,
) -> str:
    lines = []
    lines.append("# 生成效果评估报告")
    lines.append("")
    
    # 有效性评估标准（期望值）
    EXPECTED_THRESHOLDS = {
        "coverage_recall": 0.90,  # 功能点覆盖率 ≥ 90%
        "added_recall": 0.90,      # 新增功能点召回率 ≥ 90%
        "high_quality_adopt_rate": 0.75,  # 高质量采纳率 ≥ 75%
        "discard_rate": 0.10,      # 弃用率 ≤ 10%
        "efficiency_multiplier": 1.5,  # 人效提升倍数 ≥ 1.5
    }
    
    # 计算人效提升倍数
    total_review_hours = metrics.get("total_review_hours")
    efficiency_multiplier = None
    if baseline_hours is not None and total_review_hours is not None and total_review_hours > 0:
        efficiency_multiplier = baseline_hours / total_review_hours
    
    # 有效性评估
    def check_threshold(key: str, value: Optional[float], threshold: float, is_lower_bound: bool = True) -> Tuple[bool, str]:
        """检查指标是否达到期望值，返回 (是否达标, 状态标记)"""
        if value is None:
            return False, "❓ 数据缺失"
        if is_lower_bound:
            passed = value >= threshold
        else:
            passed = value <= threshold
        return passed, "✅ 达标" if passed else "❌ 未达标"
    
    coverage_passed, coverage_status = check_threshold("coverage_recall", metrics.get("coverage_recall"), EXPECTED_THRESHOLDS["coverage_recall"])
    added_recall_passed, added_recall_status = check_threshold("added_recall", metrics.get("added_recall"), EXPECTED_THRESHOLDS["added_recall"])
    hq_adopt_passed, hq_adopt_status = check_threshold("high_quality_adopt_rate", metrics.get("high_quality_adopt_rate"), EXPECTED_THRESHOLDS["high_quality_adopt_rate"])
    discard_passed, discard_status = check_threshold("discard_rate", metrics.get("discard_rate"), EXPECTED_THRESHOLDS["discard_rate"], is_lower_bound=False)
    efficiency_passed, efficiency_status = check_threshold("efficiency_multiplier", efficiency_multiplier, EXPECTED_THRESHOLDS["efficiency_multiplier"])
    
    # 有效性评估板块（放在最前面，突出显示）
    lines.append("## 📊 有效性评估")
    lines.append("")
    lines.append("| 指标 | 实际值 | 期望值 | 状态 |")
    lines.append("| --- | --- | --- | --- |")
    
    coverage_val = metrics.get("coverage_recall")
    if coverage_val is not None:
        lines.append(f"| 功能点覆盖率 | {fmt_pct(coverage_val)} ({metrics['features_covered']}/{metrics['features_total']}) | ≥ 90% | {coverage_status} |")
    else:
        lines.append(f"| 功能点覆盖率 | - | ≥ 90% | {coverage_status} |")
    
    added_recall_val = metrics.get("added_recall")
    if added_recall_val is not None:
        added_covered_count = len(metrics["covered_features"] & added)
        lines.append(f"| 新增功能点召回率 | {fmt_pct(added_recall_val)} ({added_covered_count}/{len(added)}) | ≥ 90% | {added_recall_status} |")
    else:
        lines.append(f"| 新增功能点召回率 | - | ≥ 90% | {added_recall_status} |")
    
    hq_adopt_val = metrics.get("high_quality_adopt_rate")
    if hq_adopt_val is not None:
        hq_count = int(metrics.get("total_cases", 0) * hq_adopt_val) if metrics.get("total_cases") else 0
        lines.append(f"| 高质量采纳率（采纳等级≥2） | {fmt_pct(hq_adopt_val)} ({hq_count}/{metrics.get('total_cases', 0)}) | ≥ 75% | {hq_adopt_status} |")
    else:
        lines.append(f"| 高质量采纳率（采纳等级≥2） | - | ≥ 75% | {hq_adopt_status} |")
    
    discard_val = metrics.get("discard_rate")
    if discard_val is not None:
        discard_count = int(metrics.get("total_cases", 0) * discard_val) if metrics.get("total_cases") else 0
        lines.append(f"| 弃用率（采纳等级=0） | {fmt_pct(discard_val)} ({discard_count}/{metrics.get('total_cases', 0)}) | ≤ 10% | {discard_status} |")
    else:
        lines.append(f"| 弃用率（采纳等级=0） | - | ≤ 10% | {discard_status} |")
    
    if efficiency_multiplier is not None:
        lines.append(f"| 人效提升倍数 | {efficiency_multiplier:.2f}x | ≥ 1.5x | {efficiency_status} |")
    else:
        lines.append(f"| 人效提升倍数 | - (需提供基准人时) | ≥ 1.5x | ❓ 未计算 |")
    
    lines.append("")
    
    # 核心指标（带绝对数值）
    lines.append("## 核心指标")
    lines.append("| 指标 | 值 | 绝对数值 |")
    lines.append("| --- | --- | --- |")
    lines.append(f"| 功能点覆盖率 | {fmt_pct(metrics['coverage_recall'])} | {metrics['features_covered']}/{metrics['features_total']} |")
    lines.append(f"| 用例映射精准率 | {fmt_pct(metrics['precision'])} | {metrics['mapped_cases']}/{metrics['total_cases']} |")
    
    added_recall_val = metrics.get("added_recall")
    if added_recall_val is not None:
        added_covered_count = len(metrics["covered_features"] & added)
        lines.append(f"| 新增功能点召回率 | {fmt_pct(added_recall_val)} | {added_covered_count}/{len(added)} |")
    else:
        lines.append(f"| 新增功能点召回率 | - | - |")
    
    lines.append(f"| 修改功能点使用最新率 | {fmt_pct(metrics['modified_update_rate'])} | - |")
    lines.append(f"| 修改功能点历史误导率 | {fmt_pct(metrics['conflict_mislead_rate'])} | - |")
    lines.append(f"| 重复用例比例 | {fmt_pct(metrics['duplicate_ratio'])} | - |")
    
    adoption_rate_val = metrics.get("adoption_rate")
    if adoption_rate_val is not None:
        adopted_count = int(metrics.get("total_cases", 0) * adoption_rate_val) if metrics.get("total_cases") else 0
        lines.append(f"| 采纳率 | {fmt_pct(adoption_rate_val)} | {adopted_count}/{metrics.get('total_cases', 0)} |")
    else:
        lines.append(f"| 采纳率 | - | - |")
    lines.append("")

    # 人效指标板块（带绝对数值）
    lines.append("## 人效指标")
    lines.append("| 指标 | 值 | 绝对数值 |")
    lines.append("| --- | --- | --- |")
    
    hq_adopt_val = metrics.get("high_quality_adopt_rate")
    if hq_adopt_val is not None:
        hq_count = int(metrics.get("total_cases", 0) * hq_adopt_val) if metrics.get("total_cases") else 0
        lines.append(f"| 高质量采纳率（采纳等级≥2） | {fmt_pct(hq_adopt_val)} | {hq_count}/{metrics.get('total_cases', 0)} |")
    else:
        lines.append(f"| 高质量采纳率（采纳等级≥2） | - | - |")
    
    discard_val = metrics.get("discard_rate")
    if discard_val is not None:
        discard_count = int(metrics.get("total_cases", 0) * discard_val) if metrics.get("total_cases") else 0
        lines.append(f"| 弃用率（采纳等级=0） | {fmt_pct(discard_val)} | {discard_count}/{metrics.get('total_cases', 0)} |")
    else:
        lines.append(f"| 弃用率（采纳等级=0） | - | - |")

    avg_review_seconds = metrics.get("avg_review_seconds")
    total_review_hours = metrics.get("total_review_hours")
    lines.append(f"| 平均单用例评审耗时（秒） | {'-' if avg_review_seconds is None else f'{avg_review_seconds:.1f}'} | - |")
    lines.append(f"| 总评审耗时（小时） | {'-' if total_review_hours is None else f'{total_review_hours:.2f}'} | - |")
    
    if efficiency_multiplier is not None:
        lines.append(f"| 人效提升倍数 | {efficiency_multiplier:.2f}x | 基准人时: {baseline_hours:.2f}h / 智能体方案: {total_review_hours:.2f}h |")
    elif baseline_hours is None:
        lines.append(f"| 人效提升倍数 | - | 提示: 使用 --baseline-hours 参数提供基准人时可计算提升倍数 |")
    else:
        lines.append(f"| 人效提升倍数 | - | 总评审耗时数据缺失 |")
    lines.append("")
    lines.append("## 数量概览")
    lines.append(f"- 总用例数：{metrics['total_cases']}")
    lines.append(f"- 成功映射用例数：{metrics['mapped_cases']}")
    lines.append(f"- 功能点总数：{metrics['features_total']}")
    lines.append(f"- 覆盖功能点数：{metrics['features_covered']}")
    lines.append(f"- 新增功能点数：{metrics['added_count']}")
    lines.append(f"- 修改功能点数：{metrics['modified_count']}")
    lines.append("")
    
    # 新增：用例优先级分布
    priority_dist = metrics.get("priority_distribution", {})
    if priority_dist:
        lines.append("## 用例优先级分布")
        lines.append("| 优先级 | 用例数量 |")
        lines.append("| --- | --- |")
        for priority in ["P0", "P1", "P2", "未知"]:
            count = priority_dist.get(priority, 0)
            if count > 0:
                lines.append(f"| {priority} | {count} |")
        lines.append("")
    
    # 新增：功能点用例分布
    feature_dist = metrics.get("feature_case_distribution", {})
    if feature_dist:
        lines.append("## 功能点用例分布")
        lines.append("| 功能点 | 用例数量 | P0 | P1 | P2 | 用例ID列表 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for ft in sorted(feature_dist.keys()):
            dist = feature_dist[ft]
            count = dist.get("count", 0)
            if count > 0:
                priorities = dist.get("priorities", {})
                p0_count = priorities.get("P0", 0)
                p1_count = priorities.get("P1", 0)
                p2_count = priorities.get("P2", 0)
                case_ids = dist.get("case_ids", [])
                # 用例ID列表太长时截断
                case_ids_str = ", ".join(case_ids[:5])
                if len(case_ids) > 5:
                    case_ids_str += f" ... (共{len(case_ids)}个)"
                lines.append(f"| {ft} | {count} | {p0_count} | {p1_count} | {p2_count} | {case_ids_str} |")
        lines.append("")
    
    # 新增：警告信息
    warnings = metrics.get("feature_point_warnings", [])
    if warnings:
        lines.append("## 警告信息")
        for warning in warnings:
            lines.append(f"- ⚠️ {warning}")
        lines.append("")
    
    # 新增：新增功能点召回明细（对应“新增功能点召回率”指标）
    added_covered = sorted(metrics["covered_features"] & added)
    added_missed = sorted(added - metrics["covered_features"])
    if added:
        lines.append("## 新增功能点召回明细")
        lines.append("")
        lines.append(f"- 新增功能点总数：{len(added)}")
        lines.append(f"- 已召回（有用例覆盖）的新增功能点数：{len(added_covered)}")
        lines.append(f"- 未召回（无用例覆盖）的新增功能点数：{len(added_missed)}")
        lines.append("")
        lines.append("### 已成功召回的新增功能点")
        if added_covered:
            for ft in added_covered:
                lines.append(f"- {ft}")
        else:
            lines.append("- （无）")
        lines.append("")
        lines.append("### 未成功召回的新增功能点")
        if added_missed:
            for ft in added_missed:
                lines.append(f"- {ft}")
        else:
            lines.append("- （无）")
        lines.append("")

    lines.append("## 未覆盖功能点（全部版本差异视角）")
    if missing_features:
        for ft in sorted(missing_features):
            lines.append(f"- {ft}")
    else:
        lines.append("- 全部已覆盖")
    lines.append("")
    lines.append("## 附录：差异集合")
    added_display = ', '.join(sorted(added)) if added else '无'
    modified_display = ', '.join(sorted(modified)) if modified else '无'
    lines.append(f"- 新增功能点：{added_display}")
    lines.append(f"- 修改功能点：{modified_display}")
    return "\n".join(lines)


def md_to_html(md: str) -> str:
    """
    将 Markdown 报告渲染为带样式的 HTML。
    
    说明：
    - 不引入额外的 Python 依赖。
    - 在浏览器侧使用轻量级 Markdown 渲染（CDN 的 marked.js）。
    - 提供基础的深浅适配、表格/卡片样式，方便直接查看或截图。
    """
    # 直接将 markdown 放入 <script type="text/markdown">，由前端 JS 解析。
    # 注意：这里假设报告内容不会包含 </script> 这样的片段。
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>生成效果评估报告</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    :root {{
      color-scheme: light dark;
      --bg: #f5f7fb;
      --bg-card: #ffffff;
      --border-subtle: #e0e4f0;
      --text-main: #1f2933;
      --text-subtle: #6b7280;
      --accent: #2563eb;
      --accent-soft: rgba(37, 99, 235, 0.08);
      --accent-strong: rgba(37, 99, 235, 0.16);
      --danger: #dc2626;
      --success: #16a34a;
      --warning: #d97706;
      --shadow-soft: 0 10px 30px rgba(15, 23, 42, 0.08);
    }}

    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #020617;
        --bg-card: #020617;
        --border-subtle: #1f2937;
        --text-main: #e5e7eb;
        --text-subtle: #9ca3af;
        --accent-soft: rgba(59, 130, 246, 0.18);
        --accent-strong: rgba(37, 99, 235, 0.35);
        --shadow-soft: 0 18px 45px rgba(0, 0, 0, 0.55);
      }}
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin: 0;
      padding: 32px 16px 40px;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text",
        "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei",
        sans-serif;
      background: radial-gradient(circle at top left, #e0ecff, var(--bg) 32%),
                  radial-gradient(circle at bottom right, #e5f3ff, var(--bg) 40%),
                  var(--bg);
      color: var(--text-main);
    }}

    .page {{
      max-width: 1120px;
      margin: 0 auto;
    }}

    .card {{
      background-color: rgba(255, 255, 255, 0.88);
      border-radius: 18px;
      padding: 26px 28px 28px;
      box-shadow: var(--shadow-soft);
      border: 1px solid rgba(148, 163, 184, 0.25);
      backdrop-filter: blur(22px);
      -webkit-backdrop-filter: blur(22px);
    }}

    @media (prefers-color-scheme: dark) {{
      .card {{
        background-color: rgba(15, 23, 42, 0.92);
        border-color: rgba(55, 65, 81, 0.7);
      }}
    }}

    .heading-row {{
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 18px;
    }}

    .heading-row h1 {{
      margin: 0;
      font-size: 22px;
      letter-spacing: 0.03em;
      font-weight: 650;
      display: flex;
      align-items: center;
      gap: 10px;
    }}

    .heading-row h1 span.badge {{
      font-size: 11px;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
      border: 1px solid var(--accent-strong);
    }}

    .heading-sub {{
      margin: 0;
      font-size: 13px;
      color: var(--text-subtle);
    }}

    .markdown-body h1,
    .markdown-body h2,
    .markdown-body h3 {{
      scroll-margin-top: 72px;
    }}

    .markdown-body h1 {{
      font-size: 20px;
      margin-top: 14px;
      margin-bottom: 10px;
      border-bottom: 1px solid var(--border-subtle);
      padding-bottom: 6px;
    }}

    .markdown-body h2 {{
      font-size: 17px;
      margin-top: 18px;
      margin-bottom: 8px;
    }}

    .markdown-body h3 {{
      font-size: 15px;
      margin-top: 14px;
      margin-bottom: 6px;
    }}

    .markdown-body p {{
      margin: 4px 0 8px;
      font-size: 13px;
      line-height: 1.65;
    }}

    .markdown-body ul,
    .markdown-body ol {{
      padding-left: 1.2em;
      margin: 4px 0 8px;
      font-size: 13px;
    }}

    .markdown-body li + li {{
      margin-top: 2px;
    }}

    .markdown-body table {{
      border-collapse: collapse;
      width: 100%;
      margin: 8px 0 14px;
      font-size: 13px;
      background-color: rgba(255, 255, 255, 0.9);
      border-radius: 10px;
      overflow: hidden;
      box-shadow: 0 0 0 1px rgba(148, 163, 184, 0.4);
    }}

    @media (prefers-color-scheme: dark) {{
      .markdown-body table {{
        background-color: rgba(15, 23, 42, 0.98);
        box-shadow: 0 0 0 1px rgba(55, 65, 81, 0.9);
      }}
    }}

    .markdown-body thead tr {{
      background: linear-gradient(90deg, #e5edff, #eff3ff);
    }}

    @media (prefers-color-scheme: dark) {{
      .markdown-body thead tr {{
        background: linear-gradient(90deg, rgba(30, 64, 175, 0.8), rgba(37, 99, 235, 0.7));
      }}
    }}

    .markdown-body th,
    .markdown-body td {{
      padding: 8px 10px;
      border-bottom: 1px solid rgba(148, 163, 184, 0.4);
      text-align: left;
      white-space: nowrap;
    }}

    .markdown-body tbody tr:nth-child(odd) {{
      background-color: rgba(248, 250, 252, 0.8);
    }}

    @media (prefers-color-scheme: dark) {{
      .markdown-body tbody tr:nth-child(odd) {{
        background-color: rgba(15, 23, 42, 0.9);
      }}
    }}

    .markdown-body tbody tr:hover {{
      background-color: rgba(239, 246, 255, 0.9);
    }}

    @media (prefers-color-scheme: dark) {{
      .markdown-body tbody tr:hover {{
        background-color: rgba(30, 64, 175, 0.55);
      }}
    }}

    .markdown-body code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
      font-size: 12px;
      padding: 1px 4px;
      border-radius: 4px;
      background-color: rgba(15, 23, 42, 0.05);
    }}

    .markdown-body pre code {{
      display: block;
      padding: 10px 12px;
      border-radius: 10px;
      background: radial-gradient(circle at top left, rgba(59, 130, 246, 0.18), rgba(15, 23, 42, 0.9));
      color: #e5e7eb;
      overflow-x: auto;
      box-shadow: 0 10px 30px rgba(15, 23, 42, 0.65);
    }}

    .metric-badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 2px 9px;
      border-radius: 999px;
      font-size: 11px;
      background-color: var(--accent-soft);
      color: var(--accent);
      border: 1px solid var(--accent-strong);
      margin-left: 6px;
    }}

    .metric-dot {{
      width: 6px;
      height: 6px;
      border-radius: 999px;
      background-color: var(--accent);
    }}

    .section-divider {{
      margin: 14px 0 8px;
      border-top: 1px dashed rgba(148, 163, 184, 0.6);
    }}

    .footer-note {{
      margin-top: 14px;
      font-size: 11px;
      color: var(--text-subtle);
      text-align: right;
    }}
  </style>
  <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
</head>
<body>
  <div class="page">
    <div class="card">
      <div class="heading-row">
        <h1>
          生成效果评估报告
          <span class="badge">自动生成 · 仅供内部评审使用</span>
        </h1>
        <p class="heading-sub">
          本页面由评估脚本生成，支持复制内容到飞书 / Confluence 等文档中。
        </p>
      </div>
      <hr class="section-divider" />
      <div id="md-root" class="markdown-body"></div>
      <div class="footer-note">
        Powered by test-agent · eval_generation.py
      </div>
    </div>
  </div>

  <script id="md-source" type="text/markdown">
{md}
  </script>
  <script>
    (function () {{
      const el = document.getElementById("md-source");
      if (!el) return;
      const raw = el.textContent || el.innerText || "";
      marked.setOptions({{ breaks: true }});
      const html = marked.parse(raw);
      document.getElementById("md-root").innerHTML = html;
    }})();
  </script>
</body>
</html>
"""


# ---------- Main ----------
def main():
    import sys
    import locale
    
    # 设置标准输出编码为UTF-8，避免Windows控制台编码问题
    if sys.platform == 'win32':
        import codecs
        sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
        sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
    
    parser = argparse.ArgumentParser(description="Evaluate generated test cases.")
    parser.add_argument("--latest-prd", required=True, help="Latest PRD markdown path")
    parser.add_argument("--generated", required=True, help="Generated test cases markdown path")
    parser.add_argument("--prev-prd", help="Previous PRD markdown path")
    parser.add_argument("--adoption-csv", help="CSV with columns: case_id, adopted(0/1)")
    parser.add_argument("--html", action="store_true", help="Also emit HTML report")
    parser.add_argument("--out-dir", default="output/eval", help="Report output directory")
    parser.add_argument("--baseline-hours", type=float, help="Baseline hours for manual case writing (used to calculate efficiency multiplier)")
    args = parser.parse_args()

    # 使用字符串路径，避免Windows编码问题
    # 直接从sys.argv获取原始参数，避免argparse的编码问题
    latest_path = args.latest_prd
    gen_path = args.generated
    prev_path = args.prev_prd if args.prev_prd else None
    adoption_path = args.adoption_csv if args.adoption_csv else None
    
    # 如果路径包含特殊字符，尝试使用原始sys.argv
    try:
        # 测试路径是否可读
        test_path = Path(latest_path)
    except Exception:
        # 如果Path对象创建失败，尝试从sys.argv直接获取
        import sys
        for i, arg in enumerate(sys.argv):
            if arg == '--latest-prd' and i + 1 < len(sys.argv):
                latest_path = sys.argv[i + 1]
            elif arg == '--generated' and i + 1 < len(sys.argv):
                gen_path = sys.argv[i + 1]
            elif arg == '--prev-prd' and i + 1 < len(sys.argv):
                prev_path = sys.argv[i + 1]
            elif arg == '--adoption-csv' and i + 1 < len(sys.argv):
                adoption_path = sys.argv[i + 1]

    latest_md = read_text(latest_path)
    prev_md = read_text(prev_path) if prev_path and Path(prev_path).exists() else ""
    gen_md = read_text(gen_path)

    latest_titles = extract_feature_titles(latest_md)
    prev_titles = extract_feature_titles(prev_md) if prev_md else []
    latest_sections = build_section_map(latest_md)
    prev_sections = build_section_map(prev_md) if prev_md else {}
    added, modified = detect_added_modified(latest_titles, prev_titles, prev_sections, latest_sections)
    
    # 调试输出（可选，注释掉以减少输出）
    # print(f"📊 最新PRD功能点: {latest_titles}")
    # print(f"📊 上一版PRD功能点: {prev_titles}")
    # print(f"📊 新增功能点: {added}")
    # print(f"📊 修改功能点: {modified}")
    
    cases = parse_cases(gen_md)
    # 调试输出（可选）
    # print(f"📊 解析到 {len(cases)} 个用例")
    # for i, c in enumerate(cases[:3]):
    #     print(f"  用例{i+1}: case_id={c.get('case_id')}, feature_point={c.get('feature_point')}, module={c.get('module')}")
    
    adoption_map = load_adoption_csv(adoption_path)

    metrics = compute_metrics(
        latest_titles=latest_titles,
        added=added,
        modified=modified,
        cases=cases,
        latest_sections=latest_sections,
        prev_sections=prev_sections,
        adoption_map=adoption_map,
    )
    missing_features = set(latest_titles) - metrics["covered_features"]

    md_report = build_markdown_report(metrics, added, modified, missing_features, baseline_hours=args.baseline_hours)

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = args.out_dir
    md_out = f"{out_dir}/eval_report_{ts}.md"
    write_text(md_out, md_report)

    if args.html:
        html_out = f"{out_dir}/eval_report_{ts}.html"
        write_text(html_out, md_to_html(md_report))

    print(f"✅ Eval finished. Markdown: {md_out}")
    if args.html:
        print(f"✅ HTML: {html_out}")


if __name__ == "__main__":
    main()


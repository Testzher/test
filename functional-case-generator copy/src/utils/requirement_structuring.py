"""
PRD 结构化解析与场景分层计划（规则法，无额外 LLM 调用）。

对应方法论「步骤一：需求结构化解析」「步骤二：业务场景分层拆解」的轻量实现。
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

_CASE_ID_MARKER_RE = re.compile(
    r"^(#{4,6})\s+(?:用例ID|用例Id|用例id|用例编号|ID)\s*[：:]",
    re.IGNORECASE,
)
_PRIORITY_RE = re.compile(
    r"^#{4,6}\s+优先级\s*[：:]\s*(P[012])",
    re.IGNORECASE | re.MULTILINE,
)

_CONSTRAINT_LINE_RE = re.compile(
    r"(仅支持|只支持|不支持|不可|不得|禁止|必须|仅限|不超过|至少|最大|最小|超时|\d+\s*分钟|\d+\s*小时)",
)
_STATE_LINE_RE = re.compile(
    r"(登录|未登录|游客|会员|注册|"
    r"(?:待|已|未)[一-鿿]{1,4}|"
    r"[一-鿿]{1,4}(?:中|完成|失败|成功|过期|关闭|取消|超时))"
)
_ROLE_LINE_RE = re.compile(r"(角色|用户画像|权限|游客|会员|管理员|运营)")
_GOAL_LINE_RE = re.compile(r"(核心目标|业务目标|目标[：:]|本文档范围)")
_MODULE_H3_RE = re.compile(r"^###\s+(\d+\.\d+)\s+(.+)$")
_FLOW_SECTION_RE = re.compile(r"业务流程|交互逻辑")
_EXCEPTION_SECTION_RE = re.compile(r"异常场景")
_ENTRY_SECTION_RE = re.compile(r"进入方式|触发入口")
_RULES_SECTION_RE = re.compile(r"业务规则")
_FLOW_ITEM_RE = re.compile(r"^\*\*(.+?)\*\*[:：]?")
_FLOW_STEP_RE = re.compile(r"^(\d+)\.\s+(.+)")
_TABLE_ROW_RE = re.compile(r"^\|(.+)\|$")

def extract_prd_constraints(md_content: str, max_items_per_category: int = 12, extra_state_patterns: Optional[List[str]] = None) -> Dict[str, List[str]]:
    """从 PRD 规则抽取结构化约束（业务目标/状态/权限/边界/异常规则）。"""
    result: Dict[str, List[str]] = {
        "goals": [],
        "roles": [],
        "states": [],
        "constraints": [],
        "boundaries": [],
        "exceptions": [],
    }
    if not md_content:
        return result

    # 合并可配置的扩展状态模式
    state_re = _STATE_LINE_RE
    if extra_state_patterns:
        combined = _STATE_LINE_RE.pattern.rstrip(")") + "|" + "|".join(extra_state_patterns) + ")"
        state_re = re.compile(combined)

    seen = {key: set() for key in result}
    for raw in md_content.splitlines():
        line = raw.strip()
        if not line or len(line) < 4:
            continue
        if line.startswith("#"):
            text = re.sub(r"^#+\s*", "", line).strip()
        else:
            text = re.sub(r"^[-*]\s*", "", line).strip()
        if len(text) < 4:
            continue

        if _GOAL_LINE_RE.search(text) and len(result["goals"]) < max_items_per_category:
            if text not in seen["goals"]:
                seen["goals"].add(text)
                result["goals"].append(text[:160])
            continue

        if _ROLE_LINE_RE.search(text) and len(result["roles"]) < max_items_per_category:
            if text not in seen["roles"]:
                seen["roles"].add(text)
                result["roles"].append(text[:160])
            continue

        if state_re.search(text):
            for m in state_re.finditer(text):
                token = m.group(1)
                if token not in seen["states"] and len(result["states"]) < max_items_per_category:
                    seen["states"].add(token)
                    result["states"].append(token)

        if _CONSTRAINT_LINE_RE.search(text):
            bucket = "boundaries" if re.search(r"(最大|最小|不超过|至少|超时|\d+\s*分钟|\d+\s*小时)", text) else "constraints"
            if text not in seen[bucket] and len(result[bucket]) < max_items_per_category:
                seen[bucket].add(text)
                result[bucket].append(text[:160])

        if re.search(r"(异常|失败|错误|弱网|断网|超时|无权限)", text):
            if text not in seen["exceptions"] and len(result["exceptions"]) < max_items_per_category:
                seen["exceptions"].add(text)
                result["exceptions"].append(text[:160])

    return result


def extract_prd_module_sections(md_content: str) -> Dict[str, str]:
    """抽取 PRD ### 3.x 模块标题 → 正文映射。"""
    sections: Dict[str, str] = {}
    current_title = ""
    current_lines: List[str] = []

    def flush() -> None:
        nonlocal current_lines, current_title
        if current_title and current_lines:
            sections[current_title] = "\n".join(current_lines).strip()
        current_lines = []

    for raw in (md_content or "").splitlines():
        m = _MODULE_H3_RE.match(raw.strip())
        if m:
            flush()
            current_title = f"{m.group(1)} {m.group(2).strip()}"
            current_lines = []
            continue
        if current_title:
            current_lines.append(raw)
    flush()
    return sections


def extract_module_capabilities(desc: str, max_items: int = 16) -> List[str]:
    """
    从模块正文规则抽取可测能力点（主流程 / 规则块 / 异常表行）。
    """
    if not (desc or "").strip():
        return []

    caps: List[str] = []
    seen: set = set()
    in_flow = False
    in_exception = False
    in_entry = False
    in_rules = False

    def add_cap(text: str) -> None:
        text = re.sub(r"\s+", " ", (text or "").strip())
        text = re.sub(r"^[：:\-\*]+\s*", "", text)
        if len(text) < 4 or len(text) > 80:
            return
        if text in seen:
            return
        seen.add(text)
        caps.append(text)

    for raw in desc.splitlines():
        line = raw.strip()
        if not line:
            continue

        if line.startswith("#"):
            bare = re.sub(r"^#+\s*", "", line)
            in_flow = bool(_FLOW_SECTION_RE.search(bare))
            in_exception = bool(_EXCEPTION_SECTION_RE.search(bare))
            in_entry = bool(_ENTRY_SECTION_RE.search(bare))
            in_rules = bool(_RULES_SECTION_RE.search(bare))
            if line.startswith("####") and not any(
                (in_flow, in_exception, in_entry, in_rules)
            ):
                in_flow = in_exception = in_entry = in_rules = False
            continue

        if in_entry and ("搜索" in line or "无需登录" in line or "游客" in line):
            add_cap(line.strip("-* |")[:70])

        if in_rules or re.search(r"业务规则|每页|无需登录|关键词", line):
            if re.search(r"每页.*10|10.*件|无需登录|关键词为空|请输入搜索", line):
                add_cap(re.sub(r"^[-*]\s*", "", line)[:70])
            if "搜索" in line and "无需登录" in line:
                add_cap("游客关键词搜索")

        if in_flow:
            m = _FLOW_ITEM_RE.match(line)
            if m:
                add_cap(m.group(1))
                continue
            m = _FLOW_STEP_RE.match(line)
            if m and len(m.group(2)) <= 60:
                add_cap(m.group(2))
                continue

        if in_exception and _TABLE_ROW_RE.match(line):
            if re.match(r"^\|\s*[-:]+\s*\|", line):
                continue
            cols = [c.strip() for c in line.strip("|").split("|") if c.strip()]
            if cols and cols[0] not in ("场景", "------"):
                add_cap(f"异常：{cols[0]}")

        if line.startswith("- **") and "：" in line:
            m = re.match(r"^-\s*\*\*(.+?)\*\*", line)
            if m:
                add_cap(m.group(1))

        if line.startswith("- ") and not line.startswith("- **"):
            plain = re.sub(r"^[-*]\s*", "", line)
            if re.search(r"搜索|登录|游客|分页|排序|价格|置灰|跳转", plain):
                add_cap(plain[:70])

    return caps[:max_items]


def _module_prefix_from_feature(feature: str) -> Optional[str]:
    token = (feature or "").strip().split(None, 1)[0]
    m = re.match(r"^(\d+\.\d+)$", token)
    return m.group(1) if m else None


def inject_prd_derived_scenarios(
    feature: str,
    scenarios: List[str],
    module_desc: str,
    *,
    max_total: int,
) -> List[str]:
    """Prepend scenarios from PRD-extracted testable items (generic, not hardcoded)."""
    from src.utils.prd_testable_items import extract_testable_items_from_module

    existing_names = {
        re.sub(r"^\[P[012]\]\s*", "", s).strip() for s in scenarios
    }
    injected: List[str] = []
    items = extract_testable_items_from_module(feature, module_desc or "")

    for item in items:
        if item.title in existing_names:
            continue
        tag = f"[{item.priority}] {item.title}"
        if len(injected) + len(scenarios) >= max_total:
            break
        injected.append(tag)
        existing_names.add(item.title)

    return (injected + scenarios)[:max_total]


def compute_module_budget(
    capability_count: int,
    *,
    base: int = 3,
    per_capability: int = 2,
    max_module_total: int = 25,
    max_p0_ratio: float = 0.5,
) -> Tuple[int, int, int]:
    """
    按能力点数计算模块用例预算 (max_p0, max_p1, max_total)。
    """
    cap_count = max(1, capability_count)
    max_total = min(max_module_total, base + cap_count * per_capability)
    max_p0 = min(max_module_total, max(1, min(cap_count, int(max_total * max_p0_ratio) + 1)))
    max_p1 = max(0, max_total - max_p0)
    return max_p0, max_p1, max_total


def build_module_scenario_checklist(
    feature: str,
    desc: str,
    constraints: Optional[Dict[str, List[str]]] = None,
    *,
    max_p0: int = 3,
    max_p1: int = 4,
    max_total: int = 8,
    persona_scenarios_enabled: bool = True,
) -> Tuple[str, List[str]]:
    """
    规则生成场景清单（阶段一），供 LLM 阶段二逐条渲染。
    返回 (prompt 块, 场景条目列表)。
    """
    desc = desc or ""
    constraints = constraints or {}
    from src.utils.prd_testable_items import extract_testable_items_from_module

    items = extract_testable_items_from_module(feature, desc)
    scenarios: List[str] = []
    for item in items:
        if len(scenarios) >= max_total:
            break
        scenarios.append(f"[{item.priority}] {item.title}")

    if not scenarios:
        capabilities = extract_module_capabilities(desc)
        for cap in capabilities:
            if len(scenarios) >= max_p0:
                break
            scenarios.append(f"[P0] {cap}")
        has_boundary = bool(re.search(r"最大|最小|不超过|至少|边界|上限|下限|\d+\s*件", desc))
        if has_boundary and len(scenarios) < max_total:
            scenarios.append("[P1] 边界/阈值校验（仅覆盖 PRD 已写明的数值约束）")
        if not scenarios:
            scenarios.append(f"[P0] {feature} 主流程")

    scenarios = inject_prd_derived_scenarios(
        feature, scenarios, desc, max_total=max_total
    )
    scenarios = scenarios[:max_total]
    relevant = _filter_constraints_for_feature(feature, desc, constraints)

    lines = [
        "## 场景清单（阶段一，生成前必读）",
        f"- **模块**：{feature}",
        f"- **本模块仅允许输出以下 {len(scenarios)} 条场景，每条最多 1 个用例，合计 ≤ {max_total} 条**",
        "- **禁止**输出清单外场景；禁止矩阵式拆分凑数。",
        "- **角色**：涉及登录门槛的模块须包含未登录/游客场景；禁止全部用例前置条件写「已登录」。",
        "- **PRD 原文**：异常/空状态/数值/引号文案类场景，预期结果须使用 PRD 固定表述，勿改写同义句。",
        "",
        "| # | 优先级 | 场景 | PRD 关键字 |",
        "|---|--------|------|------------|",
    ]
    for i, sc in enumerate(scenarios, 1):
        prio = "P0" if sc.startswith("[P0]") else "P1"
        name = re.sub(r"^\[P[012]\]\s*", "", sc)
        kw = ""
        for item in items:
            if item.title in name or name in item.title:
                kws = item.literals[:2] or item.keywords[:2]
                kw = " / ".join(kws) if kws else item.title[:24]
                break
        lines.append(f"| {i} | {prio} | {name} | {kw or '-'} |")

    if relevant:
        lines.extend(["", "**须遵守的约束**："])
        for item in relevant[:4]:
            lines.append(f"- {item}")

    lines.extend(
        [
            "",
            f"- **功能点字段**：所有用例的 `##### 功能点` 必须填写 `{feature}`（PRD 模块标题原文）",
            "- **阶段二**：仅按上表逐条渲染用例，不得增删场景。",
        ]
    )
    return "\n".join(lines), scenarios


def format_constraints_for_prompt(constraints: Dict[str, List[str]], max_chars: int = 2000) -> str:
    """将结构化约束格式化为 prompt 块。"""
    if not constraints or not any(constraints.values()):
        return ""

    labels = {
        "goals": "业务目标",
        "roles": "角色与权限",
        "states": "业务状态",
        "constraints": "业务规则约束",
        "boundaries": "边界与阈值",
        "exceptions": "异常与失败规则",
    }
    lines = ["## PRD 结构化约束（生成必须遵守，禁止违背或臆造）"]
    for key, label in labels.items():
        items = constraints.get(key) or []
        if not items:
            continue
        lines.append(f"### {label}")
        for item in items:
            lines.append(f"- {item}")

    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n- ...(约束已截断)"
    return text


def _filter_constraints_for_feature(
    feature: str,
    desc: str,
    constraints: Dict[str, List[str]],
    max_items: int = 6,
) -> List[str]:
    """挑选与当前功能点相关的约束条目。"""
    haystack = f"{feature}\n{desc}".lower()
    picked: List[str] = []
    seen = set()

    def _maybe_add(item: str) -> None:
        if item in seen or len(picked) >= max_items:
            return
        # 关键词命中或状态/角色类全局约束
        tokens = re.findall(r"[\u4e00-\u9fff]{2,8}", item)
        if any(t.lower() in haystack for t in tokens) or len(tokens) <= 2:
            seen.add(item)
            picked.append(item)

    for bucket in ("constraints", "boundaries", "exceptions", "states", "roles"):
        for item in constraints.get(bucket) or []:
            _maybe_add(item)
    return picked


def build_feature_scenario_plan(
    feature: str,
    desc: str,
    constraints: Optional[Dict[str, List[str]]] = None,
    max_p0: int = 3,
    max_p1: int = 4,
    max_total: int = 8,
    two_phase: bool = True,
    persona_scenarios_enabled: bool = True,
) -> str:
    """
    为单个功能点生成分层场景计划（CoT 前置清单），约束 LLM 按层输出且控制数量。
    two_phase=True 时使用规则场景清单（阶段一）+ 渲染约束（阶段二）。
    """
    if two_phase:
        checklist, _ = build_module_scenario_checklist(
            feature, desc, constraints,
            max_p0=max_p0, max_p1=max_p1, max_total=max_total,
            persona_scenarios_enabled=persona_scenarios_enabled,
        )
        return checklist

    desc = desc or ""
    constraints = constraints or {}
    relevant = _filter_constraints_for_feature(feature, desc, constraints)

    has_exception_hint = bool(re.search(r"(异常|失败|错误|无权限|网络|超时)", desc))
    has_boundary_hint = bool(re.search(r"(最大|最小|不超过|至少|边界|临界|\d+)", desc))
    has_linkage_hint = bool(re.search(r"(联动|同时|并发|跨模块|协同)", desc))
    capabilities = extract_module_capabilities(desc)

    lines = [
        "## 本功能点场景分层计划（生成前必读）",
        f"- **数量硬上限**：P0 ≤ {max_p0} 条，P1 ≤ {max_p1} 条，合计 ≤ {max_total} 条；超出视为无效输出。",
        f"- **能力点数量**：{len(capabilities)}（预算依据，禁止超出能力点范围臆造）",
        "- **生成顺序**：先列场景清单再写用例；同类场景只保留 1 条最优用例。",
        "- **四层场景（仅写有 PRD 依据者）**：",
        "  1. 正向主流程（P0）：单次典型成功路径，步骤短、可一条龙执行。",
        f"  2. 常规异常（P1）：{'正文已提及异常/失败/权限/网络，需覆盖' if has_exception_hint else '仅当正文明确提及异常/失败/权限/网络时生成，否则跳过'}。",
        f"  3. 边界极限（P1）：{'正文含数值/时间/次数约束，需覆盖临界值' if has_boundary_hint else '仅当正文含最大/最小/超时/次数等约束时生成，否则跳过'}。",
        f"  4. 联动边缘（P1/P2）：{'正文含联动/并发/跨模块描述，可写 1 条' if has_linkage_hint else '无联动描述则跳过，禁止臆造'}。",
    ]

    if capabilities:
        lines.append("- **PRD 能力点（仅允许覆盖以下范围）**：")
        for cap in capabilities[:max_total]:
            lines.append(f"  - {cap}")

    if relevant:
        lines.append("- **必须遵守的业务约束**：")
        for item in relevant:
            lines.append(f"  - {item}")

    lines.extend(
        [
            "- **禁止**：矩阵式拆分（字段×边界×状态）、同质重复、编造 PRD 未提及能力。",
            f"- **功能点**：{feature}",
        ]
    )
    return "\n".join(lines)


def _case_priority(case_block: str) -> str:
    m = _PRIORITY_RE.search(case_block)
    if m:
        return m.group(1).upper()
    if re.search(r"P0", case_block, re.IGNORECASE):
        return "P0"
    if re.search(r"P1", case_block, re.IGNORECASE):
        return "P1"
    return "P2"


def split_case_blocks(md_text: str) -> Tuple[str, List[str]]:
    """拆分为前缀标题区 + 用例块列表。"""
    if not (md_text or "").strip():
        return "", []

    lines = md_text.replace("\r\n", "\n").split("\n")
    prefix_lines: List[str] = []
    blocks: List[str] = []
    current: List[str] = []
    in_case = False

    for line in lines:
        if _CASE_ID_MARKER_RE.match(line.strip()):
            if in_case and current:
                blocks.append("\n".join(current).strip())
                current = [line]
            elif not in_case:
                if current:
                    prefix_lines.extend(current)
                current = [line]
                in_case = True
            else:
                current = [line]
        else:
            current.append(line)

    if current:
        if in_case:
            blocks.append("\n".join(current).strip())
        else:
            prefix_lines.extend(current)

    return "\n".join(prefix_lines).strip(), blocks


def trim_excess_cases_in_block(
    md_text: str,
    max_p0: int = 3,
    max_p1: int = 4,
    max_total: int = 8,
) -> Tuple[str, int]:
    """
    按优先级裁剪单个功能点输出，防止模型过量生成。
    返回 (裁剪后文本, 删除条数)。
    """
    prefix, blocks = split_case_blocks(md_text)
    if not blocks:
        return md_text, 0

    ranked: List[Tuple[int, int, str]] = []
    prio_order = {"P0": 0, "P1": 1, "P2": 2}
    for idx, block in enumerate(blocks):
        ranked.append((prio_order.get(_case_priority(block), 3), idx, block))

    ranked.sort(key=lambda x: (x[0], x[1]))

    kept: List[str] = []
    p0_count = p1_count = 0
    for prio_rank, _, block in ranked:
        if len(kept) >= max_total:
            break
        prio = _case_priority(block)
        if prio == "P0" and p0_count >= max_p0:
            continue
        if prio == "P1" and p1_count >= max_p1:
            continue
        kept.append(block)
        if prio == "P0":
            p0_count += 1
        elif prio == "P1":
            p1_count += 1

    removed = len(blocks) - len(kept)
    if removed == 0:
        return md_text, 0
    parts = [prefix] if prefix else []
    parts.extend(kept)
    return "\n\n".join(p for p in parts if p).strip() + "\n", removed


__all__ = [
    "extract_prd_constraints",
    "format_constraints_for_prompt",
    "build_feature_scenario_plan",
    "build_module_scenario_checklist",
    "extract_module_capabilities",
    "extract_prd_module_sections",
    "compute_module_budget",
    "trim_excess_cases_in_block",
    "split_case_blocks",
]

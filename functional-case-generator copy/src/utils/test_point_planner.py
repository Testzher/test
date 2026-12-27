"""从 PRD 模块正文动态推导测试点清单（字段型 / 流程型）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

_TABLE_ROW_RE = re.compile(r"^\|(.+)\|$")
_FIELD_HEADER_RE = re.compile(r"字段|校验规则|规则", re.I)
_EXCEPTION_HEADER_RE = re.compile(r"场景|提示|用户可见", re.I)
_FLOW_HINT_RE = re.compile(r"流程|步骤|进入方式|页面布局|异常", re.I)


@dataclass(frozen=True)
class TestPointEntry:
    """一条测点清单：章节 + 二级节点 + 测试点类型。"""

    section: str
    l2_node: str
    test_point: str
    priority: str = "P1"
    evidence: str = ""
    kind: str = "field"  # field | flow


def _parse_md_table(body: str) -> List[List[str]]:
    rows: List[List[str]] = []
    for raw in (body or "").splitlines():
        line = raw.strip()
        if not _TABLE_ROW_RE.match(line):
            continue
        if re.match(r"^\|\s*[-:| ]+\|$", line):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if cols:
            rows.append(cols)
    return rows


def _derive_field_test_points(field: str, rule: str) -> List[tuple[str, str]]:
    """返回 (test_point, priority) 列表。"""
    rule = rule or ""
    field = field or ""
    points: List[tuple[str, str]] = [("正向", "P0")]

    if re.search(r"必填|不能为空|不可为空", rule):
        points.append(("反向-必填", "P1"))
    if re.search(r"\d+\s*[-~至到]\s*\d+\s*位|位字符|长度", rule) or re.search(
        r"\d+\s*位", rule
    ):
        points.append(("反向-长度边界", "P1"))
    if re.search(r"数字|字母|字符|类型", rule) and not re.search(r"1\s*开头", rule):
        points.append(("反向-数据类型", "P1"))
    if re.search(r"1\s*开头|号段|手机|格式|11\s*位", rule) or "手机" in field:
        if ("反向-长度边界", "P1") not in points and re.search(r"\d+\s*位", rule):
            points.append(("反向-长度边界", "P1"))
        points.append(("反向-格式或号段", "P1"))
        if ("反向-数据类型", "P1") not in points:
            points.append(("反向-数据类型", "P1"))
    if re.search(r"一致|相同|匹配", rule):
        points.append(("反向-两次不一致", "P1"))

    # 去重保序
    seen = set()
    out: List[tuple[str, str]] = []
    for p, pri in points:
        if p in seen:
            continue
        seen.add(p)
        out.append((p, pri))
    return out


def _is_field_table(header: Sequence[str]) -> bool:
    blob = " ".join(header)
    return bool(_FIELD_HEADER_RE.search(blob)) and "场景" not in blob


def _is_exception_table(header: Sequence[str]) -> bool:
    blob = " ".join(header)
    return bool(_EXCEPTION_HEADER_RE.search(blob)) and "字段" not in header[0]


def _plan_from_field_table(section: str, rows: List[List[str]]) -> List[TestPointEntry]:
    if len(rows) < 2:
        return []
    header, data = rows[0], rows[1:]
    if not _is_field_table(header):
        return []
    entries: List[TestPointEntry] = []
    for cols in data:
        if len(cols) < 2:
            continue
        field, rule = cols[0], cols[1]
        if field in ("字段", "------"):
            continue
        for tp, pri in _derive_field_test_points(field, rule):
            entries.append(
                TestPointEntry(
                    section=section,
                    l2_node=field,
                    test_point=tp,
                    priority=pri,
                    evidence=rule,
                    kind="field",
                )
            )
    return entries


def _plan_from_exception_table(section: str, rows: List[List[str]]) -> List[TestPointEntry]:
    if len(rows) < 2:
        return []
    header, data = rows[0], rows[1:]
    if not _is_exception_table(header):
        return []
    entries: List[TestPointEntry] = []
    for cols in data:
        if not cols or cols[0] in ("场景", "------"):
            continue
        scene = cols[0]
        tip = cols[1] if len(cols) > 1 else ""
        # 二级=测试点类型（流程型）
        label = f"反向-{scene}" if not scene.startswith("反向") else scene
        if re.search(r"成功|正向", scene):
            label = f"正向-{scene}" if "正向" not in scene else scene
            pri = "P0"
        else:
            pri = "P1"
        entries.append(
            TestPointEntry(
                section=section,
                l2_node=label,
                test_point=label,
                priority=pri,
                evidence=tip or scene,
                kind="flow",
            )
        )
    return entries


def _plan_from_flow_steps(section: str, body: str) -> List[TestPointEntry]:
    entries: List[TestPointEntry] = []
    has_success = bool(re.search(r"成功|提示|提交", body or ""))
    if has_success or re.search(r"^\d+\.\s+", body or "", re.M):
        entries.append(
            TestPointEntry(
                section=section,
                l2_node="正向主流程",
                test_point="正向主流程",
                priority="P0",
                evidence="流程步骤",
                kind="flow",
            )
        )
    for m in re.finditer(r"[「『]([^」』]{2,40})[」』]", body or ""):
        lit = m.group(1)
        if re.search(r"成功", lit):
            continue
        label = f"反向-文案校验（{lit[:16]}）"
        entries.append(
            TestPointEntry(
                section=section,
                l2_node=label,
                test_point=label,
                priority="P1",
                evidence=lit,
                kind="flow",
            )
        )
    return entries


def build_test_point_plan(section: str, body: str) -> List[TestPointEntry]:
    """根据模块标题与正文构建测点清单。"""
    section = (section or "").strip() or "未命名章节"
    body = body or ""
    rows = _parse_md_table(body)

    field_entries = _plan_from_field_table(section, rows) if rows else []
    if field_entries:
        return field_entries

    exc_entries = _plan_from_exception_table(section, rows) if rows else []
    if exc_entries:
        return exc_entries

    # 无表或非字段/异常表：流程型
    if _FLOW_HINT_RE.search(section) or re.search(r"^\d+\.\s+", body, re.M):
        return _plan_from_flow_steps(section, body)

    # 兜底：至少一条正向主流程
    return [
        TestPointEntry(
            section=section,
            l2_node="正向主流程",
            test_point="正向主流程",
            priority="P0",
            evidence="",
            kind="flow",
        )
    ]


def render_test_point_plan(entries: Sequence[TestPointEntry]) -> str:
    """渲染为 Prompt 可注入的场景清单。"""
    if not entries:
        return ""
    lines = [
        "## 测试点清单（强制，按层级输出）",
        "每条清单最多 1 用例；Markdown 标题必须与下列层级一致：",
        "- 字段型：`## 章节` → `### 字段` → `#### 测试点` → `##### 用例ID：…`",
        "- 流程型：`## 章节` → `### 测试点` → `##### 用例ID：…`",
        "- 操作步骤/预期结果：每步独占一行，使用 `1.` `2.` 编号",
        "- 用例ID 序号用占位 `_XX`，合并后会全局重编号",
        "",
    ]
    current_l2: Optional[str] = None
    section = entries[0].section
    lines.append(f"## {section}")
    for e in entries:
        if e.kind == "field":
            if e.l2_node != current_l2:
                current_l2 = e.l2_node
                lines.append(f"### {e.l2_node}")
            lines.append(f"- #### {e.test_point}（{e.priority}）依据：{e.evidence}")
        else:
            if e.l2_node != current_l2:
                current_l2 = e.l2_node
                lines.append(f"### {e.l2_node}")
            lines.append(f"- （{e.priority}）依据：{e.evidence or e.test_point}")
    return "\n".join(lines)


def build_and_render_test_point_plan(section: str, body: str) -> str:
    return render_test_point_plan(build_test_point_plan(section, body))


_FEATURE_POINT_RE = re.compile(
    r"^#{4,6}\s*功能点\s*[：:]\s*(.+)$", re.IGNORECASE | re.MULTILINE
)
_CLASSIFY_RE = re.compile(
    r"^#{4,6}\s*归类节点\s*[：:]\s*(.+)$", re.IGNORECASE | re.MULTILINE
)
_TEST_POINT_FIELD_RE = re.compile(
    r"^#{4,6}\s*测试点\s*[：:]\s*(.+)$", re.IGNORECASE | re.MULTILINE
)
_CASE_ID_RE = re.compile(
    r"^#{3,6}\s*(?:用例ID|用例编号)\s*[：:]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)


def _split_case_blocks(md_text: str) -> List[str]:
    lines = (md_text or "").replace("\r\n", "\n").split("\n")
    blocks: List[str] = []
    cur: List[str] = []
    started = False
    for ln in lines:
        if re.match(r"^#{3,6}\s*(?:用例ID|用例编号)\s*[：:]", ln.strip(), re.I):
            if started and cur:
                blocks.append("\n".join(cur).strip())
            cur = [ln]
            started = True
        elif started:
            cur.append(ln)
    if started and cur:
        blocks.append("\n".join(cur).strip())
    return blocks


def _match_entry(
    block: str,
    entries: Sequence[TestPointEntry],
) -> Optional[TestPointEntry]:
    if not entries:
        return None
    classify = ""
    tp_field = ""
    m = _CLASSIFY_RE.search(block)
    if m:
        classify = m.group(1).strip()
    m = _TEST_POINT_FIELD_RE.search(block)
    if m:
        tp_field = m.group(1).strip()
    cid = ""
    m = _CASE_ID_RE.search(block)
    if m:
        cid = m.group(1).strip()
    blob = block[:800]

    # 精确：归类节点 + 测试点字段
    for e in entries:
        if classify and tp_field:
            if classify == e.l2_node and tp_field == e.test_point:
                return e
        if classify and classify == e.l2_node and (
            e.test_point in blob or e.test_point in cid
        ):
            return e
        if tp_field and tp_field == e.test_point:
            if e.kind == "flow" or (classify and classify == e.l2_node) or e.l2_node in cid:
                return e

    # 模糊：用例名/正文包含字段与测试点关键词
    best: Optional[TestPointEntry] = None
    best_score = 0
    for e in entries:
        score = 0
        if e.l2_node and e.l2_node in blob:
            score += 3
        if e.test_point and e.test_point in blob:
            score += 2
        for token in re.findall(r"[\u4e00-\u9fff]{2,8}", e.test_point):
            if token in cid or token in blob:
                score += 1
        if score > best_score:
            best_score = score
            best = e
    return best if best_score >= 2 else None


def rebuild_hierarchy_markdown(
    md_text: str,
    plans_by_section: dict,
    *,
    document_title: str = "功能测试用例",
) -> str:
    """
    按测点清单将平铺用例重建为：
    ## 章节 → ### 字段/测试点 → #### 测试点（字段型）→ 用例块
    """
    blocks = _split_case_blocks(md_text)
    if not blocks:
        return md_text or ""

    # section -> l2 -> l3(optional) -> blocks
    tree: dict = {}
    leftovers: List[str] = []

    section_keys = list(plans_by_section.keys())

    for block in blocks:
        fp = ""
        m = _FEATURE_POINT_RE.search(block)
        if m:
            fp = m.group(1).strip()
        section = fp
        entries: List[TestPointEntry] = []
        if fp and fp in plans_by_section:
            entries = list(plans_by_section[fp])
        else:
            for sk in section_keys:
                if fp and (fp in sk or sk in fp):
                    section = sk
                    entries = list(plans_by_section[sk])
                    break
        entry = _match_entry(block, entries) if entries else None
        if not entry and section_keys and not fp:
            # 无功能点时尝试全局匹配
            for sk, ents in plans_by_section.items():
                entry = _match_entry(block, ents)
                if entry:
                    section = sk
                    break
        if not entry:
            leftovers.append(block)
            continue

        section = entry.section or section
        l2 = entry.l2_node
        l3 = entry.test_point if entry.kind == "field" else None
        tree.setdefault(section, {}).setdefault(l2, {})
        if l3:
            tree[section][l2].setdefault(l3, []).append(block)
        else:
            tree[section][l2].setdefault("__cases__", []).append(block)

    parts = [f"# {document_title}", ""]
    # 保持清单章节顺序
    ordered_sections = [s for s in section_keys if s in tree]
    for s in tree:
        if s not in ordered_sections:
            ordered_sections.append(s)

    for section in ordered_sections:
        l2_map = tree[section]
        parts.append(f"## {section}")
        parts.append("")
        plan_entries = list(plans_by_section.get(section) or [])
        l2_order: List[str] = []
        for e in plan_entries:
            if e.l2_node not in l2_order:
                l2_order.append(e.l2_node)
        for l2 in l2_map:
            if l2 not in l2_order:
                l2_order.append(l2)
        for l2 in l2_order:
            if l2 not in l2_map:
                continue
            parts.append(f"### {l2}")
            parts.append("")
            bucket = l2_map[l2]
            # 字段型：#### 测试点
            l3_keys = [k for k in bucket if k != "__cases__"]
            l3_order: List[str] = []
            for e in plan_entries:
                if e.l2_node == l2 and e.kind == "field" and e.test_point not in l3_order:
                    l3_order.append(e.test_point)
            for k in l3_keys:
                if k not in l3_order:
                    l3_order.append(k)
            for l3 in l3_order:
                cases = bucket.get(l3) or []
                if not cases:
                    continue
                parts.append(f"#### {l3}")
                parts.append("")
                parts.extend(cases)
                parts.append("")
            direct = bucket.get("__cases__") or []
            if direct:
                parts.extend(direct)
                parts.append("")

    if leftovers:
        parts.append("## 未归类用例")
        parts.append("")
        parts.extend(leftovers)
        parts.append("")

    body = "\n".join(parts).strip()
    return (body + "\n") if body else ""


__all__ = [
    "TestPointEntry",
    "build_test_point_plan",
    "render_test_point_plan",
    "build_and_render_test_point_plan",
    "rebuild_hierarchy_markdown",
]

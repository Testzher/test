"""功能用例 Markdown 解析：将 ##### 用例块转为 FunctionalCase 列表。"""
from __future__ import annotations

import re
from dataclasses import dataclass

_CASE_ID_RE = re.compile(
    r"^#{4,6}\s*(?:用例ID|用例编号)\s*[：:]\s*(.+)$",
    re.IGNORECASE,
)
_FIELD_RE = re.compile(
    r"^#{4,6}\s*(用例ID|用例编号|功能点|优先级|用例依赖|前置条件|操作步骤|预期结果)\s*[：:]?\s*(.*)$",
    re.IGNORECASE,
)
_MULTILINE_FIELDS = {"操作步骤", "预期结果"}
_PRECONDITION_FIELDS = {"用例依赖", "前置条件"}
_LINE_PREFIX_RE = re.compile(r"^(?:\d+[\.、)\]]\s*|[-*•]\s*)")
_UNKNOWN_HEADING_RE = re.compile(r"^#{4,6}\s+")


@dataclass
class FunctionalCase:
    case_id: str
    title: str
    priority: str
    feature: str
    preconditions: str
    steps: list[str]
    expected: list[str]


def _strip_line_prefix(line: str) -> str:
    return _LINE_PREFIX_RE.sub("", line.strip(), count=1).strip()


def _parse_list_lines(lines: list[str]) -> list[str]:
    items: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        text = _strip_line_prefix(stripped)
        if text:
            items.append(text)
    return items


def _parse_case_block(block: str) -> FunctionalCase | None:
    lines = [ln.rstrip() for ln in (block or "").replace("\r\n", "\n").split("\n")]
    case_id = ""
    priority = ""
    feature = ""
    preconditions = ""
    steps: list[str] = []
    expected: list[str] = []

    current_field: str | None = None
    current_inline = ""
    current_lines: list[str] = []

    def flush_field() -> None:
        nonlocal current_field, current_inline, current_lines
        nonlocal priority, feature, preconditions, steps, expected
        if not current_field:
            return

        if current_field == "优先级":
            priority = current_inline or " ".join(current_lines).strip()
        elif current_field == "功能点":
            feature = current_inline or " ".join(current_lines).strip()
        elif current_field in _PRECONDITION_FIELDS:
            value = current_inline or " ".join(current_lines).strip()
            if value:
                preconditions = value
        elif current_field == "操作步骤":
            if current_lines:
                steps = _parse_list_lines(current_lines)
            elif current_inline:
                steps = [_strip_line_prefix(current_inline)]
        elif current_field == "预期结果":
            if current_lines:
                expected = _parse_list_lines(current_lines)
            elif current_inline:
                expected = [_strip_line_prefix(current_inline)]

        current_field = None
        current_inline = ""
        current_lines = []

    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue

        id_m = _CASE_ID_RE.match(stripped)
        if id_m:
            flush_field()
            case_id = id_m.group(1).strip()
            continue

        field_m = _FIELD_RE.match(stripped)
        if field_m:
            flush_field()
            name = field_m.group(1).strip()
            rest = (field_m.group(2) or "").strip()
            if name in ("用例ID", "用例编号"):
                if rest:
                    case_id = rest
                current_field = None
                continue
            current_field = name
            current_inline = rest
            current_lines = []
            continue

        if _UNKNOWN_HEADING_RE.match(stripped):
            flush_field()
            continue

        if current_field in _MULTILINE_FIELDS:
            current_lines.append(stripped)
        elif current_field:
            if current_inline:
                current_lines.append(current_inline)
                current_inline = ""
            current_lines.append(stripped)

    flush_field()

    if not case_id:
        return None

    return FunctionalCase(
        case_id=case_id,
        title=case_id,
        priority=priority,
        feature=feature,
        preconditions=preconditions,
        steps=steps,
        expected=expected,
    )


def _split_case_chunks(body: str) -> list[str]:
    chunks: list[str] = []
    cur: list[str] = []
    started = False
    for ln in body.split("\n"):
        if _CASE_ID_RE.match(ln.strip()):
            if started and cur:
                chunks.append("\n".join(cur).strip())
            cur = [ln]
            started = True
        else:
            cur.append(ln)
    if started and cur:
        chunks.append("\n".join(cur).strip())
    return chunks


def parse_functional_cases(md: str) -> list[FunctionalCase]:
    """按 ##### 用例ID / 用例编号 切块，解析为 FunctionalCase 列表。"""
    text = (md or "").replace("\r\n", "\n").strip()
    if not text:
        return []

    cases: list[FunctionalCase] = []
    for chunk in _split_case_chunks(text):
        case = _parse_case_block(chunk)
        if case:
            cases.append(case)
    return cases

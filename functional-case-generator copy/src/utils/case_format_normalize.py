"""用例 Markdown 格式规范化：步骤分行编号、全局用例序号。"""

from __future__ import annotations

import re
from typing import List, Tuple

_CASE_ID_LINE_RE = re.compile(
    r"^(#{3,6}\s*(?:用例ID|用例编号)\s*[：:]\s*)(.+?)(\s*)$",
    re.IGNORECASE,
)
_FIELD_HEADER_RE = re.compile(
    r"^(#{4,6}\s*)(操作步骤|预期结果)\s*[：:]?\s*(.*)$",
    re.IGNORECASE,
)
_ANY_FIELD_RE = re.compile(
    r"^#{3,6}\s*(用例ID|用例编号|功能点|优先级|用例依赖|前置条件|操作步骤|预期结果)\s*[：:]",
    re.IGNORECASE,
)
_HEADING_RE = re.compile(r"^#{1,6}\s+")
_NUMBERED_RE = re.compile(r"^\d+[\.、]\s*")


def _split_step_blob(text: str) -> List[str]:
    text = (text or "").strip()
    if not text:
        return []
    # 已是多行编号则按行保留
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) > 1 and all(_NUMBERED_RE.match(ln) or ln for ln in lines):
        if sum(1 for ln in lines if _NUMBERED_RE.match(ln)) >= 1:
            return [_NUMBERED_RE.sub("", ln).strip() for ln in lines if ln]

    blob = " ".join(lines) if lines else text
    # 按中文分号/句号/英文分号拆
    parts = re.split(r"[；;。]\s*", blob)
    parts = [p.strip(" ，,") for p in parts if p and p.strip(" ，,")]
    if len(parts) <= 1 and "，" in blob:
        # 仅当没有分号时，尝试按「并/后/然后」弱拆：保持整句为一步
        return [blob]
    return parts or [blob]


def _emit_numbered(parts: List[str]) -> List[str]:
    return [f"{i}. {p}" for i, p in enumerate(parts, 1) if p]


def normalize_case_steps(md_text: str) -> str:
    """将操作步骤/预期结果规范为每步一行的 `1.` `2.` 列表。"""
    lines = (md_text or "").replace("\r\n", "\n").split("\n")
    out: List[str] = []
    i = 0
    while i < len(lines):
        raw = lines[i]
        m = _FIELD_HEADER_RE.match(raw.strip())
        if not m:
            out.append(raw)
            i += 1
            continue

        hashes, field_name, inline = m.group(1), m.group(2), (m.group(3) or "").strip()
        out.append(f"{hashes}{field_name}：")
        i += 1
        blob_parts: List[str] = []
        if inline:
            blob_parts.append(inline)
        while i < len(lines):
            nxt = lines[i]
            stripped = nxt.strip()
            if not stripped:
                i += 1
                break
            if _ANY_FIELD_RE.match(stripped) or (
                _HEADING_RE.match(stripped) and not _FIELD_HEADER_RE.match(stripped)
            ):
                break
            blob_parts.append(stripped)
            i += 1
        steps = _split_step_blob("\n".join(blob_parts))
        out.extend(_emit_numbered(steps))
        if i < len(lines) and not lines[i].strip():
            out.append("")
            i += 1
    return "\n".join(out)


def _strip_case_suffix(case_id: str) -> str:
    cid = re.sub(r"\s*\[[^\]]+\]\s*$", "", (case_id or "").strip())
    cid = re.sub(r"_(?:D\d+|\d+)\s*$", "", cid)
    return cid.strip() or "用例"


def renumber_case_ids_global(md_text: str) -> Tuple[str, int]:
    """将文档内用例 ID 后缀重编号为 _01 起全局递增。返回 (文本, 重编号条数)。"""
    lines = (md_text or "").replace("\r\n", "\n").split("\n")
    out: List[str] = []
    counter = 0
    for line in lines:
        m = _CASE_ID_LINE_RE.match(line.strip())
        if not m:
            out.append(line)
            continue
        # 保留原缩进与 # 级别：用 strip 匹配后还原前缀
        indent_m = re.match(r"^(\s*)", line)
        indent = indent_m.group(1) if indent_m else ""
        prefix = m.group(1)
        # prefix 可能已不含行首空白
        full_prefix_m = re.match(
            r"^(\s*#{3,6}\s*(?:用例ID|用例编号)\s*[：:]\s*)",
            line,
            re.IGNORECASE,
        )
        prefix = full_prefix_m.group(1) if full_prefix_m else (indent + prefix)
        base = _strip_case_suffix(m.group(2))
        counter += 1
        out.append(f"{prefix}{base}_{counter:02d}")
    return "\n".join(out), counter


def normalize_case_document(md_text: str) -> str:
    """步骤规范化 + 全局用例序号。"""
    text = normalize_case_steps(md_text or "")
    text, _ = renumber_case_ids_global(text)
    return text


__all__ = [
    "normalize_case_steps",
    "renumber_case_ids_global",
    "normalize_case_document",
]

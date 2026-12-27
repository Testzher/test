"""解析业务链路 / 流程文档，提取场景与步骤顺序。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tools.api_doc_parser import _resolve_text


@dataclass
class ChainStep:
    step: int
    method: str
    path: str
    name: str = ""
    auth_hint: bool | None = None
    extracts: list[str] = field(default_factory=list)
    note: str = ""
    raw_line: str = ""


@dataclass
class ChainScenario:
    scenario_id: str
    name: str
    description: str = ""
    steps: list[ChainStep] = field(default_factory=list)
    includes: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


# [1] POST /api/v1/user/login → token
# [P0.1] POST /api/v1/user/register
# [1]  POST /user/register
STEP_RE = re.compile(
    r"^\s*\[(?P<sid>[A-Za-z]?\d+(?:\.\d+)?)\]\s*"
    r"(?P<method>GET|POST|PUT|DELETE|PATCH)\s+"
    r"(?P<path>/[^\s#→（(]+)"
    r"(?:\s*[→\-]+\s*(?P<extract>[^\n#]+))?",
    re.IGNORECASE,
)

SCENARIO_HEADER_RE = re.compile(
    r"^#{2,3}\s*(?:\*\*)?(?P<id>P\d+|F\d+[A-Z]?|[A-Z]\d+)(?:\*\*)?\s*[—\-–:：]\s*(?P<name>.+?)\s*$",
    re.IGNORECASE,
)

AUTH_NEED_RE = re.compile(r"(需\s*token|需要登录|@TokenToMallUser|鉴权\s*[：:]\s*\*?\*?需要)", re.I)
AUTH_NO_RE = re.compile(r"(无需\s*token|无需登录|鉴权\s*[：:]\s*否)", re.I)


def parse_chain_doc(content_or_path: str, base_dirs: list[Path] | None = None) -> list[ChainScenario]:
    text = _resolve_text(content_or_path, base_dirs)
    if not text.strip():
        raise ValueError("链路文档内容为空")

    scenarios = _parse_markdown_scenarios(text)
    if scenarios:
        return scenarios

    # 纯步骤列表兜底：合成一个场景
    steps = _parse_steps_from_block(text)
    if not steps:
        raise ValueError(
            "未能从链路文档解析出场景步骤，请使用 `[1] METHOD /path` 或 `## F1 — 场景名` 格式"
        )
    return [
        ChainScenario(
            scenario_id="S1",
            name="自动生成场景",
            description="由链路文档步骤自动编排",
            steps=steps,
            tags=["auto"],
        )
    ]


def _parse_markdown_scenarios(text: str) -> list[ChainScenario]:
    lines = text.splitlines()
    scenarios: list[ChainScenario] = []
    current: ChainScenario | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal current, buffer
        if current is None:
            buffer = []
            return
        block = "\n".join(buffer)
        steps = _parse_steps_from_block(block)
        # 若代码块步骤为空，尝试从「方法/路径」表格行提取
        if not steps:
            steps = _parse_steps_from_tables(block)
        current.steps = steps
        current.description = current.description or _first_paragraph(block)
        if (
            "← P0" in block
            or "依赖公共登录" in block
            or "复用 P0" in block
            or "前置：**P0**" in block
            or "前置: **P0**" in block
            or "前置：P0" in block
            or "前置:P0" in block
            or re.search(r"前置[：:]\s*\*?\*?P0\*?\*?", block)
        ):
            if "P0" not in current.includes and current.scenario_id != "P0":
                current.includes.append("P0")
        if steps:
            scenarios.append(current)
        current = None
        buffer = []

    for line in lines:
        m = SCENARIO_HEADER_RE.match(line.strip())
        if m:
            flush()
            sid = m.group("id").upper()
            name = m.group("name").strip().strip("*").strip()
            # 去掉尾部「建议用例…」之类
            name = re.split(r"\s{2,}|\|", name)[0].strip()
            current = ChainScenario(scenario_id=sid, name=name)
            buffer = []
            continue
        if current is not None:
            buffer.append(line)

    flush()

    # 去重：同 scenario_id 保留步骤更多的
    best: dict[str, ChainScenario] = {}
    for sc in scenarios:
        prev = best.get(sc.scenario_id)
        if prev is None or len(sc.steps) > len(prev.steps):
            best[sc.scenario_id] = sc
    # 保持文档顺序
    ordered: list[ChainScenario] = []
    seen: set[str] = set()
    for sc in scenarios:
        if sc.scenario_id in seen:
            continue
        ordered.append(best[sc.scenario_id])
        seen.add(sc.scenario_id)
    return ordered


def _parse_steps_from_block(block: str) -> list[ChainStep]:
    steps: list[ChainStep] = []
    seen_nums: set[int] = set()
    for line in block.splitlines():
        plain = line.strip().strip("`")
        m = STEP_RE.match(plain)
        if not m:
            continue
        sid = m.group("sid")
        # P0.1 → 用小数点后；纯数字用本身
        if "." in sid:
            num = int(sid.split(".", 1)[1])
        else:
            # 去掉前缀字母
            digits = re.sub(r"^[A-Za-z]+", "", sid)
            num = int(digits or "0")
        if num <= 0 or num in seen_nums:
            # 允许重复编号时顺延
            num = (max(seen_nums) + 1) if seen_nums else (len(steps) + 1)
        seen_nums.add(num)

        method = m.group("method").upper()
        path = m.group("path").rstrip("，,。.;；")
        extract_raw = (m.group("extract") or "").strip()
        extracts = _split_extracts(extract_raw)
        note = plain
        auth_hint: bool | None = None
        if AUTH_NEED_RE.search(plain):
            auth_hint = True
        elif AUTH_NO_RE.search(plain):
            auth_hint = False

        name = ""
        # 行尾 # 注释作为名称
        if "#" in plain:
            name = plain.split("#", 1)[1].strip()
            name = re.sub(r"[（(].*?[）)]", "", name).strip()

        steps.append(
            ChainStep(
                step=num,
                method=method,
                path=path,
                name=name,
                auth_hint=auth_hint,
                extracts=extracts,
                note=note,
                raw_line=plain,
            )
        )

    steps.sort(key=lambda s: s.step)
    # 重新编号为连续 1..n（若原编号不连续则保持原 step）
    return steps


def _parse_steps_from_tables(block: str) -> list[ChainStep]:
    """从 `| 方法/路径 | GET /api/v1/... |` 表格提取。"""
    steps: list[ChainStep] = []
    row_re = re.compile(
        r"\|\s*方法/路径\s*\|\s*`?(?P<method>GET|POST|PUT|DELETE|PATCH)\s+(?P<path>/[^`|\s]+)`?",
        re.I,
    )
    for i, line in enumerate(block.splitlines(), start=1):
        m = row_re.search(line)
        if not m:
            continue
        steps.append(
            ChainStep(
                step=len(steps) + 1,
                method=m.group("method").upper(),
                path=m.group("path"),
                name=f"步骤{len(steps) + 1}",
                raw_line=line.strip(),
            )
        )
    return steps


def _split_extracts(raw: str) -> list[str]:
    if not raw:
        return []
    # 去掉断言说明
    raw = re.split(r"断言|（|\(", raw)[0]
    parts = re.split(r"[,，、/\s]+", raw)
    out: list[str] = []
    for p in parts:
        p = p.strip().strip("`")
        if not p or p in {"需", "token", "无需"}:
            continue
        # 只保留标识符风格
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", p):
            out.append(p)
    return out


def _first_paragraph(block: str) -> str:
    lines = []
    for line in block.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("|") or s.startswith("```") or s.startswith("["):
            if lines:
                break
            continue
        lines.append(s)
        if len(" ".join(lines)) > 120:
            break
    return " ".join(lines)[:300]

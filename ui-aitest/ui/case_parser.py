from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class UiCase:
    id: str
    name: str
    description: str
    steps: list[str]
    base_url: str | None
    source_path: Path


_META_RE = re.compile(r"^(id|base_url)\s*:\s*(.+?)\s*$", re.IGNORECASE)


def parse_case_markdown(path: Path) -> UiCase:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    name = path.stem
    meta: dict[str, str] = {}
    i = 0
    while i < len(lines) and not lines[i].startswith("# "):
        m = _META_RE.match(lines[i].strip())
        if m:
            meta[m.group(1).lower()] = m.group(2).strip()
        i += 1
    if i < len(lines) and lines[i].startswith("# "):
        name = lines[i][2:].strip()
        i += 1
    while i < len(lines):
        m = _META_RE.match(lines[i].strip())
        if m:
            meta[m.group(1).lower()] = m.group(2).strip()
            i += 1
            continue
        if lines[i].strip() == "":
            i += 1
            continue
        break

    def _section(title: str) -> str:
        header = f"## {title}"
        try:
            start = next(idx for idx, line in enumerate(lines) if line.strip() == header)
        except StopIteration:
            return ""
        buf: list[str] = []
        for line in lines[start + 1 :]:
            if line.startswith("## "):
                break
            buf.append(line)
        return "\n".join(buf).strip()

    description = _section("场景说明")
    steps_raw = _section("步骤")
    steps: list[str] = []
    for line in steps_raw.splitlines():
        s = line.strip()
        if not s:
            continue
        s = re.sub(r"^\d+\.\s*", "", s)
        s = re.sub(r"^[-*]\s*", "", s)
        if s:
            steps.append(s)

    case_id = meta.get("id") or path.stem
    return UiCase(
        id=case_id,
        name=name,
        description=description,
        steps=steps,
        base_url=meta.get("base_url"),
        source_path=path,
    )


def discover_cases(cases_dir: Path) -> list[UiCase]:
    paths = sorted(cases_dir.rglob("*.md"))
    return [parse_case_markdown(p) for p in paths]

"""轻量 PRD 文档分析：规则法提取功能点标题。"""

from __future__ import annotations

import re
from typing import Dict, List, Optional


class DocumentAnalyzer:
    def __init__(self, llm_client=None) -> None:
        self.llm_client = llm_client

    def extract_keywords(self, md_content: str) -> Dict[str, List[str]]:
        titles: List[str] = []
        seen: set[str] = set()

        for raw in (md_content or "").splitlines():
            line = raw.strip()
            for pattern in (
                r"^###\s+(\d+\.\d+)\s+(.+)$",
                r"^##\s+(\d+\.\d+)\s+(.+)$",
            ):
                m = re.match(pattern, line)
                if not m:
                    continue
                title = f"{m.group(1)} {m.group(2).strip()}"
                if title not in seen:
                    seen.add(title)
                    titles.append(title)

        if not titles:
            for raw in (md_content or "").splitlines():
                m = re.match(r"^##\s+(.+)$", raw.strip())
                if m:
                    title = m.group(1).strip()
                    if title and title not in seen and not title.startswith("目录"):
                        seen.add(title)
                        titles.append(title)

        return {"feature_titles": titles}

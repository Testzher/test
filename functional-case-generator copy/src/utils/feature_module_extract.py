"""无「产品需求详述」时，从 ## N. 标题提取可测功能模块。"""

from __future__ import annotations

import re
from typing import List, Optional, Sequence

_H2_MODULE_RE = re.compile(r"^##\s+(\d+\.(?:\d+\.)*)\s+(.+)$")


def extract_standalone_h2_modules(
    md_content: str,
    *,
    reference_keywords: Optional[Sequence[str]] = None,
    invalid_keywords: Optional[Sequence[str]] = None,
) -> List[str]:
    """
    提取形如 ``## 4. 注册流程`` 的模块标题。

    用于缺少「产品需求详述」的短模块 PRD；会过滤概述/目标/埋点等参考类章节。
    返回带编号的标题，例如 ``4. 注册流程``。
    """
    if not (md_content or "").strip():
        return []

    ref = list(reference_keywords or [])
    inv = list(invalid_keywords or [])
    skip_words = ref + inv
    titles: List[str] = []

    for raw in md_content.replace("\r\n", "\n").split("\n"):
        m = _H2_MODULE_RE.match(raw.strip())
        if not m:
            continue
        num, name = m.group(1).strip(), m.group(2).strip()
        if not name:
            continue
        # 跳过「1.1」这类实际是二级点的误匹配：本正则要求 ## N. 后是标题
        # 过滤参考/无效关键词（子串匹配标题名）
        if any(kw and kw in name for kw in skip_words):
            continue
        title = f"{num} {name}".strip()
        if title not in titles:
            titles.append(title)
    return titles

"""文档处理通用工具。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from xmindparser import xmind_to_dict  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    xmind_to_dict = None


def load_xmind_full_content(path: str) -> Optional[str]:
    """
    重新加载 xmind 文件的完整内容，保留层级结构和关联关系。

    Args:
        path: xmind 文件路径

    Returns:
        完整的 xmind 内容文本，如果加载失败返回 None
    """
    try:
        from pathlib import Path

        file_path = Path(path)
        if not file_path.exists() or file_path.suffix.lower() != ".xmind":
            return None

        if xmind_to_dict is None:
            return None

        data = xmind_to_dict(str(file_path))
        if not data:
            return None

        result_lines: List[str] = []

        for sheet in data:
            if not isinstance(sheet, dict):
                continue
            topics = sheet.get("topic", {})
            if topics:
                def format_topic_with_structure(topic: Dict[str, Any], level: int = 0, prefix: str = "") -> List[str]:
                    lines: List[str] = []
                    title = topic.get("title", "")
                    if title:
                        prefix_str = prefix + ("  " * level)
                        lines.append(f"{prefix_str}{title}")

                    children = topic.get("topics", [])
                    if children:
                        for child in children:
                            lines.extend(format_topic_with_structure(child, level + 1, prefix))

                    return lines

                result_lines.extend(format_topic_with_structure(topics))

        return "\n".join(result_lines) if result_lines else None

    except Exception as e:
        print(f"加载xmind文件失败: {e}")
        return None

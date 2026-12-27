"""
PRD 预审系统中的文本解析模块 TextParser，负责把各种格式的文档转成干净、规范化后的纯文本。
支持解析：.txt、.md、.doc、.docx 等格式。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def _compact_newlines(text: str) -> str:
    """规范化换行符，移除连续空行"""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = text.split("\n")
    compact_lines = []
    prev_blank = False
    for line in lines:
        is_blank = line.strip() == ""
        if is_blank and prev_blank:
            continue
        compact_lines.append(line.rstrip())
        prev_blank = is_blank
    return "\n".join(compact_lines).strip()


class TextParser:
    """PRD 文档解析器，负责将各种格式文档转换为规范化纯文本"""

    def __init__(self) -> None:
        pass

    def parse(self, file_path: Optional[str] = None, content: Optional[str] = None) -> str:
        """将文件或原始文本解析为规范化的纯文本"""
        if content and content.strip():
            return _compact_newlines(content)

        if not file_path:
            logger.warning("TextParser.parse: 未提供文件路径或内容")
            return ""

        path = Path(file_path)
        if not path.exists():
            logger.error("TextParser.parse: 文件不存在 %s", file_path)
            return ""

        suffix = path.suffix.lower()
        # 处理文本文件
        if suffix in {".md", ".txt"}:
            return self._read_text_file(path)
        # 处理 Word 文件
        if suffix in {".doc", ".docx"}:
            return self._read_doc_file(path)
        # 兜底处理未知文件类型
        logger.warning("TextParser.parse: 未知文件类型 %s，按文本处理", suffix)
        return self._read_text_file(path)

    def _read_text_file(self, path: Path) -> str:
        """读取md/txt 文件，返回换行压缩后的纯文本"""
        try:
            data = path.read_text(encoding="utf-8", errors="ignore")
            return _compact_newlines(data)
        except Exception as exc:  # pragma: no cover - 兜底
            logger.error("TextParser: 读取文本文件失败 %s | %s", path, exc, exc_info=True)
            return ""

    def _read_doc_file(self, path: Path) -> str:
        """
        解析 doc/docx 文件：
        - 优先使用 textract（兼容性更好）
        - 失败后回退到 python-docx
        """
        try:
            import textract

            content = textract.process(str(path)).decode("utf-8")
            return _compact_newlines(content)
        except Exception as exc:
            logger.warning("TextParser: textract 解析失败，尝试 python-docx | %s", exc)

        # 兜底使用 python-docx
        try:
            from docx import Document

            doc = Document(str(path))
            content = "\n".join(p.text for p in doc.paragraphs)
            return _compact_newlines(content)
        except Exception as exc:  # pragma: no cover - 兜底
            logger.error("TextParser: 读取 doc/docx 失败 %s | %s", path, exc, exc_info=True)
            return ""


__all__ = ["TextParser", "_compact_newlines"]


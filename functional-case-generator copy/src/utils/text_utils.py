"""文本处理通用工具。"""

import re


def normalize_snippet(text: str) -> str:
    """
    标准化文本片段，用于去重比较。
    
    Args:
        text: 原始文本
        
    Returns:
        标准化后的文本（小写，多个空白字符压缩为单个空格）
    """
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def process_content_newlines(content: str) -> str:
    """
    处理文档内容中的换行符，将转义的换行符（如 \\n）转换为实际的换行符，
    并统一处理多个连续的换行符和空白字符。
    
    例如：
    - "模块标题\\n 文件" -> "模块标题\n文件"（实际换行）
    - "模块标题\n\n\n 文件" -> "模块标题\n\n文件"（统一处理）
    
    Args:
        content: 原始文档内容
        
    Returns:
        处理后的内容，包含实际的换行符，多个连续换行符已统一处理
    """
    if not content:
        return content
    
    # 第一步：将字符串中的转义字符转换为实际的字符
    if "\\n" in content or "\\r" in content or "\\t" in content:
        content = content.replace("\\n", "\n")
        content = content.replace("\\r", "\r")
        content = content.replace("\\t", "\t")
        content = content.replace("\\\\", "\\")
    
    # 处理 Windows 风格的换行符（\r\n）
    content = content.replace("\r\n", "\n")
    
    # 第二步：统一处理多个连续的换行符和空白字符
    # 将多个连续的空白字符（空格、制表符等）压缩为单个空格
    content = re.sub(r"[ \t]*\n[ \t]*", "\n", content)
    
    # 将多个连续的换行符压缩为最多两个换行符
    content = re.sub(r"\n{3,}", "\n\n", content)
    
    # 将行内的多个连续空白字符压缩为单个空格
    lines = content.split("\n")
    processed_lines = []
    for line in lines:
        processed_line = re.sub(r"[ \t]+", " ", line)
        processed_lines.append(processed_line)
    content = "\n".join(processed_lines)
    
    # 再次压缩多个连续的换行符
    content = re.sub(r"\n{3,}", "\n\n", content)
    
    # 清理开头和结尾的空白字符和换行符
    content = content.strip()
    
    return content


"""内容压缩工具：控制传给 LLM 的 prompt 体积。"""

from typing import Optional, Tuple
import re


class ContentCompressor:
    DEFAULT_MAX_PROMPT_LENGTH = 100000
    DEFAULT_MAX_KB_LENGTH = 5000
    DEFAULT_MAX_REFERENCE_LENGTH = 3000

    def __init__(
        self,
        max_prompt_length: int = DEFAULT_MAX_PROMPT_LENGTH,
        max_kb_length: int = DEFAULT_MAX_KB_LENGTH,
        max_reference_length: int = DEFAULT_MAX_REFERENCE_LENGTH,
    ):
        self.max_prompt_length = max_prompt_length
        self.max_kb_length = max_kb_length
        self.max_reference_length = max_reference_length

    def compact(
        self,
        answer: str,
        context: str,
        content: str,
        reference_content: str = "",
    ) -> Tuple[str, str, str, str]:
        answer, context, content, reference_content = self.clear(
            answer, context, content, reference_content
        )
        estimated_length = len(answer) + len(context) + len(content) + len(reference_content)
        if estimated_length <= self.max_prompt_length:
            return answer, context, content, reference_content

        print(f"⚠️ 内容过长（{estimated_length} 字符），开始压缩...")
        if len(reference_content) > self.max_reference_length:
            reference_content = self._truncate_content(
                reference_content, self.max_reference_length, label="参考内容"
            )
        if len(answer) > self.max_kb_length:
            answer = self._truncate_content(answer, self.max_kb_length, label="知识库内容")

        current_length = len(answer) + len(context) + len(content) + len(reference_content)
        if current_length > self.max_prompt_length and len(context) > 1000:
            context = self._truncate_content(context, 1000, label="知识库来源")

        current_length = len(answer) + len(context) + len(content) + len(reference_content)
        if current_length > self.max_prompt_length:
            excess = current_length - self.max_prompt_length
            if len(content) > excess:
                max_content_length = len(content) - excess + 5000
                content = self._truncate_content(
                    content, max_content_length, label="核心需求内容", preserve_structure=True
                )

        final_length = len(answer) + len(context) + len(content) + len(reference_content)
        print(f"✅ 压缩完成，最终长度: {final_length} 字符")
        return answer, context, content, reference_content

    def clear(
        self,
        answer: str,
        context: str,
        content: str,
        reference_content: str = "",
    ) -> Tuple[str, str, str, str]:
        answer = answer.strip() if answer else ""
        context = context.strip() if context else ""
        content = content.strip() if content else ""
        reference_content = reference_content.strip() if reference_content else ""
        if "抱歉，未找到与您的问题相关的文档内容" in answer:
            answer = ""
        if "(未检索到相关内容)" in context:
            context = ""
        return (
            self._remove_excessive_newlines(answer),
            self._remove_excessive_newlines(context),
            self._remove_excessive_newlines(content),
            self._remove_excessive_newlines(reference_content),
        )

    def _truncate_content(
        self,
        content: str,
        max_length: int,
        label: str = "内容",
        preserve_structure: bool = False,
    ) -> str:
        if len(content) <= max_length:
            return content
        original_length = len(content)
        if preserve_structure:
            truncated = content[:max_length]
            last_newline = truncated.rfind("\n\n")
            if last_newline > max_length * 0.8:
                truncated = truncated[:last_newline]
            truncated += f"\n\n...（内容已截断，原始长度: {original_length} 字符）"
        else:
            truncated = content[:max_length] + f"...（已截断，原始长度: {original_length} 字符）"
        print(f"  📉 {label}: {original_length} → {len(truncated)} 字符")
        return truncated

    def _remove_excessive_newlines(self, content: str) -> str:
        if not content:
            return content
        return re.sub(r"\n{3,}", "\n\n", content)


def compact_prompt_content(
    answer: str,
    context: str,
    content: str,
    reference_content: str = "",
    max_prompt_length: Optional[int] = None,
) -> Tuple[str, str, str, str]:
    compressor = ContentCompressor(
        max_prompt_length=max_prompt_length or ContentCompressor.DEFAULT_MAX_PROMPT_LENGTH
    )
    return compressor.compact(answer, context, content, reference_content)


def clear_prompt_content(
    answer: str,
    context: str,
    content: str,
    reference_content: str = "",
) -> Tuple[str, str, str, str]:
    return ContentCompressor().clear(answer, context, content, reference_content)

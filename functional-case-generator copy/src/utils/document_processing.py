"""文档处理模块。"""
import re
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.documents import Document

from src.utils.document_utils import load_xmind_full_content
from src.utils.text_utils import normalize_snippet
from src.utils.metadata_utils import pick_newer


def _load_requirement_filtering_settings() -> Dict[str, List[str]]:
    """统一加载章节过滤配置，避免多处默认值漂移。"""
    from src.utils.config import load_settings

    settings = load_settings().get("requirement_filtering", {})
    return {
        "core_section_indicators": settings.get(
            "core_section_indicators",
            ["产品需求详述", "产品需求详细说明"],
        ),
        "reference_section_indicators": settings.get(
            "reference_section_indicators",
            ["概述", "背景", "用户描述", "全局说明", "产品架构", "系统角色", "数据需求", "风险分析", "验收指标", "性能", "安全", "名词解释"],
        ),
        "invalid_section_indicators": settings.get(
            "invalid_section_indicators",
            ["目录", "修订记录", "文档状态", "待完善", "待优化", "待补充", "待定", "补充说明", "相关文档", "附录", "参考资料"],
        ),
        "other_main_sections": settings.get(
            "other_main_sections",
            ["数据需求", "风险分析", "验收指标", "性能", "安全", "补充说明", "待完善"],
        ),
    }


def _is_named_section_title(line_stripped: str, indicator: str) -> bool:
    """判断一行是否可视为某个章节标题（降低正文误判）。"""
    return (
        line_stripped == indicator
        or line_stripped.startswith(indicator + " ")
        or line_stripped.startswith(indicator + "：")
        or line_stripped.startswith(indicator + ":")
        or (
            len(line_stripped) <= 15
            and (line_stripped.startswith(indicator) or line_stripped.endswith(indicator))
        )
    )


def _parse_section_heading(line: str) -> tuple[bool, int, str, str]:
    """
    解析章节标题：
    返回 (是否标题, 层级, 标题文本, 去掉 markdown 前缀后的原始行)。
    """
    line_stripped = line.strip()
    if not line_stripped:
        return False, 0, "", ""

    if line_stripped.startswith("#"):
        level = len(line) - len(line.lstrip("#"))
        title = line_stripped.lstrip("#").strip()
        normalized = re.sub(r"^#+\s*", "", line_stripped)
        return True, level, title, normalized

    if re.match(r"^\d+[\.、]?\s*", line_stripped):
        match = re.match(r"^(\d+(?:\.\d+)*[\.、]?\s*)(.+)", line_stripped)
        if match:
            number_str = match.group(1).strip()
            level = number_str.count(".") + 1
            title = match.group(2).strip()
            return True, level, title, line_stripped
    return False, 0, "", ""




def consolidate_docs(docs: List) -> List[Dict[str, Any]]:
    """
    合并和去重文档，确保重复内容被去除。

    去重策略：
    1. 第一层：按 source 和 content_key 分组（处理同一文档的多个版本）
    2. 第二层：按 source + normalized 内容去重（去除同一文档内的重复内容）
    3. 不同文档类型的内容不会被去重，确保每个文档类型都有内容被保留
    4. 优先保留版本更新的文档
    """
    import logging
    logger = logging.getLogger(__name__)

    logger.info(f"consolidate_docs: 输入 {len(docs)} 个文档")

    grouped: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    for doc in docs:
        snippet_raw = doc.page_content.strip()
        norm = normalize_snippet(snippet_raw)
        source = doc.metadata.get("source", "unknown")
        version = str(
            doc.metadata.get("version")
            or doc.metadata.get("updated_at")
            or doc.metadata.get("revision")
            or ""
        )
        content_key = doc.metadata.get("content_key") or f"{source}:{norm[:200]}"
        payload = {
            "source": source,
            "snippet": snippet_raw,
            "normalized": norm,
            "version": version,
            "category_path": doc.metadata.get("category_path", ""),
        }
        existing = grouped.get(content_key)
        if existing is None or pick_newer(existing["version"], version):
            grouped[content_key] = payload

    logger.info(f"consolidate_docs: 第一层分组后有 {len(grouped)} 个文档")

    unique_payloads = []
    seen_source_norms: Dict[str, set] = {}
    duplicate_count = 0

    for payload in grouped.values():
        source = payload["source"]
        norm_key = payload["normalized"]

        if source not in seen_source_norms:
            seen_source_norms[source] = set()

        if norm_key in seen_source_norms[source]:
            duplicate_count += 1
            logger.debug(f"跳过重复内容: source={source}, content_preview={payload['snippet'][:50]}...")
            continue

        seen_source_norms[source].add(norm_key)
        unique_payloads.append(payload)

    logger.info(f"consolidate_docs: 去重后剩余 {len(unique_payloads)} 个文档，去除了 {duplicate_count} 个重复内容")

    return unique_payloads


def merge_document_fragments(
    selected_docs: List[Tuple[Any, float]]
) -> List[Tuple[Any, float]]:
    """
    合并同一文档的多个片段为一个文档，分段返回。

    如果同一个文档（source相同）有多个片段都包含query的核心关键词，
    将这些片段合并到一个文档中，用分隔符分段。

    对于 xmind 文件，如果内容不完整（只有标题），会重新加载完整内容。

    Args:
        selected_docs: 选定的文档列表，每个元素是 (doc, score) 元组

    Returns:
        合并后的文档列表，每个文档只出现一次，包含所有相关片段
    """
    import logging
    logger = logging.getLogger(__name__)

    logger.info(f"merge_document_fragments: 输入 {len(selected_docs)} 个文档")

    docs_by_source: Dict[str, List[Tuple[Any, float]]] = {}

    for doc, score in selected_docs:
        source = doc.metadata.get("source", "unknown")
        if source not in docs_by_source:
            docs_by_source[source] = []
        docs_by_source[source].append((doc, score))

    logger.info(f"merge_document_fragments: 按 source 分组后有 {len(docs_by_source)} 个不同的 source")

    merged_docs = []
    SEGMENT_SEPARATOR = "\n\n---片段分隔---\n\n"

    for source, doc_list in docs_by_source.items():
        if len(doc_list) == 1:
            doc, score = doc_list[0]
            content = doc.page_content.strip()

            if source.lower().endswith(".xmind"):
                if content.startswith("【导图】") and (
                    len(content) < 50 or content.count("\n") < 2
                ):
                    full_content = load_xmind_full_content(source)
                    if full_content:
                        merged_doc = Document(
                            page_content=full_content,
                            metadata=doc.metadata.copy()
                        )
                        merged_docs.append((merged_doc, score))
                        continue

            merged_docs.append(doc_list[0])
        else:
            doc_list.sort(key=lambda x: x[1], reverse=True)

            is_xmind = source.lower().endswith(".xmind")

            merged_contents = []
            max_score = doc_list[0][1]
            category = None
            category_path = None

            for doc, score in doc_list:
                content = doc.page_content.strip()
                if content:
                    merged_contents.append(content)

                if category is None:
                    category = doc.metadata.get("category")
                if category_path is None:
                    category_path = doc.metadata.get("category_path")

            if is_xmind:
                full_content = load_xmind_full_content(source)
                if full_content:
                    merged_content = full_content
                    if len(merged_contents) > 1:
                        merged_content += "\n\n---以下是从向量库中检索到的相关片段---\n\n"
                        merged_content += SEGMENT_SEPARATOR.join(merged_contents)
                else:
                    merged_content = SEGMENT_SEPARATOR.join(merged_contents)
            else:
                merged_content = SEGMENT_SEPARATOR.join(merged_contents)

            first_doc = doc_list[0][0]
            merged_doc = Document(
                page_content=merged_content,
                metadata=first_doc.metadata.copy()
            )

            merged_docs.append((merged_doc, max_score))

    logger.info(f"merge_document_fragments: 合并后返回 {len(merged_docs)} 个文档")

    return merged_docs


def extract_requirement_sections_002(content: str) -> str:
    """
    从需求文档内容中提取特定章节及其子章节的内容。

    只提取以下章节及其子章节：
    - 产品需求详述

    支持多种章节标题格式：
    1. Markdown 格式：以 # 开头（如 # 产品需求详述）
    2. 纯标题格式：直接是章节名称（如 产品需求详述）
    3. 带编号格式：数字编号（如 1. 产品需求详述、1.1 产品需求详述）
    4. 中文编号格式：中文编号（如 一、产品需求详述、（一）产品需求详述）

    Args:
        content: 原始文档内容

    Returns:
        提取后的内容，只包含允许的章节及其子章节
    """
    import logging
    import re
    logger = logging.getLogger(__name__)

    if not content:
        return content

    allowed_sections = [
        "产品需求详述",
    ]

    lines = content.split("\n")
    extracted_lines = []
    in_allowed_section = False
    allowed_section_start_level = 0

    def is_section_title(line: str) -> tuple[bool, int, str]:
        """
        判断是否是章节标题，返回 (是否是标题, 层级, 标题文本)
        层级：1=一级标题，2=二级标题，以此类推
        """
        line_stripped = line.strip()
        if not line_stripped:
            return False, 0, ""

        # 1. Markdown 格式：以 # 开头
        if line_stripped.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = line_stripped.lstrip("#").strip()
            return True, level, title

        # 2. 带编号格式：数字编号（如 1. 或 1.1 或 1.1.1）
        match = re.match(r'^(\d+(?:\.\d+)*)\s*[\.、]\s*(.+)', line_stripped)
        if match:
            numbers = match.group(1).split('.')
            level = len(numbers)
            title = match.group(2).strip()
            return True, level, title

        # 3. 中文编号格式：一、二、三、或（一）、（二）等
        chinese_match = re.match(r'^[（(]?[一二三四五六七八九十]+[）)]?\s*[、.]\s*(.+)', line_stripped)
        if chinese_match:
            title = chinese_match.group(1).strip()
            # 简单判断层级：如果包含括号可能是二级标题
            level = 2 if ('（' in line_stripped or '(' in line_stripped) else 1
            return True, level, title

        # 4. 纯标题格式：检查是否是允许的章节名称（且该行较短，可能是标题）
        # 如果行长度较短（<50字符）且包含允许的章节名称，可能是标题
        if len(line_stripped) < 50:
            for allowed in allowed_sections:
                if allowed in line_stripped:
                    # 检查是否可能是标题（不包含太多标点符号，或者以标点结尾）
                    if (line_stripped == allowed or
                        line_stripped.endswith(('：', ':', '。', '.')) or
                        re.match(r'^[^\s]+\s*[：:。.]?\s*$', line_stripped)):
                        return True, 1, line_stripped

        return False, 0, ""

    def is_other_section_title(line: str) -> bool:
        """判断是否是其他章节标题（不是允许的章节）"""
        is_title, level, title = is_section_title(line)
        if not is_title:
            return False

        # 检查是否包含其他常见章节标题
        other_sections = [
            "概述", "背景", "目标", "范围", "术语", "参考资料",
            "功能需求", "非功能需求", "验收标准", "附录",
            "版本历史", "变更记录", "目录"
        ]

        # 如果标题中包含其他章节名称，且不包含允许的章节名称
        for other in other_sections:
            if other in title:
                return not any(allowed in title for allowed in allowed_sections)

        return False

    for i, line in enumerate(lines):
        line_stripped = line.strip()

        if not line_stripped:
            if in_allowed_section:
                extracted_lines.append(line)
            continue

        # 检查是否是章节标题
        is_title, level, title = is_section_title(line)

        if is_title:
            # 检查是否是允许的章节
            is_allowed = any(allowed in title for allowed in allowed_sections)

            if is_allowed:
                in_allowed_section = True
                allowed_section_start_level = level
                extracted_lines.append(line)
            elif in_allowed_section:
                # 如果当前在允许的章节内，检查是否是子章节
                if level > allowed_section_start_level:
                    # 是子章节，继续提取
                    extracted_lines.append(line)
                else:
                    # 是同级或更高级的章节，停止提取
                    in_allowed_section = False
            else:
                # 检查是否是其他章节标题（会停止提取）
                if is_other_section_title(line):
                    in_allowed_section = False
                elif in_allowed_section:
                    # 可能是子章节，继续提取
                    extracted_lines.append(line)
        elif in_allowed_section:
            # 在允许的章节内，提取内容
            extracted_lines.append(line)

    extracted_content = "\n".join(extracted_lines)

    if extracted_content.strip():
        logger.info(f"提取到内容，原始长度={len(content)}, 提取后长度={len(extracted_content)}")
        return extracted_content
    else:
        logger.info("未提取到允许的章节内容")
        return ""


def process_requirement_documents(
    merged_docs: List[Tuple[Any, float]],
    question: str,
    category: Optional[str],
    category_path: Optional[str]
) -> List[Tuple[Any, float]]:
    """
    处理需求文档，提取特定章节内容。

    Returns:
        处理后的文档列表
    """
    import logging
    logger = logging.getLogger(__name__)

    is_requirement_doc_query_by_params = (
        (category_path and "需求文档" in str(category_path)) or
        (category and "需求文档" in str(category)) or
        "需求文档" in question.lower()
    )

    has_requirement_docs = any(
        "需求文档" in str(doc.metadata.get("category_path", ""))
        for doc, _ in merged_docs
    )

    is_requirement_doc_query = is_requirement_doc_query_by_params or has_requirement_docs

    if not is_requirement_doc_query:
        return merged_docs

    logger.info(f"检测到需求文档，将提取文档中的产品需求详述章节内容")

    filtered_merged_docs = []
    for doc, score in merged_docs:
        doc_category_path = str(doc.metadata.get("category_path", ""))
        source = doc.metadata.get("source", "")
        is_xmind = source.lower().endswith(".xmind") if source else False

        if "需求文档" in doc_category_path:
            # xmind 格式走 xmind 格式的特殊处理，其他格式走通用的处理
            if is_xmind:
                # xmind 文件不进行章节提取，直接保留
                filtered_merged_docs.append((doc, score))
            else:
                # 其他格式（docx、pdf、md等）走通用的章节提取处理
                if "---片段分隔---" in doc.page_content:
                    segments = doc.page_content.split("\n\n---片段分隔---\n\n")
                    extracted_segments = []
                    for segment in segments:
                        extracted_segment = extract_requirement_sections(segment)
                        if extracted_segment:
                            extracted_segments.append(extracted_segment)
                        else:
                            # 如果提取失败，保留原始片段内容
                            extracted_segments.append(segment)

                    if extracted_segments:
                        extracted_content = "\n\n---片段分隔---\n\n".join(extracted_segments)
                        filtered_doc = Document(
                            page_content=extracted_content,
                            metadata=doc.metadata.copy()
                        )
                        filtered_merged_docs.append((filtered_doc, score))
                else:
                    # 尝试分离核心内容和参考内容
                    separated = split_core_and_reference_content(doc.page_content)
                    core_content = separated.get("core_content", "")
                    reference_content = separated.get("reference_content", "")
                    
                    # 如果分离失败，回退到原来的提取方法
                    if not core_content:
                        core_content = extract_requirement_sections(doc.page_content)
                    
                    if core_content:
                        # 提取成功，使用核心内容，并将参考内容存储在metadata中
                        new_metadata = doc.metadata.copy()
                        if reference_content:
                            new_metadata["reference_content"] = reference_content
                        filtered_doc = Document(
                            page_content=core_content,
                            metadata=new_metadata
                        )
                        filtered_merged_docs.append((filtered_doc, score))
                    else:
                        # 提取失败，保留原始内容（可能是格式不支持或没有目标章节）
                        logger.debug(f"需求文档内容提取失败，保留原始内容: {source}")
                        filtered_merged_docs.append((doc, score))
        else:
            filtered_merged_docs.append((doc, score))

    logger.info(f"内容过滤后剩余 {len(filtered_merged_docs)} 个文档")
    return filtered_merged_docs


def extract_requirement_sections(content: str) -> str:
    """
    功能：抽取需求文档功能大项
    优化：为二级标题添加三个#号前缀，使用更宽松的正则表达式
    增强：过滤无效内容（目录、待完善、待优化等），从配置文件读取关键词
    """
    if not content:
        return content

    filtering_settings = _load_requirement_filtering_settings()
    target_indicators = filtering_settings["core_section_indicators"]
    invalid_section_indicators = filtering_settings["invalid_section_indicators"]
    other_main_sections = filtering_settings["other_main_sections"]

    lines = content.split("\n")
    extracted_lines = []
    in_target_section = False
    current_target_prefix = None
    # 记录最近遇到的二级标题编号，用于判断后续的 3.1 标题 是否是三级标题
    last_level2_number = None

    for line in lines:
        line_stripped = line.strip()
        
        # 跳过空行（在目标章节内时保留）
        if not line_stripped:
            if in_target_section:
                extracted_lines.append(line)
            continue

        # 检查是否是无效章节标题
        # 使用精确匹配：只匹配真正的章节标题，避免误判普通文本
        # 检查条件：
        # 1. 完全等于标识
        # 2. 以标识开头，后面跟空格、冒号或中文冒号（作为章节标题）
        # 3. 行长度很短（<=15字符）且以标识开头或结尾（简短的章节标题，如"目录"、"附录"等）
        is_invalid_section = any(
            _is_named_section_title(line_stripped, indicator)
            for indicator in invalid_section_indicators
        )
        
        # 如果是无效章节，跳过整个章节
        if is_invalid_section:
            if in_target_section:
                in_target_section = False
            continue

        # 检测是否进入目标章节
        if any(indicator in line_stripped for indicator in target_indicators):
            in_target_section = True
            heading_info = _parse_section_heading(line)
            normalized_heading_line = heading_info[3]
            prefix_match = re.match(r"^(\d+)(?:[\.、]\s*|\s+)", normalized_heading_line)
            current_target_prefix = prefix_match.group(1) if prefix_match else None
            extracted_lines.append(line)
            continue

        # 检测是否离开目标章节（动态前缀判断，不再硬编码 4-9）
        if in_target_section:
            heading_info = _parse_section_heading(line)
            is_heading = heading_info[0]
            normalized_heading_line = heading_info[3] if is_heading else ""
            number_match = re.match(r"^(\d+)(?:[\.、]\s*|\s+)", normalized_heading_line)
            if number_match:
                heading_prefix = number_match.group(1)
                if current_target_prefix and heading_prefix != current_target_prefix:
                    is_other_section = any(
                        _is_named_section_title(line_stripped, section) or section in line_stripped
                        for section in other_main_sections
                    )
                    if is_other_section:
                        in_target_section = False
                        current_target_prefix = None
                        continue

        if in_target_section:
            # 首先检查是否是三级标题（完整格式：3.1.1 或 不完整格式：3.1.）
            level3_pattern = r'^(\d+\.\d+\.\d+)\s+.*'
            # 不完整格式：3.1. 标题（点号后面有空格，然后是标题）
            incomplete_level3_pattern = r'^(\d+\.\d+)\.\s+(.+)$'
            level3_match = re.match(level3_pattern, line_stripped)
            incomplete_level3_match = re.match(incomplete_level3_pattern, line_stripped)
            if level3_match or incomplete_level3_match:
                # 三级标题不添加###前缀，直接保留
                extracted_lines.append(line)
                # 更新最近的三级标题编号
                match = re.match(r'^(\d+\.\d+)', line_stripped)
                if match:
                    last_level2_number = match.group(1)
            else:
                # 检查是否是特殊格式的三级标题：3.1 标题（缺少第三个数字）
                # 如果前面已经有该二级标题下的三级标题（如 3.1.1、3.1.2），
                # 且当前行是 3.1 标题 格式，则视为三级标题
                special_level3_pattern = r'^(\d+\.\d+)\s+(.+)$'
                special_match = re.match(special_level3_pattern, line_stripped)
                if special_match:
                    current_number = special_match.group(1)
                    # 检查前面是否已经有该编号下的三级标题（3.1.1、3.1.2 或 3.1.）
                    has_level3_before = False
                    for prev_line in extracted_lines[-20:]:  # 检查最近20行
                        prev_stripped = prev_line.strip().lstrip('#').strip()
                        # 检查是否是 3.1.x 格式的三级标题
                        if re.match(rf'^{re.escape(current_number)}\.\d+\s+', prev_stripped) or \
                           re.match(rf'^{re.escape(current_number)}\.\s+', prev_stripped):
                            has_level3_before = True
                            break
                    if has_level3_before:
                        # 视为三级标题（不完整格式），不添加###前缀
                        extracted_lines.append(line)
                        # 更新最近的三级标题编号
                        last_level2_number = current_number
                        continue
                
                # 识别二级标题（如3.2、3.8等格式）且后面有内容
                # 匹配格式：数字点数字 + 空格 + 任意内容（但不包括三级标题格式）
                # 注意：使用负向前瞻确保不匹配三级标题（3.1.1 或 3.1.）
                pattern = r'^(\d+\.\d+)(?!\.\d)(?!\.\s)\s+.*'
                if re.match(pattern, line_stripped):
                    # 添加三个#号前缀
                    modified_line = '### ' + line_stripped
                    extracted_lines.append(modified_line)
                    # 更新最近的二级标题编号
                    match = re.match(r'^(\d+\.\d+)', line_stripped)
                    if match:
                        last_level2_number = match.group(1)
                else:
                    extracted_lines.append(line)

    return "\n".join(extracted_lines)


def split_core_and_reference_content(content: str) -> Dict[str, str]:
    """
    将需求文档内容分为核心内容和参考内容两部分。
    
    Args:
        content: 原始文档内容
        
    Returns:
        Dict包含两个键：
        - "core_content": 核心内容（产品需求详述章节），用于生成测试用例
        - "reference_content": 参考内容（其他章节），作为prompt的上下文参考
    """
    if not content:
        return {"core_content": "", "reference_content": ""}
    
    filtering_settings = _load_requirement_filtering_settings()
    core_section_indicators = filtering_settings["core_section_indicators"]
    reference_section_indicators = filtering_settings["reference_section_indicators"]
    invalid_section_indicators = filtering_settings["invalid_section_indicators"]
    
    lines = content.split("\n")
    core_lines = []
    reference_lines = []
    
    in_core_section = False
    in_reference_section = False
    current_core_prefix = None
    
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        
        # 跳过空行（根据当前状态决定保留到哪部分）
        if not line_stripped:
            if in_core_section:
                core_lines.append(line)
            elif in_reference_section:
                reference_lines.append(line)
            continue
        
        # 检查是否是章节标题（Markdown格式或编号格式）
        is_section_title, section_level, section_title, normalized_heading_line = _parse_section_heading(line)
        
        if is_section_title:
            # 检查是否是核心章节
            is_core = any(indicator in section_title for indicator in core_section_indicators)
            # 检查是否是参考章节
            is_reference = any(indicator in section_title for indicator in reference_section_indicators)
            # 检查是否是无效章节
            is_invalid = any(indicator in section_title for indicator in invalid_section_indicators)
            
            if is_invalid:
                # 无效章节，完全跳过
                in_core_section = False
                in_reference_section = False
                continue
            elif is_core:
                # 进入核心章节
                in_core_section = True
                in_reference_section = False
                # 记录当前核心章节编号前缀（如 3、4），用于识别其子章节
                # 兼容 Markdown 标题（如 "## 4 产品需求详述"）和纯编号行（如 "4. 产品需求详述"）
                core_match = re.match(r'^(\d+)(?:[\.、]\s*|\s+)', normalized_heading_line)
                current_core_prefix = core_match.group(1) if core_match else None
                core_lines.append(line)
            elif is_reference:
                # 进入参考章节
                in_core_section = False
                in_reference_section = True
                current_core_prefix = None
                reference_lines.append(line)
            else:
                # 其他章节，根据层级判断
                # 如果当前在核心章节内，且是子章节（层级更深），继续核心章节
                if in_core_section:
                    # 检查是否是核心章节的子章节（如 3.1/4.1 等），不再硬编码“3”
                    if current_core_prefix and re.match(rf'^{re.escape(current_core_prefix)}\.\d+', normalized_heading_line):
                        core_lines.append(line)
                        continue
                    else:
                        # 遇到其他主要章节，结束核心章节
                        in_core_section = False
                        current_core_prefix = None
                # 如果当前在参考章节内，且是子章节，继续参考章节
                elif in_reference_section:
                    reference_lines.append(line)
        else:
            # 非标题行，根据当前状态添加到对应部分
            if in_core_section:
                core_lines.append(line)
            elif in_reference_section:
                reference_lines.append(line)
    
    core_content = "\n".join(core_lines).strip()
    reference_content = "\n".join(reference_lines).strip()
    
    return {
        "core_content": core_content,
        "reference_content": reference_content
    }


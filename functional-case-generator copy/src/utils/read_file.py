import json
import os
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# textract 在 Python 3.11 下不兼容，改为可选导入
try:
    import textract  # 支持读取.doc/.docx等多种格式
    TEXTRACT_AVAILABLE = True
except ImportError:
    TEXTRACT_AVAILABLE = False

from src.analysis import DocumentAnalyzer
from src.utils.functional_case_markdown import (
    analyze_functional_case_markdown,
    postprocess_merged_functional_case_body,
)
from src.utils.requirement_structuring import (
    build_feature_scenario_plan,
    extract_module_capabilities,
    extract_prd_constraints,
    format_constraints_for_prompt,
    trim_excess_cases_in_block,
)
from src.utils.prd_testable_items import (
    build_prd_item_index,
    compute_trim_budget_from_items,
    extract_testable_items_from_module,
)
from src.utils.case_validation import (
    build_on_demand_reference,
    extract_prd_h3_whitelist,
    feature_point_hits_whitelist,
    trim_merged_by_module_budget,
    validate_and_filter_merged_cases,
)
from src.utils.feature_granularity import balance_processing_units, load_granularity_settings
from src.utils.prd_normalizer import (
    build_module_title_map,
    extract_prd_module_titles,
    normalize_prd_for_generation,
)
from src.utils.case_merge import (
    dedupe_markdown_cases,
    merge_feature_results_by_module,
    normalize_feature_points_in_document,
    reorganize_merged_markdown,
    strip_llm_meta_blocks,
)
from src.utils.memory_pressure import apply_memory_efficient_runtime, release_gc
from src.utils.test_point_planner import (
    build_test_point_plan,
    rebuild_hierarchy_markdown,
    render_test_point_plan,
)
from src.utils.case_format_normalize import normalize_case_document

_CASE_ID_LABEL_RE = r"(?:用例ID|用例Id|用例id|用例编号|ID)"
_CASE_ID_VALUE_RE = re.compile(rf"{_CASE_ID_LABEL_RE}\s*[：:]\s*(.+)")
_CASE_ID_MARKER_RE = re.compile(rf"{_CASE_ID_LABEL_RE}\s*[：:]")


def _compact_newlines(text: str) -> str:
    """Normalize newlines and drop redundant blank lines."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = text.split("\n")
    compact_lines = []
    prev_blank = False
    for line in lines:
        is_blank = line.strip() == ""
        if is_blank and prev_blank:
            continue  # skip consecutive blank lines
        compact_lines.append(line.rstrip())
        prev_blank = is_blank
    return "\n".join(compact_lines).strip()


def _extract_case_ids(text: str) -> List[str]:
    return [m.strip() for m in _CASE_ID_VALUE_RE.findall(text or "") if m.strip()]


def _contains_case_id_marker(text: str) -> bool:
    return bool(_CASE_ID_MARKER_RE.search(text or ""))


def _canonical_module_title(feature: str) -> str:
    """去掉分片后缀，还原 PRD 模块标题。"""
    return re.sub(r"（\d+/\d+）$", "", (feature or "").strip()).strip()


def resolve_versioned_output_path(dest_file: str, versioned: bool = True) -> str:
    """
    为输出路径追加时间戳，避免覆盖历史用例文件。
    例：docs/foo_测试用例.md → docs/foo_测试用例_20260603_143052.md
    """
    if not dest_file or not versioned:
        return dest_file
    from datetime import datetime

    base, ext = os.path.splitext(dest_file)
    if not ext:
        ext = ".xmind"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{base}_{ts}{ext}"


def is_versioned_output_path(dest_file: str) -> bool:
    """是否已是带时间戳的版本化输出路径。"""
    return bool(re.search(r"_\d{8}_\d{6}\.(?:md|xmind)$", dest_file or "", re.I))

def _extract_feature_points(text: str) -> List[str]:
    return [
        m.strip()
        for m in re.findall(r"功能点[：:]\s*(.+)", text or "")
        if m.strip()
    ]


def _extract_prd_heading_whitelist(md_content: str) -> set:
    headings = set()
    for raw in (md_content or "").splitlines():
        s = raw.strip()
        m = re.match(r"^#{1,6}\s+(.+)$", s)
        if m:
            headings.add(m.group(1).strip())
    return headings


def _count_near_duplicate_steps(step_lines: List[str], similarity_threshold: float = 0.9) -> int:
    """
    统计近似重复步骤数量（轻量语义近似，避免仅靠完全相等）。
    """
    normalized = []
    for line in step_lines:
        s = re.sub(r"^\s*[-*•\d\.、\(\)（）]+\s*", "", line.strip())
        s = re.sub(r"\s+", "", s)
        if s:
            normalized.append(s)

    # 避免 O(n^2) 过大：仅对前 400 条做近似比对，足够用于触发判断
    normalized = normalized[:400]
    dup_count = 0
    for i in range(len(normalized)):
        for j in range(i + 1, len(normalized)):
            if SequenceMatcher(None, normalized[i], normalized[j]).ratio() >= similarity_threshold:
                dup_count += 1
                break
    return dup_count


def _count_lifecycle_order_violations(case_ids: List[str]) -> int:
    """
    基于用例ID关键词做轻量生命周期顺序校验：
    新建/创建 -> 编辑/修改 -> 查询/搜索 -> 状态类 -> 删除
    """
    if not case_ids:
        return 0
    stage_map = [
        (0, ["新建", "创建", "新增", "添加"]),
        (1, ["编辑", "修改", "更新"]),
        (2, ["查询", "搜索", "检索", "查看"]),
        (3, ["发布", "上线", "下线", "启用", "停用", "状态"]),
        (4, ["删除", "移除", "注销"]),
    ]

    stages = []
    for cid in case_ids:
        stage = None
        for idx, kws in stage_map:
            if any(k in cid for k in kws):
                stage = idx
                break
        if stage is not None:
            stages.append(stage)

    violations = 0
    for i in range(1, len(stages)):
        if stages[i] < stages[i - 1]:
            violations += 1
    return violations


def _ensure_global_case_id_uniqueness(text: str) -> Tuple[str, int]:
    """
    全局编排器基础能力：重命名重复 case_id，避免通过“删整块”丢失信息。
    返回 (修正后文本, 重命名数量)。
    """
    lines = (text or "").splitlines()
    seen = {}
    renamed = 0
    out = []

    for line in lines:
        m = _CASE_ID_VALUE_RE.search(line)
        if not m:
            out.append(line)
            continue
        case_id = m.group(1).strip()
        base_id = re.sub(r"\s*\[[^\]]+\]", "", case_id).strip()
        if base_id in seen:
            seen[base_id] += 1
            new_case_id = f"{case_id}_D{seen[base_id]}"
            start, end = m.span(1)
            line = line[:start] + new_case_id + line[end:]
            renamed += 1
        else:
            seen[base_id] = 0
        out.append(line)

    return "\n".join(out), renamed


def read_doc_file(file_path):
    """
    读取.doc/.docx文件内容
    :param file_path: 文件路径（如 "a.doc" 或 "a.docx"）
    :return: 文件文本内容，读取失败返回空字符串
    """
    # 检查文件是否存在
    if not os.path.exists(file_path):
        print(f"错误：文件 {file_path} 不存在")
        return ""

    # 检查文件格式
    if not file_path.lower().endswith((".doc", ".docx")):
        print(f"错误：{file_path} 不是.doc/.docx文件")
        return ""

    try:
        # 优先使用 textract（如果可用）
        if TEXTRACT_AVAILABLE:
            try:
                content = textract.process(file_path).decode('utf-8')
                return _compact_newlines(content)
            except Exception as e:
                print(f"textract 读取文件失败：{str(e)}，尝试使用 python-docx")
        
        # 如果 textract 不可用或失败，使用 python-docx（仅支持 .docx）
        from docx import Document
        if file_path.lower().endswith(".docx"):
            doc = Document(file_path)
            content = "\n".join([para.text for para in doc.paragraphs])
            return _compact_newlines(content)
        else:
            # .doc 文件需要 textract，如果不可用则返回错误
            if not TEXTRACT_AVAILABLE:
                print(f"错误：.doc 文件需要 textract 支持，但 textract 在 Python 3.11 下不可用")
                return ""
            return ""
    except Exception as e:
        print(f"读取文件失败：{str(e)}")
        return ""


def _docx_heading_level_from_style(style_name: str) -> Optional[int]:
    """从 Word 段落样式推断 Markdown 标题级别；无法识别返回 None。"""
    if not style_name or not str(style_name).strip():
        return None
    s = str(style_name).strip()
    m = re.match(r"^Heading\s*(\d+)\s*$", s, re.I)
    if m:
        return min(6, max(1, int(m.group(1))))
    m = re.match(r"^标题\s*(\d+)\s*$", s)
    if m:
        return min(6, max(1, int(m.group(1))))
    return None


def _docx_style_looks_like_toc(style_name: str) -> bool:
    if not style_name:
        return False
    n = style_name.strip().lower()
    if n.startswith("toc"):
        return True
    return "目录" in style_name and "内容" not in style_name


def _iter_docx_body_blocks(document) -> List[Tuple[str, object]]:
    """
    按 Word 正文流顺序产出段落与表格（与文档中排版顺序一致）。
    每项为 ('p', Paragraph) 或 ('t', Table)。
    """
    from docx.document import Document as DocxDocument
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    if not isinstance(document, DocxDocument):
        return []
    out: List[Tuple[str, object]] = []
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            out.append(("p", Paragraph(child, document)))
        elif isinstance(child, CT_Tbl):
            out.append(("t", Table(child, document)))
    return out


def _docx_table_to_markdown(table) -> str:
    """将 python-docx Table 转为 GitHub 风格 Markdown 表格。"""
    rows: List[List[str]] = []
    for row in table.rows:
        cells: List[str] = []
        for cell in row.cells:
            inner = " ".join((cell.text or "").split())
            inner = inner.replace("|", "\\|")
            cells.append(inner if inner else " ")
        rows.append(cells)
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    norm = [r + [" "] * (ncol - len(r)) for r in rows]
    lines = [
        "| " + " | ".join(norm[0]) + " |",
        "| " + " | ".join(["---"] * ncol) + " |",
    ]
    for r in norm[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines) + "\n\n"


def _docx_paragraph_to_markdown(para) -> str:
    t = (para.text or "").strip()
    if not t:
        return "\n"
    try:
        sn = para.style.name if para.style else ""
    except Exception:
        sn = ""
    level = _docx_heading_level_from_style(sn)
    if level and not _docx_style_looks_like_toc(sn):
        return ("#" * level) + " " + t + "\n\n"
    return t + "\n\n"


def read_docx_full_markdown(file_path: str) -> str:
    """
    读取 .docx：**全文**，按正文顺序保留**段落 + 表格**（表格转 Markdown）。
    不做「产品需求详述」裁剪。内嵌图片若未伴生说明文字则可能无可见文本。
    """
    if not os.path.exists(file_path):
        return ""
    if not str(file_path).lower().endswith(".docx"):
        return ""
    try:
        from docx import Document
    except ImportError:
        return ""
    try:
        doc = Document(file_path)
    except Exception:
        return ""
    parts: List[str] = []
    for kind, block in _iter_docx_body_blocks(doc):
        if kind == "p":
            parts.append(_docx_paragraph_to_markdown(block))
        else:
            parts.append(_docx_table_to_markdown(block))
    text = "".join(parts)
    return _compact_newlines(text) if text else ""


def read_md_file(file_path: str) -> str:
    """
    读取 Markdown 文件内容

    Args:
        file_path (str): Markdown 文件的路径

    Returns:
        str: Markdown 文件的内容
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        return content
    except FileNotFoundError:
        raise FileNotFoundError(f"文件未找到: {file_path}")
    except Exception as e:
        raise Exception(f"读取文件时发生错误: {str(e)}")


import re


def extract_section_content(md_content: str, section_title: str) -> str:
    """
    从Markdown内容中提取指定标题下的详细描述内容

    Args:
        md_content (str): Markdown文件的完整内容
        section_title (str): 要提取的标题名称（如"用户管理"）

    Returns:
        str: 标题下的详细描述内容
    """
    def strip_number_prefix(text: str) -> str:
        """移除标题中的编号前缀，如 '3.1.1 标题' 或 '.1 标题'"""
        return re.sub(r'^\s*\.?\d+(?:\.\d+)*\s*', '', text or '').strip()

    # 按行分割内容
    lines = md_content.split('\n')
    normalized_section_title = strip_number_prefix(section_title)
    title_variants = {section_title.strip()}
    if normalized_section_title:
        title_variants.add(normalized_section_title)

    # 查找匹配的标题
    target_line_index = -1
    target_line = None
    
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        
        # 匹配带 # 前缀的标题：## 3.1 用户管理
        if any(re.search(r'#+.*' + re.escape(title), line_stripped) for title in title_variants):
            target_line_index = i
            target_line = line_stripped
            break
        
        # 匹配不带 # 前缀的编号格式标题：3.1 用户管理 或 3.1.1 子模块 或 3.1.1.1 明细（支持空格或顿号分隔）
        # 先尝试匹配四级标题（数字.数字.数字.数字 标题）
        match = re.match(r'^(\d+\.\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
        if match:
            title_text = match.group(2).strip()
            # 去除可能的 Markdown 格式符号
            title_text = re.sub(r'^#+\s*', '', title_text).strip()
            if title_text == section_title or title_text == normalized_section_title:
                target_line_index = i
                target_line = line_stripped
                break
        
        # 再尝试匹配三级标题（数字.数字.数字 标题）
        match = re.match(r'^(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
        if match:
            title_text = match.group(2).strip()
            # 去除可能的 Markdown 格式符号
            title_text = re.sub(r'^#+\s*', '', title_text).strip()
            if title_text == section_title or title_text == normalized_section_title:
                target_line_index = i
                target_line = line_stripped
                break
        
        # 再尝试匹配二级标题（数字.数字 标题），使用负向前瞻确保只匹配二级标题
        match = re.match(r'^(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
        if match:
            title_text = match.group(2).strip()
            # 去除可能的 Markdown 格式符号
            title_text = re.sub(r'^#+\s*', '', title_text).strip()
            if title_text == section_title or title_text == normalized_section_title:
                target_line_index = i
                target_line = line_stripped
                break

    # 如果没找到标题，尝试模糊匹配（包含标题文本）
    if target_line_index == -1:
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            # 匹配带 # 前缀的标题
            if any(title in line_stripped for title in title_variants) and re.match(r'#+\s', line_stripped):
                target_line_index = i
                target_line = line_stripped
                break
            # 先尝试匹配四级标题格式（支持空格或顿号分隔）
            match = re.match(r'^(\d+\.\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
            if match:
                title_text = match.group(2).strip()
                title_text = re.sub(r'^#+\s*', '', title_text).strip()
                if section_title in title_text or normalized_section_title in title_text:
                    target_line_index = i
                    target_line = line_stripped
                    break
            # 再尝试匹配三级标题格式（支持空格或顿号分隔）
            match = re.match(r'^(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
            if match:
                title_text = match.group(2).strip()
                title_text = re.sub(r'^#+\s*', '', title_text).strip()
                if section_title in title_text or normalized_section_title in title_text:
                    target_line_index = i
                    target_line = line_stripped
                    break
            # 再尝试匹配二级标题格式（支持空格或顿号分隔）
            match = re.match(r'^(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
            if match:
                title_text = match.group(2).strip()
                title_text = re.sub(r'^#+\s*', '', title_text).strip()
                if section_title in title_text or normalized_section_title in title_text:
                    target_line_index = i
                    target_line = line_stripped
                    break

    if target_line_index == -1:
        return ""

    # 确定目标标题的级别（用于判断何时停止收集）
    # 如果目标行是带 # 前缀的，获取 # 的数量
    # 如果目标行是编号格式的，判断编号的层级（数字.数字 是二级，数字.数字.数字 是三级，数字.数字.数字.数字 是四级）
    target_number = None
    target_is_numbered = False
    
    # 检查是否是带 # 前缀的编号格式标题（如 ### 3.1 用户管理 或 #### 3.1.1 子模块 或 #### 3.1.1.1 明细）
    # 先尝试匹配四级标题格式（数字.数字.数字.数字）
    numbered_hash_match = re.match(r'^#+\s+(\d+\.\d+\.\d+\.\d+)', target_line)
    if numbered_hash_match:
        target_number = numbered_hash_match.group(1)
        target_is_numbered = True
        target_level = target_number.count('.') + 1
    else:
        # 再尝试匹配三级标题格式（数字.数字.数字）
        numbered_hash_match = re.match(r'^#+\s+(\d+\.\d+\.\d+)', target_line)
        if numbered_hash_match:
            target_number = numbered_hash_match.group(1)
            target_is_numbered = True
            target_level = target_number.count('.') + 1
        else:
            # 再尝试匹配二级标题格式（数字.数字）
            numbered_hash_match = re.match(r'^#+\s+(\d+\.\d+)(?!\.\d)', target_line)
            if numbered_hash_match:
                target_number = numbered_hash_match.group(1)
                target_is_numbered = True
                target_level = target_number.count('.') + 1
            else:
                # 检查是否是不带 # 前缀的编号格式标题（如 3.1 用户管理 或 3.1.1 子模块 或 3.1.1.1 明细，支持顿号）
                # 先尝试匹配四级标题格式（支持空格或顿号分隔）
                number_match = re.match(r'^(\d+\.\d+\.\d+\.\d+)[\s、]', target_line)
                if number_match:
                    target_number = number_match.group(1)
                    target_is_numbered = True
                    target_level = target_number.count('.') + 1
                else:
                    # 再尝试匹配三级标题格式（支持空格或顿号分隔）
                    number_match = re.match(r'^(\d+\.\d+\.\d+)[\s、]', target_line)
                    if number_match:
                        target_number = number_match.group(1)
                        target_is_numbered = True
                        target_level = target_number.count('.') + 1
                    else:
                        # 再尝试匹配二级标题格式（支持空格或顿号分隔）
                        number_match = re.match(r'^(\d+\.\d+)(?!\.\d)[\s、]', target_line)
                        if number_match:
                            target_number = number_match.group(1)
                            target_is_numbered = True
                            target_level = target_number.count('.') + 1
                        else:
                            # 带 # 前缀的非编号格式标题
                            hash_match = re.match(r'^(#+)', target_line)
                            target_level = len(hash_match.group(1)) if hash_match else 2

    # 从标题下一行开始收集内容
    content_lines = []
    for i in range(target_line_index + 1, len(lines)):
        line = lines[i]
        line_stripped = line.strip()
        
        # 检查是否遇到下一个同级或上级标题
        should_stop = False
        
        # 检查带 # 前缀的标题（包括带 ### 前缀的编号格式标题，如 ### 3.2）
        hash_match = re.match(r'^(#+)', line_stripped)
        if hash_match:
            current_level = len(hash_match.group(1))
            # 检查是否是带 # 前缀的编号格式标题（如 ### 3.2 标题 或 #### 3.1.2 标题 或 #### 3.1.1.2 调度详情）
            # 先尝试匹配四级标题格式
            numbered_hash_match = re.match(r'^#+\s+(\d+\.\d+\.\d+\.\d+)', line_stripped)
            if numbered_hash_match and target_is_numbered and target_number:
                # 如果是编号格式的标题，比较编号层级
                current_number = numbered_hash_match.group(1)
                current_level_by_number = current_number.count('.') + 1
                target_level_by_number = target_number.count('.') + 1
                # 如果遇到同级或上级编号标题，停止
                if current_level_by_number <= target_level_by_number:
                    should_stop = True
            # 再尝试匹配三级标题格式
            elif not should_stop:
                numbered_hash_match = re.match(r'^#+\s+(\d+\.\d+\.\d+)', line_stripped)
                if numbered_hash_match and target_is_numbered and target_number:
                    # 如果是编号格式的标题，比较编号层级
                    current_number = numbered_hash_match.group(1)
                    current_level_by_number = current_number.count('.') + 1
                    target_level_by_number = target_number.count('.') + 1
                    # 如果遇到同级或上级编号标题，停止
                    if current_level_by_number <= target_level_by_number:
                        should_stop = True
            # 再尝试匹配二级标题格式
            elif not should_stop:
                numbered_hash_match = re.match(r'^#+\s+(\d+\.\d+)(?!\.\d)', line_stripped)
                if numbered_hash_match and target_is_numbered and target_number:
                    # 如果是编号格式的标题，比较编号层级
                    current_number = numbered_hash_match.group(1)
                    current_level_by_number = current_number.count('.') + 1
                    target_level_by_number = target_number.count('.') + 1
                    # 如果遇到同级或上级编号标题，停止
                    if current_level_by_number <= target_level_by_number:
                        should_stop = True
            elif not target_is_numbered and current_level <= target_level:
                # 如果不是编号格式，比较 # 的数量
                should_stop = True
        
        # 检查不带 # 前缀的编号格式标题（如 3.2 标题，支持空格或顿号分隔）
        if not should_stop and target_is_numbered:
            # 首先检查是否是完整的四级标题格式（3.1.1.2 标题）
            level4_match = re.match(r'^(\d+\.\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
            if level4_match:
                current_number = level4_match.group(1)
                current_level = current_number.count('.') + 1
                # 如果是四级标题，且是同级或上级，停止
                if current_level <= target_level:
                    should_stop = True
            else:
                # 检查是否是完整的三级标题格式（3.1.3 标题）
                level3_match = re.match(r'^(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                if level3_match:
                    current_number = level3_match.group(1)
                    current_level = current_number.count('.') + 1
                    # 如果是三级标题，且是同级或上级，停止
                    if current_level <= target_level:
                        should_stop = True
                else:
                    # 检查是否是二级标题（3.2 标题，支持空格或顿号分隔）
                    number_match = re.match(r'^(\d+\.\d+)(?!\.\d)[\s、]', line_stripped)
                    if number_match:
                        current_number = number_match.group(1)
                        current_level = current_number.count('.') + 1
                        # 如果遇到同级或上级编号标题，停止
                        if current_level <= target_level:
                            should_stop = True
                    else:
                        # 检查是否是不完整编号格式的三级标题（3.1. 标题，支持顿号）
                        incomplete_match = re.match(r'^(\d+\.\d+)\.\s*[\s、]+(.+)$', line_stripped)
                        if incomplete_match:
                            incomplete_number = incomplete_match.group(1)
                            # 如果是不完整的三级标题，且是同级或上级，停止
                            # 不完整格式的三级标题（如 3.1. 标题）应该被视为三级标题
                            if incomplete_number == target_number or (target_number and incomplete_number.count('.') <= target_number.count('.')):
                                should_stop = True
        
        if should_stop:
            break
        
        # 添加非空行内容
        if line.strip():
            content_lines.append(line)

    return '\n'.join(content_lines).strip()


def get_feature_descriptions(md_content: str) -> dict:
    """
    获取所有子功能标题及其详细描述

    Args:
        md_content (str): Markdown文件的完整内容

    Returns:
        dict: 以标题为键，详细描述为值的字典
    """
    # 按行分割内容
    lines = md_content.split('\n')
    features = {}

    current_title = None
    current_content = []

    for line in lines:
        # 检查是否是标题行
        if re.match(r'#+\s', line):
            # 如果已有标题在处理，保存之前的内容
            if current_title:
                features[current_title] = '\n'.join(current_content).strip()

            # 提取新标题（去掉前面的 # 符号和编号）
            title = re.sub(r'#+\s*\d*\.*\d*\.*\s*', '', line).strip()
            current_title = title
            current_content = []
        elif current_title and line.strip():
            # 收集当前标题下的内容
            current_content.append(line)

    # 保存最后一个标题的内容
    if current_title:
        features[current_title] = '\n'.join(current_content).strip()

    return features


def extract_reference_content(md_content: str) -> str:
    """
    从Markdown内容中提取参考章节内容（概述、背景、全局说明等），作为上下文背景
    
    Args:
        md_content (str): Markdown文件的完整内容
        
    Returns:
        str: 参考章节的内容
    """
    if not md_content:
        return ""
    
    # 从配置文件读取参考章节关键词
    from src.utils.config import load_settings
    settings = load_settings().get("requirement_filtering", {})
    reference_section_indicators = settings.get("reference_section_indicators", [
        "概述", "背景", "用户描述", "全局说明", "产品架构",
        "系统角色", "数据需求", "风险分析", "验收指标",
        "性能", "安全", "名词解释"
    ])
    invalid_section_indicators = settings.get("invalid_section_indicators", [
        "目录", "修订记录", "文档状态", "待完善", "待优化",
        "待补充", "待定", "补充说明", "相关文档", "附录", "参考资料"
    ])
    core_section_indicators = settings.get("core_section_indicators", [
        "产品需求详述", "产品需求详细说明"
    ])
    
    lines = md_content.split('\n')
    reference_lines = []
    
    in_reference_section = False
    in_core_section = False
    current_section_level = 0
    
    def get_section_info(line: str) -> tuple[bool, int, str]:
        """
        检查是否是章节标题，返回 (是否是标题, 层级, 标题文本)
        层级：1=一级标题，2=二级标题，以此类推
        """
        line_stripped = line.strip()
        if not line_stripped:
            return False, 0, ""
        
        # Markdown标题格式
        if line_stripped.startswith('#'):
            level = len(line) - len(line.lstrip('#'))
            title = line_stripped.lstrip('#').strip()
            # 去掉编号（如 "1. 概述" -> "概述"）
            title_clean = re.sub(r'^\d+(?:\.\d+)*\s*[\.、]?\s*', '', title)
            return True, level, title_clean
        
        # 编号格式（如 "1. 概述" 或 "1.1 背景"）
        match = re.match(r'^(\d+(?:\.\d+)*)\s*[\.、]?\s*(.+)', line_stripped)
        if match:
            number_str = match.group(1)
            title = match.group(2).strip()
            # 计算层级（根据编号中的点数）
            level = number_str.count('.') + 1
            return True, level, title
        
        return False, 0, ""
    
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        
        # 跳过空行（在参考章节内时保留）
        if not line_stripped:
            if in_reference_section:
                reference_lines.append(line)
            continue
        
        # 检查是否是章节标题
        is_section_title, section_level, section_title = get_section_info(line)
        
        if is_section_title:
            # 检查是否是无效章节
            is_invalid = any(indicator in section_title for indicator in invalid_section_indicators)
            if is_invalid:
                in_reference_section = False
                in_core_section = False
                continue
            
            # 检查是否是核心章节
            is_core = any(indicator in section_title for indicator in core_section_indicators)
            # 检查是否是参考章节
            is_reference = any(indicator in section_title for indicator in reference_section_indicators)
            
            if is_core:
                # 进入核心章节，停止收集参考内容
                in_core_section = True
                in_reference_section = False
                current_section_level = section_level
            elif is_reference:
                # 进入参考章节
                in_reference_section = True
                in_core_section = False
                current_section_level = section_level
                reference_lines.append(line)
            elif in_reference_section:
                # 在参考章节内，检查是否是子章节
                if section_level > current_section_level:
                    # 是子章节，继续收集
                    reference_lines.append(line)
                else:
                    # 遇到同级或更高级的章节，停止收集参考内容
                    in_reference_section = False
                    # 如果这个新章节也是参考章节，则开始收集
                    if is_reference:
                        in_reference_section = True
                        current_section_level = section_level
                        reference_lines.append(line)
            elif in_core_section:
                # 在核心章节内，检查是否是子章节
                if section_level > current_section_level:
                    # 是核心章节的子章节，不收集
                    pass
                else:
                    # 遇到其他主要章节，可能开始新的参考章节
                    in_core_section = False
                    if is_reference:
                        in_reference_section = True
                        current_section_level = section_level
                        reference_lines.append(line)
            else:
                # 既不在核心章节也不在参考章节，如果遇到参考章节则开始收集
                if is_reference:
                    in_reference_section = True
                    current_section_level = section_level
                    reference_lines.append(line)
        else:
            # 非标题行，根据当前状态添加到参考内容
            if in_reference_section:
                reference_lines.append(line)
    
    reference_content = '\n'.join(reference_lines).strip()
    return reference_content


def extract_global_glossary(md_content: str, max_items: int = 30, max_chars: int = 1500) -> str:
    """
    从 PRD 中抽取可复用的全局术语（角色/状态/对象/关键枚举）供并发任务共享。
    """
    if not md_content:
        return ""

    candidates = []
    seen = set()
    lines = md_content.splitlines()

    # 1) 结构化术语：列表或普通行中的「术语: 定义 / 枚举」
    kv_pattern = re.compile(r"^\s*(?:[-*]\s*)?([^\s:：]{2,20})\s*[：:]\s*(.{2,120})$")
    for line in lines:
        m = kv_pattern.match(line.strip())
        if not m:
            continue
        term = m.group(1).strip()
        desc = m.group(2).strip()
        # 过滤明显无效 key
        if term in {"说明", "备注", "描述", "规则", "示例"}:
            continue
        normalized = f"{term}：{desc}"
        if normalized not in seen:
            seen.add(normalized)
            candidates.append(normalized)
        if len(candidates) >= max_items:
            break

    # 2) 弱结构化补充：标题中的「XX管理-XX」「XX状态」等
    heading_pattern = re.compile(r"^(#{1,4}\s+)?(\d+(?:\.\d+)*)?\s*([^\n]{2,50})$")
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("#"):
            continue
        m = heading_pattern.match(stripped)
        if not m:
            continue
        title = m.group(3).strip()
        if len(title) < 3:
            continue
        if any(k in title for k in ["角色", "状态", "类型", "权限", "管理", "配置"]):
            normalized = f"标题术语：{title}"
            if normalized not in seen:
                seen.add(normalized)
                candidates.append(normalized)
        if len(candidates) >= max_items:
            break

    if not candidates:
        return ""

    glossary = "## 全局术语约束（并发任务共享）\n" + "\n".join(f"- {item}" for item in candidates)
    if len(glossary) > max_chars:
        glossary = glossary[:max_chars].rstrip() + "\n- ...(术语已截断)"
    return glossary


def remove_duplicate_top_level_headers(markdown_content: str) -> str:
    """
    移除重复的标题和用例ID，只保留每个唯一标题/用例ID第一次出现的位置
    处理所有级别的标题（一级到六级）和用例ID
    增强：检测并跳过完全重复的用例块
    """
    import re
    
    lines = markdown_content.split('\n')
    seen_headers = {}  # 记录已见过的标题文本，key为级别，value为set
    seen_case_ids = set()  # 记录已见过的用例ID
    seen_feature_points = set()  # 记录已见过的功能点（在同一用例ID下）
    processed_lines = []
    current_case_id = None
    skip_current_case = False
    in_case_block = False
    current_case_block_lines = []  # 记录当前用例块的内容，用于检测完全重复
    
    i = 0
    while i < len(lines):
        line = lines[i]
        line_stripped = line.strip()
        
        # 检查是否是标题行（一级到六级）
        header_match = re.match(r'^(#{1,6})\s+(.+)$', line_stripped)
        if header_match:
            level = len(header_match.group(1))
            header_content = header_match.group(2).strip()
            
            # 检查是否是用例ID行（四级标题，包含"用例ID："）
            case_id_match = _CASE_ID_VALUE_RE.search(header_content)
            if case_id_match:
                case_id = case_id_match.group(1).strip()
                # 去除可能的[new]/[mod]标记进行比较
                case_id_key = re.sub(r'\s*\[(?:new|mod)\]', '', case_id, flags=re.IGNORECASE)
                
                # 检查当前用例块是否完全重复
                if current_case_block_lines:
                    case_block_text = '\n'.join(current_case_block_lines).strip()
                    # 检查最近处理的内容中是否包含相同的用例块
                    recent_text = '\n'.join(processed_lines[-100:]) if len(processed_lines) > 100 else '\n'.join(processed_lines)
                    if case_block_text and case_block_text in recent_text:
                        # 完全重复的用例块，跳过
                        current_case_block_lines = []
                        skip_current_case = True
                        current_case_id = case_id_key
                        in_case_block = True
                        i += 1
                        continue
                
                if case_id_key in seen_case_ids:
                    # 发现重复的用例ID，跳过整个用例块
                    skip_current_case = True
                    current_case_id = case_id_key
                    in_case_block = True
                    current_case_block_lines = []
                    i += 1
                    continue
                else:
                    # 新的用例ID，重置状态
                    seen_case_ids.add(case_id_key)
                    current_case_id = case_id_key
                    skip_current_case = False
                    in_case_block = True
                    seen_feature_points.clear()  # 重置功能点记录
                    current_case_block_lines = [line]  # 开始记录新的用例块
                    processed_lines.append(line)
                    i += 1
                    continue
            
            # 检查是否是功能点行（五级或六级标题，包含"功能点："）
            feature_match = re.search(r'功能点[：:]\s*(.+)', header_content)
            if feature_match:
                feature_point = feature_match.group(1).strip()
                feature_key = f"{current_case_id}:{feature_point}" if current_case_id else feature_point
                
                if skip_current_case:
                    i += 1
                    continue
                
                if feature_key in seen_feature_points:
                    # 跳过重复的功能点
                    i += 1
                    continue
                else:
                    seen_feature_points.add(feature_key)
                    if in_case_block:
                        current_case_block_lines.append(line)
                    processed_lines.append(line)
                    i += 1
                    continue
            
            # 检查是否是用例字段标题（优先级、前置条件、操作步骤、预期结果、用例依赖）
            # 用例字段标题格式：###### 优先级：P0 或 ###### 前置条件：无
            case_field_match = re.search(r'^(优先级|前置条件|操作步骤|预期结果|用例依赖)[：:]', header_content)
            if case_field_match:
                # 如果当前用例被跳过（重复用例），也跳过字段
                if skip_current_case:
                    i += 1
                    continue
                
                # 正常处理字段标题，用例字段不应该被认为是重复标题
                # 即使标题相同（如"优先级：P0"），也应该保留，因为它们是不同用例的字段
                if in_case_block:
                    current_case_block_lines.append(line)
                processed_lines.append(line)
                i += 1
                continue
            
            # 处理普通标题（非用例ID、功能点和用例字段）
            if skip_current_case:
                # 如果当前用例被跳过，检查是否到了新的用例或模块
                # 如果遇到一级或二级标题，说明离开了用例块
                if level <= 2:
                    skip_current_case = False
                    in_case_block = False
                    current_case_id = None
                    seen_feature_points.clear()
                    current_case_block_lines = []
                else:
                    # 仍在用例块内，继续跳过
                    i += 1
                    continue
            
            # 对于非用例字段的普通标题，检查是否重复
            if level not in seen_headers:
                seen_headers[level] = set()
            
            # 对于四级及以上标题，需要结合上下文判断是否重复
            # 简单策略：如果标题内容相同且级别相同，且距离很近（最近50行内），则认为是重复
            # 但是，用例字段（优先级、前置条件等）不应该被认为是重复标题
            if header_content in seen_headers[level]:
                # 检查是否是真正的重复（最近50行内出现过）
                recent_lines = processed_lines[-50:] if len(processed_lines) > 50 else processed_lines
                recent_text = '\n'.join(recent_lines)
                if header_content in recent_text:
                    # 跳过重复的标题（但用例字段不应该被跳过）
                    i += 1
                    continue
                else:
                    # 虽然之前出现过，但距离较远，可能是不同模块的相同标题，保留
                    if in_case_block:
                        current_case_block_lines.append(line)
                    processed_lines.append(line)
                    i += 1
                    continue
            else:
                seen_headers[level].add(header_content)
                if in_case_block:
                    current_case_block_lines.append(line)
                processed_lines.append(line)
                i += 1
                continue
        
        # 非标题行
        if skip_current_case:
            # 如果当前用例被跳过，检查是否到了新的用例
            # 跳过空行和普通内容行
            if line_stripped:
                # 检查下一行是否是新的用例ID
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    next_case_match = _CASE_ID_VALUE_RE.search(next_line)
                    if next_case_match:
                        # 遇到新的用例ID，重置状态
                        skip_current_case = False
                        in_case_block = False
                        current_case_id = None
                        seen_feature_points.clear()
                        current_case_block_lines = []
            i += 1
            continue
        else:
            if in_case_block:
                current_case_block_lines.append(line)
            processed_lines.append(line)
            i += 1
    
    return '\n'.join(processed_lines)


def simple_remove_duplicate_case_ids(markdown_content: str) -> str:
    """
    简单删除重复的用例ID（保留第一个出现的）
    优化版本：添加进度日志
    """
    import re
    
    lines = markdown_content.split('\n')
    total_lines = len(lines)
    processed_lines = []
    seen_case_ids = set()
    skip_until_next = False
    
    # 添加进度日志（每处理1000行打印一次）
    log_interval = 1000
    
    for i, line in enumerate(lines):
        # 进度日志
        if i > 0 and i % log_interval == 0:
            print(f"📊 [DEBUG] simple_remove_duplicate_case_ids 处理进度: {i}/{total_lines} ({i*100//total_lines}%)")
        
        # 检查是否是用例ID行（优化：先快速检查是否包含"用例ID"）
        if _contains_case_id_marker(line):
            case_id_match = _CASE_ID_VALUE_RE.search(line)
            if case_id_match:
                case_id = case_id_match.group(1).strip()
                # 去除[new]/[mod]等标记进行比较
                case_id_key = re.sub(r'\s*\[[^\]]+\]', '', case_id).strip()
                
                if case_id_key in seen_case_ids:
                    skip_until_next = True
                    continue
                else:
                    seen_case_ids.add(case_id_key)
                    skip_until_next = False
        
        # 如果正在跳过重复用例，检查是否到了下一个用例或模块
        if skip_until_next:
            # 优化：快速检查
            if _contains_case_id_marker(line) or (line.strip().startswith('#') and len(line.strip()) > 0 and len([c for c in line.strip()[:3] if c == '#']) <= 3):
                skip_until_next = False
            else:
                continue
        
        processed_lines.append(line)
    
    print(f"📊 [DEBUG] simple_remove_duplicate_case_ids 完成: 输入{total_lines}行，输出{len(processed_lines)}行，发现{len(seen_case_ids)}个唯一用例ID")
    return '\n'.join(processed_lines)


def simple_remove_duplicate_operation_steps(markdown_content: str) -> str:
    """
    简单删除重复的"操作步骤"标题
    每个用例只保留第一个"操作步骤"标题，删除后续重复的
    """
    import re
    
    lines = markdown_content.split('\n')
    processed_lines = []
    has_operation_steps = False
    
    i = 0
    while i < len(lines):
        line = lines[i]
        line_stripped = line.strip()
        
        # 检测是否遇到新的用例ID
        if _contains_case_id_marker(line_stripped):
            has_operation_steps = False
            processed_lines.append(line)
            i += 1
            continue
        
        # 检测是否离开用例块（遇到一级到三级标题）
        if re.match(r'^#{1,3}\s+', line_stripped):
            is_case_field = re.search(r'^(优先级|前置条件|操作步骤|预期结果|用例依赖|功能点)[：:]', line_stripped)
            if not is_case_field:
                has_operation_steps = False
                processed_lines.append(line)
                i += 1
                continue
        
        # 检测是否是"操作步骤"标题
        if re.match(r'^#{5,6}\s+操作步骤[：:]?', line_stripped, re.IGNORECASE):
            if has_operation_steps:
                # 重复的"操作步骤"标题，跳过它及其后续内容，直到遇到下一个字段
                i += 1
                while i < len(lines):
                    next_line = lines[i]
                    next_stripped = next_line.strip()
                    # 检查是否遇到下一个字段或用例
                    if (re.match(r'^#{5,6}\s+(预期结果|用例依赖|功能点|用例ID|优先级|前置条件)[：:]?', next_stripped, re.IGNORECASE) or
                        re.match(r'^#{1,4}\s+', next_stripped)):
                        # 遇到下一个字段，让外层循环处理这一行（不continue，让外层循环正常处理）
                        # 注意：这里不更新 line 和 line_stripped，让外层循环的下一次迭代处理
                        break
                    i += 1
                # 如果找到了下一个字段，继续外层循环处理（i已经指向下一个字段）
                # 如果没找到（i >= len(lines)），退出循环
                if i < len(lines):
                    continue
                else:
                    break
            else:
                # 第一次遇到操作步骤，正常处理
                has_operation_steps = True
                processed_lines.append(line)
                i += 1
                continue
        
        processed_lines.append(line)
        i += 1
    
    return '\n'.join(processed_lines)


def remove_duplicate_operation_steps(markdown_content: str) -> str:
    """
    去除操作步骤中的重复内容
    检测并删除：
    1. 重复的"操作步骤"标题（每个用例只保留一个）
    2. 完全相同的操作步骤行
    """
    import re

    lines = markdown_content.split('\n')
    processed_lines = []
    in_operation_steps = False
    has_operation_steps_in_case = False  # 当前用例是否已经有操作步骤字段
    seen_steps = set()
    last_step = None
    step_repeat_count = 0
    current_case_id = None

    i = 0
    while i < len(lines):
        line = lines[i]
        line_stripped = line.strip()

        # 检测是否遇到新的用例ID
        case_id_match = _CASE_ID_VALUE_RE.search(line_stripped)
        if case_id_match:
            # 新用例开始，重置状态
            current_case_id = case_id_match.group(1).strip()
            in_operation_steps = False
            has_operation_steps_in_case = False
            seen_steps.clear()
            last_step = None
            step_repeat_count = 0
            processed_lines.append(line)
            i += 1
            continue

        # 检测是否离开用例块（遇到一级到四级标题，但不是用例字段）
        header_match = re.match(r'^(#{1,4})\s+', line_stripped)
        if header_match:
            level = len(header_match.group(1))
            is_case_field = re.search(r'^(优先级|前置条件|操作步骤|预期结果|用例依赖|功能点)[：:]', line_stripped)
            if not is_case_field and level <= 4:
                # 离开用例块，重置状态
                in_operation_steps = False
                has_operation_steps_in_case = False
                seen_steps.clear()
                last_step = None
                step_repeat_count = 0
                current_case_id = None
                processed_lines.append(line)
                i += 1
                continue

        # 检测是否进入操作步骤区域
        operation_steps_match = re.search(r'^#{5,6}\s+操作步骤[：:]?', line_stripped, re.IGNORECASE)
        if operation_steps_match:
            # 如果当前用例已经有操作步骤字段，跳过这个重复的标题
            if has_operation_steps_in_case:
                # 跳过重复的"操作步骤"标题
                in_operation_steps = True  # 标记为在操作步骤区域，但跳过后续内容直到下一个字段
                i += 1
                # 跳过后续的重复操作步骤内容，直到遇到下一个字段或用例
                while i < len(lines):
                    next_line = lines[i]
                    next_line_stripped = next_line.strip()
                    # 检查是否遇到下一个字段或用例
                    if (
                        re.search(
                            r'^#{5,6}\s+(预期结果|用例依赖|功能点|用例ID|优先级|前置条件|操作步骤)[：:]?',
                            next_line_stripped,
                            re.IGNORECASE,
                        )
                        or re.match(r'^#{1,4}\s+', next_line_stripped)
                    ):
                        # 遇到下一个字段或用例，退出循环，处理这一行
                        break
                    i += 1
                # 继续处理当前行（可能是下一个字段）
                if i < len(lines):
                    # 不增加i，让外层循环继续处理这一行
                    in_operation_steps = False
                    continue  # 重新开始处理这一行
                else:
                    break
            else:
                # 第一次遇到操作步骤，正常处理
                has_operation_steps_in_case = True
                in_operation_steps = True
                seen_steps.clear()
                last_step = None
                step_repeat_count = 0
                processed_lines.append(line)
                i += 1
                continue

        # 检测是否离开操作步骤区域（遇到预期结果、用例依赖、功能点、用例ID等）
        if in_operation_steps:
            if (re.search(r'^#{5,6}\s+(预期结果|用例依赖|功能点|用例ID|优先级|前置条件)[：:]?', line_stripped, re.IGNORECASE) or
                re.match(r'^#{1,4}\s+', line_stripped)):
                in_operation_steps = False
                seen_steps.clear()
                last_step = None
                step_repeat_count = 0
                processed_lines.append(line)
                i += 1
                continue

        # 在操作步骤区域内，检测重复的操作步骤内容
        if in_operation_steps:
            # 检测是否是操作步骤行（通常以数字、-、*开头，或包含"点击"、"填写"、"选择"等关键词）
            is_step_line = (
                re.match(r'^\s*[-*•]\s+', line_stripped) or
                re.match(r'^\s*\d+[\.、]\s+', line_stripped) or
                re.search(r'(点击|填写|选择|输入|提交|确认|取消)', line_stripped)
            )

            if is_step_line and line_stripped:
                # 标准化步骤内容（去除序号、符号等）
                normalized_step = re.sub(r'^\s*[-*•\d\.、\s]+', '', line_stripped).strip()

                # 如果与上一步完全相同，跳过
                if normalized_step == last_step:
                    step_repeat_count += 1
                    if step_repeat_count > 0:  # 连续重复超过0次（即重复1次）就跳过
                        i += 1
                        continue
                else:
                    step_repeat_count = 0
                    last_step = normalized_step

                # 检查是否在最近的操作步骤中出现过（避免重复）
                if normalized_step in seen_steps:
                    # 如果这个步骤在最近50个步骤中出现过，跳过
                    i += 1
                    continue
                else:
                    seen_steps.add(normalized_step)
                    # 保持seen_steps的大小，只保留最近50个步骤
                    if len(seen_steps) > 50:
                        # 移除最旧的步骤（这里简化处理，清空重新开始）
                        seen_steps.clear()
                        seen_steps.add(normalized_step)

        processed_lines.append(line)
        i += 1

    return '\n'.join(processed_lines)


def clean_orphaned_feature_points(markdown_content: str) -> str:
    """
    清理孤立的功能点行（没有用例ID的功能点行）
    删除连续重复的功能点行
    注意：不删除没有用例ID的用例字段，因为用例ID可能被误删，但字段应该保留
    """
    import re
    
    lines = markdown_content.split('\n')
    processed_lines = []
    last_feature_point = None
    feature_point_count = 0
    in_case_block = False
    current_case_id = None
    
    i = 0
    while i < len(lines):
        line = lines[i]
        line_stripped = line.strip()
        
        # 检查是否是用例ID行
        case_id_match = _CASE_ID_VALUE_RE.search(line_stripped)
        if case_id_match:
            in_case_block = True
            current_case_id = case_id_match.group(1).strip()
            last_feature_point = None
            feature_point_count = 0
            processed_lines.append(line)
            i += 1
            continue
        
        # 检查是否是功能点行
        feature_match = re.search(r'功能点[：:]\s*(.+)', line_stripped)
        if feature_match:
            feature_point = feature_match.group(1).strip()
            
            # 如果不在用例块内，跳过孤立的功能点行
            if not in_case_block:
                i += 1
                continue
            
            # 检查是否与上一个功能点相同
            if feature_point == last_feature_point:
                feature_point_count += 1
                # 如果连续重复超过1次，跳过
                if feature_point_count > 1:
                    i += 1
                    continue
            else:
                last_feature_point = feature_point
                feature_point_count = 1
            
            processed_lines.append(line)
            i += 1
            continue
        
        # 检查是否是用例字段行（优先级、前置条件、操作步骤、预期结果、用例依赖）
        # 注意：保留所有用例字段，即使没有用例ID，因为用例ID可能被误删
        case_field_match = re.search(r'^(优先级|前置条件|操作步骤|预期结果|用例依赖)[：:]', line_stripped)
        if case_field_match:
            # 保留所有用例字段
            # 如果不在用例块内，尝试恢复用例块状态（基于最近的内容）
            if not in_case_block:
                # 检查最近30行内是否有用例ID
                recent_lines = processed_lines[-30:] if len(processed_lines) > 30 else processed_lines
                recent_text = '\n'.join(recent_lines)
                if _contains_case_id_marker(recent_text):
                    # 最近有用例ID，恢复用例块状态
                    in_case_block = True
                    case_id_matches = _extract_case_ids(recent_text)
                    if case_id_matches:
                        current_case_id = case_id_matches[-1].strip()
            
            # 保留字段
            processed_lines.append(line)
            i += 1
            continue
        
        # 检查是否遇到新的用例或模块标题（一级到四级标题）
        header_match = re.match(r'^(#{1,4})\s+', line_stripped)
        if header_match:
            level = len(header_match.group(1))
            # 如果遇到一级或二级标题，重置用例块状态
            if level <= 2:
                in_case_block = False
                current_case_id = None
                last_feature_point = None
                feature_point_count = 0
            # 如果遇到三级或四级标题，检查是否是新的用例ID
            elif level >= 3:
                # 检查是否是新的用例ID
                if _contains_case_id_marker(line_stripped):
                    # 是新的用例ID，重置状态（但保留之前的用例块）
                    in_case_block = True
                    case_id_match = _CASE_ID_VALUE_RE.search(line_stripped)
                    if case_id_match:
                        current_case_id = case_id_match.group(1).strip()
                # 如果不是用例ID，也不重置用例块状态，因为字段可能属于之前的用例
                # 只有在遇到明确的用例ID或一级/二级标题时才重置
        
        processed_lines.append(line)
        i += 1
    
    return '\n'.join(processed_lines)


def add_missing_case_ids(markdown_content: str) -> str:
    """
    为没有用例ID的字段块自动补充用例ID
    基于字段内容生成一个合理的用例ID
    """
    import re
    
    lines = markdown_content.split('\n')
    processed_lines = []
    i = 0
    case_id_counter = {}  # 记录每个功能点的用例计数
    
    while i < len(lines):
        line = lines[i]
        line_stripped = line.strip()
        
        # 检查是否是用例ID行
        if _contains_case_id_marker(line_stripped):
            processed_lines.append(line)
            i += 1
            continue
        
        # 检查是否是用例字段行（优先级、前置条件等），但没有用例ID
        case_field_match = re.search(r'^#{5,6}\s+(优先级|前置条件|操作步骤|预期结果|用例依赖|功能点)[：:]', line_stripped)
        if case_field_match:
            # 检查前面是否有用例ID（最近20行内）
            recent_lines = processed_lines[-20:] if len(processed_lines) > 20 else processed_lines
            recent_text = '\n'.join(recent_lines)
            
            if not _contains_case_id_marker(recent_text):
                # 没有用例ID，需要补充
                # 尝试从操作步骤中提取用例名称
                case_name = "未命名用例"
                operation_steps = []
                in_operation_steps = False
                
                # 向前查找操作步骤
                j = i
                while j < min(i + 30, len(lines)):
                    check_line = lines[j].strip()
                    if re.search(r'操作步骤[：:]?', check_line):
                        in_operation_steps = True
                    elif in_operation_steps and check_line and not re.match(r'^#{5,6}', check_line):
                        # 提取操作步骤内容
                        if re.match(r'^\d+[\.、]', check_line) or re.search(r'(点击|填写|选择|输入)', check_line):
                            operation_steps.append(check_line)
                    elif in_operation_steps and re.search(r'预期结果[：:]', check_line):
                        break
                    j += 1
                
                # 从操作步骤中提取用例名称
                if operation_steps:
                    first_step = operation_steps[0]
                    # 提取关键动作
                    if '点击' in first_step:
                        action_match = re.search(r'点击[【\[]?([^】\]】]+)', first_step)
                        if action_match:
                            case_name = action_match.group(1).strip()
                    elif '填写' in first_step:
                        action_match = re.search(r'填写[【\[]?([^】\]】]+)', first_step)
                        if action_match:
                            case_name = action_match.group(1).strip()
                
                # 尝试从功能点获取
                if case_name == "未命名用例":
                    feature_match = re.search(r'功能点[：:]\s*(.+)', recent_text)
                    if feature_match:
                        feature_point = feature_match.group(1).strip()
                        # 使用功能点作为前缀
                        case_name = f"{feature_point}_操作"
                
                # 生成唯一的用例ID
                if case_name not in case_id_counter:
                    case_id_counter[case_name] = 0
                case_id_counter[case_name] += 1
                case_id_suffix = f"_{case_id_counter[case_name]}" if case_id_counter[case_name] > 1 else ""
                case_id = f"{case_name}{case_id_suffix}"
                
                # 在字段前插入用例ID
                # 找到合适的插入位置（在第一个字段之前）
                insert_index = len(processed_lines)
                # 检查当前行是否是第一个字段
                if re.search(r'^(优先级|功能点)', line_stripped):
                    # 在当前字段前插入用例ID
                    processed_lines.append(f"##### 用例ID：{case_id}")
                    processed_lines.append("")
        
        processed_lines.append(line)
        i += 1
    
    return '\n'.join(processed_lines)


def clean_empty_cases_and_duplicates(markdown_content: str) -> str:
    """
    清理空用例（只有字段标题但没有内容的用例）和重复的垃圾内容
    """
    import re
    
    lines = markdown_content.split('\n')
    processed_lines = []
    current_case_lines = []  # 记录当前用例的所有行
    in_case = False
    has_content = False  # 当前用例是否有实际内容（非空行、非字段标题）
    
    i = 0
    while i < len(lines):
        line = lines[i]
        line_stripped = line.strip()
        
        # 检查是否是用例ID行
        if _contains_case_id_marker(line_stripped):
            # 处理上一个用例
            if in_case:
                # 如果用例有实际内容，保留；否则跳过空用例
                if has_content:
                    processed_lines.extend(current_case_lines)
                current_case_lines = []
                has_content = False
            
            # 开始新用例
            in_case = True
            current_case_lines = [line]
            has_content = False
            i += 1
            continue
        
        # 检查是否遇到新的用例或模块标题（一级到四级标题，但不是用例字段）
        header_match = re.match(r'^(#{1,4})\s+', line_stripped)
        if header_match:
            level = len(header_match.group(1))
            # 检查是否是用例字段标题
            is_case_field = re.search(r'^(优先级|前置条件|操作步骤|预期结果|用例依赖|功能点)[：:]', line_stripped)
            
            if not is_case_field:
                # 不是用例字段，可能是新的用例或模块标题
                if in_case:
                    # 处理上一个用例
                    if has_content:
                        processed_lines.extend(current_case_lines)
                    current_case_lines = []
                    has_content = False
                    in_case = False
                
                # 如果遇到一级或二级标题，离开用例块
                if level <= 2:
                    in_case = False
                    current_case_lines = []
                    has_content = False
        elif in_case:
            # 在用例块内
            current_case_lines.append(line)
            
            # 检查是否有实际内容（非空行、非字段标题）
            if line_stripped and not re.match(r'^#{5,6}\s+(优先级|前置条件|操作步骤|预期结果|用例依赖|功能点)[：:]', line_stripped):
                # 检查是否是重复的垃圾内容（如"引用引用引用..."）
                if re.search(r'引用引用引用', line_stripped) or len(line_stripped) > 500:
                    # 跳过重复的垃圾内容
                    i += 1
                    continue
                has_content = True
        
        if not in_case:
            # 不在用例块内，直接添加
            processed_lines.append(line)
        
        i += 1
    
    # 处理最后一个用例
    if in_case and has_content:
        processed_lines.extend(current_case_lines)
    
    # 清理连续的空行（超过2个空行合并为2个）
    result = '\n'.join(processed_lines)
    result = re.sub(r'\n{3,}', '\n\n', result)
    
    return result


def _normalize_merged_test_case_markdown(text: str, root_title: Optional[str] = None) -> str:
    """Normalize merged functional-case Markdown before writing to disk.

    **Heading policy (XMind)：PRD 一级 ``# …`` ≡ 导出 MD 的 ``# …``（导图中心）；PRD ``##``
    ≡ MD ``##``（中心下第一层「二级主题」）；依此类推。不再插入额外的 ``# 功能用例``
    包一层，也不再做 ``#→##`` 抬级。

    仅去除历史噪声标题「用例合集」及各阶多余空行。
    ``root_title``（原 ``product_name``）保留兼容调用，**不参与**增补根标题。
    """
    if not (text or "").strip():
        return text

    t = text.replace("\r\n", "\n")
    t = re.sub(r"(?m)^#+\s*用例合集\s*\n?", "", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t.rstrip() + "\n"


def generate_test_cases(agent, md_filepath: str, project_root: str, dest_file: str,
                        category: str = None,
                        prd_path: str = None,
                        usecase_path: str = None,
                        use_knowledge_base: bool = False,
                        product_name: str = None,
                        execute_tests: bool = False
                        ) -> dict:
    """
    处理Markdown文件并生成测试用例

    Args:
        agent: SuperTestAgent 实例
        md_filepath: Markdown文件的完整路径
        project_root: 项目根目录路径
        dest_file: 生成的测试用例文件路径（.xmind）
        category: 产品类别
        prd_path: 历史 prd 路径
        usecase_path: 历史用例路径
        use_knowledge_base: 是否调用知识库，默认为 False（仅基于上传/本地需求文档生成）
        product_name: 产品名称，如果提供则根据产品配置拉取代码并在对应目录下生成用例
        execute_tests: 是否执行生成的测试用例，默认为 False

    Returns:
        dict: {"test_cases": md正文, "dest_file": xmind路径, "case_count": int}
    """
    # 默认产物为 XMind
    if dest_file and dest_file.lower().endswith(".md"):
        dest_file = dest_file[:-3] + ".xmind"
    elif dest_file and not dest_file.lower().endswith(".xmind"):
        dest_file = f"{dest_file}.xmind"
    # 当 category 不为 None 时，prd_path、usecase_path 不能均为空
    # if category and (not prd_path and not usecase_path):
    #     raise ValueError("当提供 category 参数时，prd_path 和 usecase_path 至少需要提供一个！")

    # 如果启用知识库但 category 为空，则报错
    if use_knowledge_base and not category:
        raise ValueError("当启用知识库时，产品类别参数（category）不能为空！")
    
    # 如果 category 为空，自动禁用知识库
    if not category:
        use_knowledge_base = False
        print("⚠️ category 为空，自动禁用知识库")

    import os
    from src.analysis.document_analyzer import DocumentAnalyzer

    # 判断传入的是文件路径还是文件名
    if os.path.exists(md_filepath):
        # 如果是完整路径，直接读取
        md_content = read_md_file(md_filepath)
    else:
        # 如果是文件名，在tests目录中查找
        file_path = os.path.join(project_root, "tests", md_filepath)
        if os.path.exists(file_path):
            md_content = read_md_file(file_path)
        else:
            raise FileNotFoundError(f"文件未找到: {md_filepath}")

    prd_normalize_enabled = True  # default until settings loaded
    cross_sections: List[str] = []
    try:
        from src.utils.config import load_settings as _early_load
        _gen = _early_load().get("test_case_generation", {})
        prd_normalize_enabled = bool(_gen.get("prd_normalize_enabled", True))
        cross_sections = list(_gen.get("global_cross_modules", []) or [])
        global_prefix_pattern = str(_gen.get("global_cross_section_prefix", "2."))
        if not cross_sections:
            from src.utils.global_module_guard import _detect_global_modules_from_prd
            cross_sections = _detect_global_modules_from_prd(
                md_content, global_prefix_pattern=global_prefix_pattern
            )
    except Exception:
        pass
    normalized_prd_active = False
    if prd_normalize_enabled:
        normalized = normalize_prd_for_generation(
            md_content, cross_sections=cross_sections or None
        )
        # 仅当规范化确实改写了文档（插入了产品需求详述视图）时才启用
        if (
            normalized.strip()
            and normalized != md_content
            and len(normalized) > len(md_content) * 0.3
        ):
            md_content = normalized
            normalized_prd_active = True
            print("📐 PRD 结构规范化：已构建「产品需求详述」视图（### 3.x → ## 3.x）")

    print(f"处理文件内容，长度: {len(md_content)}")

    # 处理内容
    processed_content = process_md_content(md_content)
    print(f"处理后的内容长度: {len(processed_content)}")

    # 如果处理后的内容仍然为空，则使用原始内容
    if not processed_content.strip():
        print("处理后的内容为空，使用原始内容")
        processed_content = md_content

    # 提取功能点列表
    analyzer = DocumentAnalyzer(llm_client=None)
    keywords = analyzer.extract_keywords(processed_content)
    feature_titles = keywords.get("feature_titles", [])

    # 如果仍未提取到功能点，则从原始内容中提取
    if not feature_titles:
        # 直接从原始内容提取功能点
        temp_keywords = analyzer.extract_keywords(md_content)
        feature_titles = temp_keywords.get("feature_titles", [])

    # 统一读取配置文件（在函数开始时就读取，避免重复读取）
    from src.utils.config import load_settings
    all_settings = load_settings()
    settings = all_settings.get("requirement_filtering", {})
    generation_settings = all_settings.get("test_case_generation", {})
    output_versioned = bool(generation_settings.get("output_versioned", True))
    smart_merge_enabled = bool(generation_settings.get("smart_merge_enabled", True))
    content_dedup_enabled = bool(generation_settings.get("content_dedup_enabled", True))
    if output_versioned and dest_file and not is_versioned_output_path(dest_file):
        versioned_dest = resolve_versioned_output_path(dest_file, versioned=True)
        print(f"📝 版本化输出：{versioned_dest}（保留历史用例，不覆盖）")
        dest_file = versioned_dest
    
    if normalized_prd_active:
        module_titles = extract_prd_module_titles(
            md_content, cross_sections=cross_sections or None
        )
        if module_titles:
            feature_titles = [
                re.sub(r"^\d+(?:\.\d+)+\s*", "", t).strip() or t
                for t in module_titles
            ]
            print(
                f"📐 规范化 PRD 模块列表（{len(feature_titles)}）: {feature_titles}"
            )
    
    # 记录被主动提取的三级标题（用于过滤阶段识别）
    # 必须在函数开始时就初始化，因为后面的代码会使用它
    extracted_level3_titles = set()
    
    # 核心章节标识（用于识别需要提取功能点的章节）
    core_section_indicators = settings.get("core_section_indicators", ["产品需求详述", "产品需求详细说明"])
    
    # 无效章节标识（完全过滤，不进入用例生成）
    invalid_section_indicators = settings.get("invalid_section_indicators", [])
    
    # 参考章节标识（作为上下文参考，但不直接生成用例）
    reference_section_indicators = settings.get("reference_section_indicators", [])
    
    # 其他主要章节标识（用于判断是否离开核心章节）
    other_main_sections = settings.get("other_main_sections", [])
    
    # 合并无效和参考章节关键词，用于过滤
    # 注意：在提取核心章节的二级标题时，不使用reference_section_indicators过滤
    # 因为核心章节的二级标题本身就是需要提取的功能点
    exclude_keywords = invalid_section_indicators
    
    # 判断内容来源：Word转换的MD还是原始MD
    # Word转换的MD特征：标题通常不带编号，或者编号格式不标准
    # 原始MD特征：标准的Markdown格式，有明确的层级（## 一级、### 二级、#### 三级）
    # 检测Word转换格式：查找不带编号的###标题，或者编号格式不标准的标题
    # 原始MD格式通常有：## 数字 标题 和 ### 数字.数字 标题 的规律
    # Word转换格式通常只有：### 标题（没有编号）或者编号格式混乱
    word_converted_pattern = r'^###\s+[^\d#]'  # 匹配###开头但后面不是数字的标题（可能是Word转换）
    word_converted_count = len(re.findall(word_converted_pattern, md_content, re.MULTILINE))
    
    # 检测原始MD格式：查找标准的## 数字 标题格式（一级标题）
    original_md_pattern = r'^##\s+\d+\s+'  # 匹配## 数字 标题格式
    original_md_count = len(re.findall(original_md_pattern, md_content, re.MULTILINE))
    
    # 如果检测到标准的原始MD格式（有## 数字格式的一级标题），使用原始MD提取逻辑
    # 否则，如果检测到大量Word转换格式的标题（>=3个），使用Word转换提取逻辑
    # 否则，使用兜底逻辑
    is_word_converted = original_md_count == 0 and word_converted_count >= 3
    
    # 动态识别所有核心章节（使用配置文件中的 core_section_indicators）
    def find_all_core_sections(lines):
        """找到所有核心章节的位置，返回列表"""
        core_sections = []
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            # 检查是否是核心章节（使用配置文件中的标识）
            # 支持一级标题（#）和二级标题（##）
            for indicator in core_section_indicators:
                # 匹配一级标题： # 3 产品需求详述 或 # 产品需求详述
                if re.match(rf'^#\s+\d+\s+.*{re.escape(indicator)}', line_stripped) or \
                   re.match(rf'^#\s+\d+\s+{re.escape(indicator)}', line_stripped) or \
                   re.match(rf'^#\s+{re.escape(indicator)}\s*$', line_stripped) or \
                   re.match(rf'^#\s+{re.escape(indicator)}(?:\s|$)', line_stripped) or \
                   (indicator in line_stripped and re.match(r'^#\s+\d+\s+', line_stripped)):
                    # 提取章节编号（如 "3" 或 "4"）
                    number_match = re.match(r'^#\s+(\d+)', line_stripped)
                    section_number = number_match.group(1) if number_match else None
                    # 找到章节结束位置（下一个一级章节标题，或遇到其他主要章节）
                    section_end = len(lines)
                    for j in range(i + 1, len(lines)):
                        next_line_stripped = lines[j].strip()
                        # 检查是否是下一个一级章节标题（# 数字 标题格式）
                        if re.match(r'^#\s+\d+\s+', next_line_stripped):
                            # 检查是否是其他主要章节
                            is_other_section = any(
                                other in next_line_stripped for other in other_main_sections
                            )
                            if is_other_section:
                                section_end = j
                                break
                            # 或者检查是否是另一个核心章节
                            is_another_core = any(
                                core != indicator and core in next_line_stripped 
                                for core in core_section_indicators
                            )
                            if is_another_core:
                                section_end = j
                                break
                            # 或者就是下一个一级章节标题
                            section_end = j
                            break
                    core_sections.append((i, section_end, indicator, section_number))
                    print(f"📝 [DEBUG] 找到核心章节（一级标题）: 行{i}, 编号={section_number}, 标识={indicator}")
                # 匹配二级标题： ## 3 产品需求详述
                elif re.match(rf'^##\s+.*{re.escape(indicator)}', line_stripped) or \
                     re.match(rf'^##\s+{re.escape(indicator)}', line_stripped) or \
                     indicator in line_stripped and re.match(r'^##\s+', line_stripped):
                    # 提取章节编号（如 "3" 或 "4"）
                    number_match = re.match(r'^##\s+(\d+)', line_stripped)
                    section_number = number_match.group(1) if number_match else None
                    
                    # 找到章节结束位置（下一个一级章节标题，或遇到其他主要章节）
                    section_end = len(lines)
                    for j in range(i + 1, len(lines)):
                        next_line_stripped = lines[j].strip()
                        # 只检查是否是下一个一级章节标题（## 数字 标题格式），而不是所有二级标题
                        # 这样可以避免样例中的二级标题（如 ## 1. 请假类型）导致章节提前结束
                        if re.match(r'^##\s+\d+\s+', next_line_stripped) or re.match(r'^#\s+', next_line_stripped):
                            # 检查是否是其他主要章节
                            is_other_section = any(
                                other in next_line_stripped for other in other_main_sections
                            )
                            if is_other_section:
                                section_end = j
                                break
                            # 或者检查是否是另一个核心章节
                            is_another_core = any(
                                core != indicator and core in next_line_stripped 
                                for core in core_section_indicators
                            )
                            if is_another_core:
                                section_end = j
                                break
                            # 或者就是下一个一级章节标题（## 数字 标题格式）
                            # 检查是否是编号格式的一级标题（如 ## 5 风险分析）
                            if re.match(r'^##\s+\d+\s+', next_line_stripped):
                                section_end = j
                                break
                    core_sections.append((i, section_end, indicator, section_number))
        return core_sections
    
    if not normalized_prd_active and is_word_converted:
        print(f"检测到Word转换格式（{word_converted_count}个标题），使用增强提取逻辑")
        
        # 使用动态识别的所有核心章节
        lines = md_content.split('\n')
        all_core_sections = find_all_core_sections(lines)
        
        # 从所有核心章节中提取功能点
        extracted_titles = []
        for section_start, section_end, section_name, section_number in all_core_sections:
            section_content = '\n'.join(lines[section_start:section_end])
            print(f"Word转换格式：找到核心章节'{section_name}'（编号: {section_number}），从第 {section_start} 行到第 {section_end} 行")
            
            # 补充提取：从核心章节中提取符合编号格式的二级标题
            # 匹配格式：数字.数字 标题（可能带 # 前缀，也可能不带，支持空格或顿号分隔）
            # 例如：### 3.1 用户管理 或 3.1 用户管理 或 ### 3.1、子模块
            # 使用负向前瞻 (?!\.\d) 确保只匹配二级标题（数字.数字），不匹配三级标题（数字.数字.数字）
            pattern = r'(?:^#+\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+?)(?:\n|$)'
            matches = re.findall(pattern, section_content, re.MULTILINE)
            print(f"  Word格式匹配到的标题数量: {len(matches)}")
            for number_str, title_text in matches:
                print(f"  Word格式原始匹配: 编号={number_str}, 标题={title_text[:50]}")
            
            # 提取所有二级标题（编号格式为 数字.数字，不是 数字.数字.数字）
            # 根据章节编号动态匹配（如第3章匹配3.x，第4章匹配4.x）
            for number_str, title_text in matches:
                # 确保是二级标题（编号格式为 数字.数字），且匹配当前章节编号
                if section_number and number_str.count('.') == 1 and number_str.startswith(f'{section_number}.'):
                    title_text = title_text.strip()
                    # 去除可能的 Markdown 格式符号
                    title_text = re.sub(r'^#+\s*', '', title_text).strip()
                    
                    # 严格的标题验证：过滤掉无效内容
                    if not title_text:
                        continue
                    
                    # 过滤掉表格行（包含 | 符号且长度较短）
                    if '|' in title_text and len(title_text) < 50:
                        continue
                    
                    # 过滤掉日期格式（如 "日期：2023-11-06"）
                    if re.match(r'^日期[：:]\s*\d{4}-\d{2}-\d{2}', title_text):
                        continue
                    
                    # 过滤掉包含特殊符号的短文本（如 "|", "≤", "**" 等）
                    if len(title_text) < 5 and re.search(r'[|≤≥<>*]', title_text):
                        continue
                    
                    # 过滤掉包含日期格式的内容
                    if re.search(r'\d{4}-\d{2}-\d{2}', title_text):
                        continue
                    
                    # 过滤掉包含无效关键词的标题（使用配置文件中的关键词）
                    # 注意：在核心章节中提取二级标题时，不使用reference_section_indicators过滤
                    is_invalid = any(indicator in title_text for indicator in invalid_section_indicators)
                    is_excluded = any(keyword in title_text for keyword in exclude_keywords)
                    
                    if is_invalid:
                        print(f"  ⚠️ 跳过无效章节: {title_text}")
                        continue
                    if is_excluded:
                        print(f"  ⚠️ 跳过包含排除关键词: {title_text}")
                        continue
                    
                    # 标题应该是合理的长度（至少3个字符，最多100个字符）
                    if len(title_text) < 3 or len(title_text) > 100:
                        print(f"  ⚠️ 跳过长度验证失败: {title_text} (长度: {len(title_text)})")
                        continue
                    
                    # 标题不应该只包含符号、数字或特殊字符
                    if re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', title_text):
                        print(f"  ⚠️ 跳过纯符号: {title_text}")
                        continue
                    
                    # 打印调试信息
                    print(f"  ✓ 提取到标题: {title_text} (编号: {number_str})")
                    
                    if title_text not in extracted_titles:
                        extracted_titles.append(title_text)
                elif not section_number:
                    # 如果没有章节编号，则匹配所有二级标题（兜底逻辑）
                    title_text = title_text.strip()
                    title_text = re.sub(r'^#+\s*', '', title_text).strip()
                    if number_str.count('.') == 1 and title_text:
                        if title_text not in extracted_titles:
                            extracted_titles.append(title_text)
        
        # 检查每个二级标题下是否有其他二级标题，如果没有则提取三级标题
        if extracted_titles:
            print(f"从所有核心章节提取到的功能点标题: {extracted_titles}")
            
            # 对于每个提取到的二级标题，检查其下是否有其他二级标题
            # 如果没有，则提取其下的三级标题
            lines = md_content.split('\n')
            level3_titles = []
            
            for level2_title in extracted_titles:
                # 找到该二级标题在文档中的位置
                level2_index = -1
                level2_number = None
                for i, line in enumerate(lines):
                    line_stripped = line.strip()
                    # 匹配二级标题（带###前缀或不带，Word转换格式，支持空格或顿号分隔）
                    match = re.match(r'^(?:#+\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                    if match:
                        number_str = match.group(1)
                        title_text = match.group(2).strip()
                        title_text = re.sub(r'^#+\s*', '', title_text).strip()
                        if title_text == level2_title:
                            level2_index = i
                            level2_number = number_str
                            break
                
                if level2_index == -1 or not level2_number:
                    continue
                
                # 检查该二级标题下是否有其他二级标题
                has_other_level2 = False
                level3_in_section = []
                
                for i in range(level2_index + 1, len(lines)):
                    line_stripped = lines[i].strip()
                    if not line_stripped:
                        continue
                    
                    # 检查是否是另一个二级标题（同级或更高级，支持空格或顿号分隔）
                    match = re.match(r'^(?:#+\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                    if match:
                        other_number = match.group(1)
                        # 如果是同级或更高级的二级标题，停止搜索
                        if other_number.count('.') == 1:
                            # 检查是否是同级（同一个父章节）或更高级
                            level2_parent = level2_number.split('.')[0]
                            other_parent = other_number.split('.')[0]
                            if other_number != level2_number and (other_parent == level2_parent or int(other_parent) > int(level2_parent)):
                                has_other_level2 = True
                                break
                    
                    # 检查是否是三级标题（支持空格或顿号分隔）
                    # 支持两种格式：
                    # 1. 正常的 3.1.3 标题 格式（### 3.1.3、子模块 或 3.1.3 子模块）
                    # 2. 异常的 3.1. 标题 格式（Word转换时编号可能丢失）
                    level3_match = re.match(r'^(?:#+\s+)?(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                    if level3_match:
                        level3_number = level3_match.group(1)
                        level3_title = level3_match.group(2).strip()
                        # 确保是当前二级标题下的三级标题
                        if level3_number.startswith(level2_number + '.'):
                            # 验证标题有效性
                            if (level3_title and 
                                len(level3_title) >= 3 and len(level3_title) <= 100 and
                                not re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', level3_title) and
                                not any(indicator in level3_title for indicator in invalid_section_indicators) and
                                not any(keyword in level3_title for keyword in exclude_keywords)):
                                level3_in_section.append((level3_number, level3_title))
                    else:
                        # 检查是否是异常的格式：3.1. 标题（编号不完整，支持顿号）
                        incomplete_match = re.match(r'^(?:#+\s+)?(\d+\.\d+)\.\s*[\s、]+(.+)$', line_stripped)
                        if incomplete_match:
                            incomplete_number = incomplete_match.group(1)
                            level3_title = incomplete_match.group(2).strip()
                            # 确保是当前二级标题下的三级标题
                            if incomplete_number == level2_number:
                                # 根据已有的三级标题数量，推断完整的编号
                                # 例如：如果已有 3.1.1 和 3.1.2，则下一个应该是 3.1.3
                                existing_count = len([n for n, _ in level3_in_section if n.startswith(level2_number + '.')])
                                inferred_number = f"{level2_number}.{existing_count + 1}"
                                # 验证标题有效性
                                if (level3_title and 
                                    len(level3_title) >= 3 and len(level3_title) <= 100 and
                                    not re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', level3_title) and
                                    not any(indicator in level3_title for indicator in invalid_section_indicators) and
                                    not any(keyword in level3_title for keyword in exclude_keywords)):
                                    level3_in_section.append((inferred_number, level3_title))
                                    print(f"    ⚠️ 检测到不完整编号格式，推断为: {inferred_number} {level3_title}")
                
                # 如果该二级标题下没有其他二级标题，但有三级标题，则提取三级标题
                if not has_other_level2 and level3_in_section:
                    print(f"  检测到二级标题'{level2_title}'下只有三级标题，提取三级标题:")
                    for level3_number, level3_title in level3_in_section:
                        print(f"    ✓ 提取三级标题: {level3_title} (编号: {level3_number})")
                        if level3_title not in level3_titles:
                            level3_titles.append(level3_title)
            
            # 如果有三级标题被提取，替换二级标题
            if level3_titles:
                print(f"提取到三级标题，替换二级标题: {level3_titles}")
                # 记录被主动提取的三级标题
                extracted_level3_titles.update(level3_titles)
                
                # 找到被三级标题替换的二级标题（在循环中，level2_title 就是被替换的二级标题）
                # 但这里 level2_title 不在作用域内，需要通过其他方式找到
                # 简化处理：从 extracted_titles 中移除与三级标题相同的标题（避免重复）
                level3_titles_set = set(level3_titles)
                extracted_titles = [t for t in extracted_titles if t not in level3_titles_set]
                
                # 将三级标题添加到 extracted_titles（替换对应的二级标题）
                extracted_titles.extend(level3_titles)
            
            # 将新提取的标题添加到现有列表中（去重）
            # 注意：需要去除标题中的编号前缀（如 ".1、SparkSQL" -> "SparkSQL"）进行比较
            for title in extracted_titles:
                # 去除可能的编号前缀（如 ".1、" 或 ".1、" 等）
                title_normalized = re.sub(r'^\.\d+[、\s]+', '', title).strip()
                # 检查标准化后的标题是否已存在
                title_exists = any(
                    re.sub(r'^\.\d+[、\s]+', '', existing_title).strip() == title_normalized 
                    for existing_title in feature_titles
                )
                if not title_exists:
                    feature_titles.append(title)
        elif not all_core_sections:
            print(f"Word转换格式：未找到核心章节（配置的核心章节标识: {core_section_indicators}），从全文提取")
    elif not normalized_prd_active:
        print(f"检测到原始MD格式（一级标题数: {original_md_count}），使用标准提取逻辑")
        # 对于原始MD格式，需要更严格的提取逻辑
        # 只从所有核心章节中提取二级标题（### 3.1、### 3.2、### 4.1、### 4.2等）
        # 不提取一级标题（## 3）和三级标题（#### 4.2.1）
        
        # 使用动态识别的所有核心章节
        lines = md_content.split('\n')
        all_core_sections = find_all_core_sections(lines)
        
        # 从所有核心章节中提取功能点
        extracted_titles = []
        for section_start, section_end, section_name, section_number in all_core_sections:
            print(f"找到核心章节'{section_name}'（编号: {section_number}），从第 {section_start} 行开始")
            
            # 提取该章节下的所有二级标题（### 3.1、### 3.2、### 4.1、### 4.2等格式）
            # 只匹配###开头的二级标题，不匹配##（一级）和####（三级）
            section_content = '\n'.join(lines[section_start:section_end])
            print(f"核心章节范围: 第 {section_start} 行到第 {section_end} 行")
            
            # 根据章节编号动态匹配二级标题（如第3章匹配3.x，第4章匹配4.x）
            # 匹配##或###开头的二级标题（编号格式为 数字.数字，支持空格或顿号分隔）
            if section_number:
                pattern = rf'^##+\s+({re.escape(section_number)}\.\d+)(?!\.\d)[\s、]+(.+?)(?:\n|$)'
            else:
                # 如果没有章节编号，匹配所有二级标题（兜底逻辑，支持空格或顿号分隔）
                pattern = r'^##+\s+(\d+\.\d+)(?!\.\d)[\s、]+(.+?)(?:\n|$)'
            
            matches = re.findall(pattern, section_content, re.MULTILINE)
            print(f"  匹配到的标题数量: {len(matches)}")
            for number_str, title_text in matches:
                print(f"  原始匹配: 编号={number_str}, 标题={title_text[:50]}")
            
            for number_str, title_text in matches:
                # 确保是二级标题（编号格式为 数字.数字，不是 数字.数字.数字）
                # 并且确保是###开头的（不是##或####）
                if section_number and number_str.startswith(f'{section_number}.') and number_str.count('.') == 1:
                    title_text = title_text.strip()
                    # 去除可能的 Markdown 格式符号（虽然已经匹配了###，但为了保险）
                    title_text = re.sub(r'^#+\s*', '', title_text).strip()
                    
                    print(f"  处理标题: {title_text} (编号: {number_str})")
                    
                    # 基本验证
                    if not title_text or len(title_text) < 3 or len(title_text) > 100:
                        print(f"  ⚠️ 跳过长度验证失败: {title_text}")
                        continue
                    
                    # 过滤掉包含特殊符号的短文本
                    if len(title_text) < 5 and re.search(r'[|≤≥<>*]', title_text):
                        continue
                    
                    # 过滤掉包含日期格式的内容
                    if re.search(r'\d{4}-\d{2}-\d{2}', title_text):
                        continue
                    
                    # 标题不应该只包含符号、数字或特殊字符
                    if re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', title_text):
                        continue
                    
                    # 检查是否是核心功能点（在core_section_indicators中）
                    is_core_feature_title = any(indicator in title_text for indicator in core_section_indicators)
                    
                    # 过滤掉包含排除关键词的标题（使用配置文件中的关键词）
                    # 注意：在核心章节中提取二级标题时，不使用reference_section_indicators过滤
                    # 如果标题本身是核心功能点，即使包含某些关键词也不过滤
                    if is_core_feature_title:
                        print(f"  ✓ 标题是核心功能点，跳过排除关键词检查: {title_text}")
                    elif any(keyword in title_text for keyword in exclude_keywords):
                        print(f"  ⚠️ 跳过包含排除关键词: {title_text} (排除关键词: {[k for k in exclude_keywords if k in title_text]})")
                        continue
                    
                    # 打印调试信息
                    print(f"  ✓ 提取到标题: {title_text} (编号: {number_str})")
                    
                    if title_text not in extracted_titles:
                        extracted_titles.append(title_text)
                elif not section_number and number_str.count('.') == 1:
                    # 如果没有章节编号，匹配所有二级标题（兜底逻辑）
                    title_text = title_text.strip()
                    title_text = re.sub(r'^#+\s*', '', title_text).strip()
                    if title_text and title_text not in extracted_titles:
                        extracted_titles.append(title_text)
        
        # 检查每个二级标题下是否有其他二级标题，如果没有则提取三级标题
        if extracted_titles:
            print(f"从所有核心章节提取到的功能点标题: {extracted_titles}")
            
            # 对于每个提取到的二级标题，检查其下是否有其他二级标题
            # 如果没有，则提取其下的三级标题
            lines = md_content.split('\n')
            level3_titles = []
            
            for level2_title in extracted_titles:
                # 找到该二级标题在文档中的位置
                level2_index = -1
                level2_number = None
                for i, line in enumerate(lines):
                    line_stripped = line.strip()
                    # 匹配二级标题（带###前缀或不带，支持空格或顿号分隔）
                    match = re.match(r'^(?:###\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                    if match:
                        number_str = match.group(1)
                        title_text = match.group(2).strip()
                        title_text = re.sub(r'^#+\s*', '', title_text).strip()
                        if title_text == level2_title:
                            level2_index = i
                            level2_number = number_str
                            break
                
                if level2_index == -1 or not level2_number:
                    continue
                
                # 检查该二级标题下是否有其他二级标题
                has_other_level2 = False
                level3_in_section = []
                
                for i in range(level2_index + 1, len(lines)):
                    line_stripped = lines[i].strip()
                    if not line_stripped:
                        continue
                    
                    # 检查是否是另一个二级标题（同级或更高级，支持空格或顿号分隔）
                    match = re.match(r'^(?:###\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                    if match:
                        other_number = match.group(1)
                        # 如果是同级或更高级的二级标题，停止搜索
                        if other_number.count('.') == 1:
                            # 检查是否是同级（同一个父章节）或更高级
                            level2_parent = level2_number.split('.')[0]
                            other_parent = other_number.split('.')[0]
                            if other_number != level2_number and (other_parent == level2_parent or int(other_parent) > int(level2_parent)):
                                has_other_level2 = True
                                break
                    
                    # 检查是否是三级标题（支持空格或顿号分隔）
                    # 支持两种格式：
                    # 1. 正常的 3.1.3 标题 格式（### 3.1.3、子模块 或 3.1.3 子模块）
                    # 2. 异常的 3.1. 标题 格式（Word转换时编号可能丢失）
                    level3_match = re.match(r'^(?:###\s+)?(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                    if level3_match:
                        level3_number = level3_match.group(1)
                        level3_title = level3_match.group(2).strip()
                        # 确保是当前二级标题下的三级标题
                        if level3_number.startswith(level2_number + '.'):
                            # 验证标题有效性
                            if (level3_title and 
                                len(level3_title) >= 3 and len(level3_title) <= 100 and
                                not re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', level3_title) and
                                not any(indicator in level3_title for indicator in invalid_section_indicators) and
                                not any(keyword in level3_title for keyword in exclude_keywords)):
                                level3_in_section.append((level3_number, level3_title))
                    else:
                        # 检查是否是异常的格式：3.1. 标题（编号不完整，支持顿号）
                        incomplete_match = re.match(r'^(?:###\s+)?(\d+\.\d+)\.\s*[\s、]+(.+)$', line_stripped)
                        if incomplete_match:
                            incomplete_number = incomplete_match.group(1)
                            level3_title = incomplete_match.group(2).strip()
                            # 确保是当前二级标题下的三级标题
                            if incomplete_number == level2_number:
                                # 根据已有的三级标题数量，推断完整的编号
                                # 例如：如果已有 3.1.1 和 3.1.2，则下一个应该是 3.1.3
                                existing_count = len([n for n, _ in level3_in_section if n.startswith(level2_number + '.')])
                                inferred_number = f"{level2_number}.{existing_count + 1}"
                                # 验证标题有效性
                                if (level3_title and 
                                    len(level3_title) >= 3 and len(level3_title) <= 100 and
                                    not re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', level3_title) and
                                    not any(indicator in level3_title for indicator in invalid_section_indicators) and
                                    not any(keyword in level3_title for keyword in exclude_keywords)):
                                    level3_in_section.append((inferred_number, level3_title))
                                    print(f"    ⚠️ 检测到不完整编号格式，推断为: {inferred_number} {level3_title}")
                
                # 如果该二级标题下没有其他二级标题，但有三级标题，则提取三级标题
                if not has_other_level2 and level3_in_section:
                    print(f"  检测到二级标题'{level2_title}'下只有三级标题，提取三级标题:")
                    for level3_number, level3_title in level3_in_section:
                        print(f"    ✓ 提取三级标题: {level3_title} (编号: {level3_number})")
                        if level3_title not in level3_titles:
                            level3_titles.append(level3_title)
            
            # 如果有三级标题被提取，替换二级标题
            if level3_titles:
                print(f"提取到三级标题，替换二级标题: {level3_titles}")
                # 记录被主动提取的三级标题
                extracted_level3_titles.update(level3_titles)
                
                # 从 extracted_titles 中移除与三级标题相同的标题（避免重复）
                level3_titles_set = set(level3_titles)
                extracted_titles = [t for t in extracted_titles if t not in level3_titles_set]
                
                # 将三级标题添加到 extracted_titles（替换对应的二级标题）
                extracted_titles.extend(level3_titles)
            
            # 合并提取的标题和DocumentAnalyzer的结果
            # 对于原始MD格式，优先使用从核心章节提取的标题，但也要保留DocumentAnalyzer提取的功能点
            # 因为DocumentAnalyzer可能提取到一些格式不标准但有效的功能点
            if extracted_titles:
                # 合并两个列表，去重
                all_titles = list(dict.fromkeys(extracted_titles + feature_titles))
                feature_titles = all_titles
                print(f"合并后的功能点标题: {feature_titles}")
            else:
                # 如果没有提取到标题，使用DocumentAnalyzer的结果
                print(f"未从核心章节提取到标题，使用DocumentAnalyzer的结果: {feature_titles}")
        elif not all_core_sections:
            print(f"⚠️ 未找到核心章节（配置的核心章节标识: {core_section_indicators}），使用兜底提取逻辑")
            
            # 添加调试：查看文档中的标题格式
            lines = md_content.split('\n')
            print(f"📝 [DEBUG] 文档总行数: {len(lines)}")
            print(f"📝 [DEBUG] 前50行内容预览:")
            for i, line in enumerate(lines[:50]):
                if line.strip():
                    print(f"  {i:4d}: {line[:100]}")
            
            # 查找所有可能的标题行（带编号的）
            print(f"\n📝 [DEBUG] 查找所有编号格式的标题:")
            all_numbered_titles = []
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                # 匹配编号格式：3.1 或 3.1.1（支持空格或顿号分隔）
                # 先匹配带###前缀的
                match2_hash = re.match(r'^###\s+(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                match3_hash = re.match(r'^###\s+(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                # 再匹配不带###前缀的
                match2 = re.match(r'^(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                match3 = re.match(r'^(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                
                if match2_hash:
                    num, title = match2_hash.groups()
                    all_numbered_titles.append((i, num, title.strip(), 2, True))
                elif match3_hash:
                    num, title = match3_hash.groups()
                    all_numbered_titles.append((i, num, title.strip(), 3, True))
                elif match2:
                    num, title = match2.groups()
                    all_numbered_titles.append((i, num, title.strip(), 2, False))
                elif match3:
                    num, title = match3.groups()
                    all_numbered_titles.append((i, num, title.strip(), 3, False))
            
            print(f"📝 [DEBUG] 找到 {len(all_numbered_titles)} 个编号格式的标题:")
            for idx, item in enumerate(all_numbered_titles[:20]):  # 只显示前20个
                if len(item) == 5:
                    line_num, number, title, level, has_hash = item
                    print(f"  行{line_num:4d}: [{number}] {title} (级别{level}, 带###: {has_hash})")
                else:
                    line_num, number, title, level = item
                    print(f"  行{line_num:4d}: [{number}] {title} (级别{level})")
            
            # 对于原始MD格式，如果没找到核心章节，尝试直接提取所有二级标题（### 数字.数字 或 数字.数字）
            # 不使用DocumentAnalyzer的结果，因为可能包含一级和三级标题
            # 先尝试匹配带###前缀的（支持空格或顿号分隔）
            pattern1 = r'^###\s+(\d+\.\d+)(?!\.\d)[\s、]+(.+?)(?:\n|$)'
            matches1 = re.findall(pattern1, md_content, re.MULTILINE)
            # 再尝试匹配不带###前缀的（支持空格或顿号分隔）
            pattern2 = r'^(\d+\.\d+)(?!\.\d)[\s、]+(.+?)(?:\n|$)'
            matches2 = re.findall(pattern2, md_content, re.MULTILINE)
            
            print(f"📝 [DEBUG] 带###前缀的二级标题匹配数: {len(matches1)}")
            print(f"📝 [DEBUG] 不带###前缀的二级标题匹配数: {len(matches2)}")
            
            # 合并匹配结果（优先使用带###前缀的）
            all_matches = {}
            for number_str, title_text in matches1:
                title_text = title_text.strip()
                if title_text and title_text not in all_matches:
                    all_matches[title_text] = (number_str, True)  # True表示带###前缀
            
            for number_str, title_text in matches2:
                title_text = title_text.strip()
                if title_text and title_text not in all_matches:
                    all_matches[title_text] = (number_str, False)  # False表示不带###前缀
            
            if all_matches:
                extracted_titles = []
                for title_text, (number_str, has_hash) in all_matches.items():
                    # 过滤掉包含排除关键词的标题
                    if not any(keyword in title_text for keyword in exclude_keywords):
                        if title_text not in extracted_titles:
                            extracted_titles.append(title_text)
                            print(f"  ✓ 提取二级标题: {title_text} (编号: {number_str}, 带###: {has_hash})")
                
                if extracted_titles:
                    feature_titles = extracted_titles
                    print(f"兜底逻辑提取到的二级标题: {feature_titles}")
                
                # 检查每个二级标题下是否有其他二级标题，如果没有则提取三级标题
                lines = md_content.split('\n')
                level3_titles = []
                
                print(f"📝 [DEBUG] 开始检查二级标题下的三级标题，共 {len(feature_titles)} 个二级标题")
                
                for level2_title in feature_titles:
                    print(f"📝 [DEBUG] 检查二级标题: {level2_title}")
                    # 找到该二级标题在文档中的位置
                    level2_index = -1
                    level2_number = None
                    for i, line in enumerate(lines):
                        line_stripped = line.strip()
                        # 匹配二级标题（带###前缀或不带，支持空格或顿号分隔）
                        match = re.match(r'^(?:###\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                        if match:
                            number_str = match.group(1)
                            title_text = match.group(2).strip()
                            title_text = re.sub(r'^#+\s*', '', title_text).strip()
                            if title_text == level2_title:
                                level2_index = i
                                level2_number = number_str
                                break
                    
                    if level2_index == -1 or not level2_number:
                        print(f"  ⚠️ 未找到二级标题 '{level2_title}' 在文档中的位置")
                        continue
                    
                    print(f"  ✓ 找到二级标题 '{level2_title}' 在第 {level2_index} 行，编号: {level2_number}")
                    
                    # 检查该二级标题下是否有其他二级标题
                    has_other_level2 = False
                    level3_in_section = []
                    
                    for i in range(level2_index + 1, len(lines)):
                        line_stripped = lines[i].strip()
                        if not line_stripped:
                            continue
                        
                        # 先检查是否是三级标题（支持带###前缀或不带，支持空格或顿号分隔）
                        # 支持两种格式：
                        # 1. 正常的 3.1.3 标题 格式（### 3.1.3 标题 或 3.1.3 标题）
                        # 2. 异常的 3.1. 标题 格式（Word转换时编号可能丢失）
                        level3_match = re.match(r'^(?:###\s+)?(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                        if level3_match:
                            level3_number = level3_match.group(1)
                            level3_title = level3_match.group(2).strip()
                            # 确保是当前二级标题下的三级标题
                            if level3_number.startswith(level2_number + '.'):
                                print(f"  📝 [DEBUG] 在第 {i} 行找到三级标题: {level3_number} {level3_title}")
                                # 验证标题有效性
                                if (level3_title and 
                                    len(level3_title) >= 3 and len(level3_title) <= 100 and
                                    not re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', level3_title) and
                                    not any(indicator in level3_title for indicator in invalid_section_indicators) and
                                    not any(keyword in level3_title for keyword in exclude_keywords)):
                                    level3_in_section.append((level3_number, level3_title))
                                    print(f"    ✓ 三级标题验证通过: {level3_title}")
                                else:
                                    print(f"    ⚠️ 三级标题验证失败: {level3_title}")
                                continue  # 找到三级标题后继续查找下一个
                        
                        # 检查是否是异常的格式：3.1. 标题（编号不完整，支持顿号）
                        incomplete_match = re.match(r'^(?:###\s+)?(\d+\.\d+)[\s、]+\.\s*[\s、]+(.+)$', line_stripped)
                        if not incomplete_match:
                            incomplete_match = re.match(r'^(?:###\s+)?(\d+\.\d+)\.\s*[\s、]+(.+)$', line_stripped)
                        if incomplete_match:
                            incomplete_number = incomplete_match.group(1)
                            level3_title = incomplete_match.group(2).strip()
                            # 确保是当前二级标题下的三级标题
                            if incomplete_number == level2_number:
                                # 根据已有的三级标题数量，推断完整的编号
                                # 例如：如果已有 3.1.1 和 3.1.2，则下一个应该是 3.1.3
                                existing_count = len([n for n, _ in level3_in_section if n.startswith(level2_number + '.')])
                                inferred_number = f"{level2_number}.{existing_count + 1}"
                                print(f"  📝 [DEBUG] 在第 {i} 行找到不完整编号格式的三级标题: {inferred_number} {level3_title}")
                                # 验证标题有效性
                                if (level3_title and 
                                    len(level3_title) >= 3 and len(level3_title) <= 100 and
                                    not re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', level3_title) and
                                    not any(indicator in level3_title for indicator in invalid_section_indicators) and
                                    not any(keyword in level3_title for keyword in exclude_keywords)):
                                    level3_in_section.append((inferred_number, level3_title))
                                    print(f"    ⚠️ 检测到不完整编号格式，推断为: {inferred_number} {level3_title}")
                                continue  # 找到三级标题后继续查找下一个
                        
                        # 检查是否是另一个二级标题（同级或更高级，支持空格或顿号分隔）
                        match = re.match(r'^(?:###\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                        if match:
                            other_number = match.group(1)
                            # 如果是同级或更高级的二级标题，停止搜索
                            if other_number.count('.') == 1:
                                # 检查是否是同级（同一个父章节）或更高级
                                level2_parent = level2_number.split('.')[0]
                                other_parent = other_number.split('.')[0]
                                if other_number != level2_number and (other_parent == level2_parent or int(other_parent) > int(level2_parent)):
                                    has_other_level2 = True
                                    print(f"  ✓ 在第 {i} 行找到同级或更高级的二级标题: {match.group(2).strip()}，停止搜索三级标题")
                                    break
                    
                    print(f"  📝 [DEBUG] 二级标题 '{level2_title}' 下是否有其他二级标题: {has_other_level2}")
                    print(f"  📝 [DEBUG] 找到的三级标题数量: {len(level3_in_section)}")
                    
                    # 如果该二级标题下没有其他二级标题，但有三级标题，则提取三级标题
                    if not has_other_level2 and level3_in_section:
                        print(f"  检测到二级标题'{level2_title}'下只有三级标题，提取三级标题:")
                        for level3_number, level3_title in level3_in_section:
                            print(f"    ✓ 提取三级标题: {level3_title} (编号: {level3_number})")
                            if level3_title not in level3_titles:
                                level3_titles.append(level3_title)
                
                # 如果有三级标题被提取，替换二级标题
                if level3_titles:
                    print(f"提取到三级标题，替换二级标题: {level3_titles}")
                    feature_titles = level3_titles
                    
            # 如果仍然为空，使用旧的正则表达式作为兜底（匹配以"功能"结尾的）
            if not feature_titles:
                pattern = r'\d+\.\d+\s+(.+功能)'
                matches = re.findall(pattern, md_content)
                feature_titles = list(set(matches))

    # 先构建标题到编号的映射（提高效率）
    # 只构建所有核心章节下的标题映射
    title_to_number = {}
    
    # 注意：extracted_level3_titles 已在函数开始处初始化，这里不需要重复初始化
    
    # 判断是否是Word转换格式
    word_converted_pattern = r'^###\s+\d+\.\d+\s+'
    word_converted_count = len(re.findall(word_converted_pattern, md_content, re.MULTILINE))
    is_word_converted = word_converted_count >= 3
    
    # 找到所有核心章节的位置（使用动态识别）
    lines = md_content.split('\n')
    all_core_sections = find_all_core_sections(lines)
    
    # 处理所有核心章节内的行
    if all_core_sections:
        section_lines = []
        for section_start, section_end, section_name, section_number in all_core_sections:
            section_lines.extend(lines[section_start:section_end])
    else:
        section_lines = lines  # 如果没找到，处理全部（兜底）
    
    for line in section_lines:
        line_stripped = line.strip()
        
        if is_word_converted:
            # Word转换格式：支持带 # 前缀和不带 # 前缀的编号格式标题（支持空格或顿号分隔）
            # 匹配格式：### 3.1 标题 或 3.1 标题 或 ### 3.1、标题
            # 也匹配三级标题：3.1.1 标题 或 3.1.1、标题（不带###前缀）
            # 匹配所有核心章节的编号格式（3.x, 4.x等）
            match = re.match(r'^(?:#+\s+)?(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
            if match:
                number_str = match.group(1)
                title_text = match.group(2).strip()
                # 去除可能的 Markdown 格式符号
                title_text = re.sub(r'^#+\s*', '', title_text).strip()
                # 确保编号格式是二级标题（只有一个点）
                # 检查是否属于任何核心章节的编号范围
                if title_text and number_str.count('.') == 1:
                    # 检查编号是否属于任何核心章节（通过检查章节编号前缀）
                    for section_start, section_end, section_name, section_number in all_core_sections:
                        if section_number and number_str.startswith(f'{section_number}.'):
                            title_to_number[title_text] = number_str
                            break
                    # 如果没有找到匹配的章节编号，但编号格式正确，也添加（兜底）
                    if title_text not in title_to_number:
                        title_to_number[title_text] = number_str
            else:
                # 尝试匹配三级标题（数字.数字.数字格式，不带###前缀，支持空格或顿号分隔）
                level3_match = re.match(r'^(?:#+\s+)?(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                if level3_match:
                    number_str = level3_match.group(1)
                    title_text = level3_match.group(2).strip()
                    if title_text:
                        title_to_number[title_text] = number_str
                else:
                    # 尝试匹配不完整的编号格式：3.1. 标题（支持顿号）
                    incomplete_match = re.match(r'^(?:#+\s+)?(\d+\.\d+)\.\s*[\s、]+(.+)$', line_stripped)
                    if incomplete_match:
                        incomplete_number = incomplete_match.group(1)
                        title_text = incomplete_match.group(2).strip()
                        if title_text:
                            # 推断完整的编号（根据已有的三级标题数量）
                            # 这里简化处理：如果无法推断，使用不完整编号
                            # 在实际提取时会根据上下文推断完整编号
                            title_to_number[title_text] = incomplete_number
        else:
            # 原始MD格式：匹配所有核心章节下的二级标题（3.x, 4.x等格式）
            # 检查是否是标题行（以 ### 开头）
            if re.match(r'^###\s+', line_stripped):
                # 匹配所有核心章节的编号格式
                match = re.match(r'^###\s+(\d+\.\d+)(?!\.\d)[\s、]+(.+)$', line_stripped)
                if match:
                    number_str = match.group(1)
                    title_text = match.group(2).strip()
                    # 确保编号格式是二级标题（只有一个点）
                    # 检查编号是否属于任何核心章节的编号范围
                    if number_str.count('.') == 1:
                        for section_start, section_end, section_name, section_number in all_core_sections:
                            if section_number and number_str.startswith(f'{section_number}.'):
                                title_to_number[title_text] = number_str
                                break
                        # 如果没有找到匹配的章节编号，但编号格式正确，也添加（兜底）
                        if title_text not in title_to_number:
                            title_to_number[title_text] = number_str
            else:
                # 尝试匹配三级标题（数字.数字.数字格式，不带###前缀，支持空格或顿号分隔）
                level3_match = re.match(r'^(\d+\.\d+\.\d+)[\s、]+(.+)$', line_stripped)
                if level3_match:
                    number_str = level3_match.group(1)
                    title_text = level3_match.group(2).strip()
                    if title_text:
                        title_to_number[title_text] = number_str
                else:
                    # 尝试匹配不完整的编号格式：3.1. 标题（支持顿号）
                    incomplete_match = re.match(r'^(\d+\.\d+)\.\s*[\s、]+(.+)$', line_stripped)
                    if incomplete_match:
                        incomplete_number = incomplete_match.group(1)
                        title_text = incomplete_match.group(2).strip()
                        if title_text:
                            # 推断完整的编号（根据已有的三级标题数量）
                            # 这里简化处理：如果无法推断，使用不完整编号
                            # 在实际提取时会根据上下文推断完整编号
                            title_to_number[title_text] = incomplete_number
    
    # 过滤功能点列表
    if normalized_prd_active:
        from src.utils.feature_granularity import is_forced_generation_feature

        gen_exclude = list(generation_settings.get("feature_generation_exclude", []) or [])
        forced_modules = list(
            generation_settings.get("forced_generation_modules", []) or []
        )
        # 自动推导 forced_modules：如果未配置，与 global_cross_modules 同步
        global_prefix_pattern = str(generation_settings.get("global_cross_section_prefix", "2."))
        if not forced_modules:
            from src.utils.global_module_guard import _detect_global_modules_from_prd
            forced_modules = _detect_global_modules_from_prd(
                md_content, global_prefix_pattern=global_prefix_pattern
            )
        feature_titles = list(
            dict.fromkeys(
                f
                for f in feature_titles
                if f
                and (
                    is_forced_generation_feature(f, forced_modules)
                    or not any(kw in f for kw in gen_exclude)
                )
            )
        )
        print(f"最终提取到的功能点（已过滤）: {feature_titles}")
        filtered_feature_titles = feature_titles
    else:
        filtered_feature_titles = []
        seen_features = set()  # 用于去重

        for feature in feature_titles:
            print(f"🔍 [DEBUG] 开始处理功能点: '{feature}'")
            # 去重检查
            if feature in seen_features:
                print(f"   ⚠️ 跳过重复功能点: '{feature}'")
                continue
            seen_features.add(feature)
        
            # 基本验证：过滤掉明显不是标题的内容
            # 过滤掉表格行（包含 | 符号且长度较短）
            if '|' in feature and len(feature) < 50:
                print(f"⚠️  跳过表格行: {feature}")
                continue
        
            # 过滤掉日期格式
            if re.match(r'^日期[：:]\s*\d{4}-\d{2}-\d{2}', feature):
                print(f"⚠️  跳过日期格式: {feature}")
                continue
        
            # 过滤掉包含日期格式的内容
            if re.search(r'\d{4}-\d{2}-\d{2}', feature):
                print(f"⚠️  跳过包含日期: {feature}")
                continue
        
            # 过滤掉包含特殊符号的短文本（如 "≤ 置信度 < 0.7"）
            if len(feature) < 5 and re.search(r'[|≤≥<>*]', feature):
                print(f"⚠️  跳过特殊符号: {feature}")
                continue
        
            # 过滤掉包含数学符号或逻辑符号的长文本（如 "≤ 置信度 < 0.7：中等置信度"）
            if re.search(r'[≤≥<>]\s*[^\u4e00-\u9fa5a-zA-Z]', feature) or \
               re.search(r'[^\u4e00-\u9fa5a-zA-Z]\s*[≤≥<>]', feature):
                print(f"⚠️  跳过包含逻辑符号: {feature}")
                continue
        
            # 标题长度校验（允许极短的中文/英文单词，如“设置”、“函数”）
            # 只过滤长度为1的标题或超长标题
            if len(feature) < 2 or len(feature) > 100:
                print(f"⚠️  跳过长度不合理: {feature} (长度: {len(feature)})")
                continue
        
            # 标题不应该只包含符号、数字或特殊字符
            if re.match(r'^[^\u4e00-\u9fa5a-zA-Z]+$', feature):
                print(f"⚠️  跳过纯符号: {feature}")
                continue
        
            # 检查是否是参考章节或无效章节
            # 使用精确匹配：检查标题是否完全等于某个标识，或者标题是否以某个标识开头（作为章节标题）
            forced_modules = list(
                generation_settings.get("forced_generation_modules", []) or []
            )
            # 自动推导 forced_modules
            global_prefix_pattern = str(generation_settings.get("global_cross_section_prefix", "2."))
            if not forced_modules:
                from src.utils.global_module_guard import _detect_global_modules_from_prd
                forced_modules = _detect_global_modules_from_prd(
                    md_content, global_prefix_pattern=global_prefix_pattern
                )

            from src.utils.feature_granularity import is_forced_generation_feature
            is_forced = is_forced_generation_feature(feature, forced_modules)
            is_reference = (
                not is_forced
                and any(
                    feature == indicator
                    or feature.startswith(indicator + " ")
                    or feature.startswith(indicator + "：")
                    or feature.startswith(indicator + ":")
                    for indicator in reference_section_indicators
                )
            )
            is_invalid = any(
                feature == indicator or feature.startswith(indicator + " ") or feature.startswith(indicator + "：") or feature.startswith(indicator + ":")
                for indicator in invalid_section_indicators
            )
        
            # 额外的关键词过滤：只使用配置文件中的关键词
            # 合并无效章节、参考章节关键词
            # 注意：如果标题本身在core_section_indicators中，说明它是需要提取的功能点，不应该被过滤
            is_core_feature = any(indicator in feature for indicator in core_section_indicators)
        
            # 只使用配置文件中的关键词进行过滤
            # exclude_keywords 已经包含了 invalid_section_indicators
            # 对于非核心功能点，同时检查 reference_section_indicators
            if not is_core_feature and not is_forced:
                # 合并无效章节和参考章节关键词
                all_exclude_keywords = exclude_keywords + reference_section_indicators
                contains_exclude_keyword = any(keyword in feature for keyword in all_exclude_keywords)
            elif is_forced:
                contains_exclude_keyword = False
            else:
                # 如果是核心功能点，只检查无效章节关键词
                contains_exclude_keyword = any(keyword in feature for keyword in exclude_keywords)
        
            # 检查是否是子章节（编号格式为 数字.数字.数字，如 3.1.1、3.1.2）
            is_subsection = False
            is_not_core_section = False  # 不是核心章节
        
            # 获取所有核心章节的编号列表
            core_section_numbers = [
                section_number for _, _, _, section_number in all_core_sections 
                if section_number
            ]
        
            # 检查该功能点是否是三级标题，以及是否应该被保留
            # 如果该功能点已经在 feature_titles 中（即被主动提取），则应该保留
            # 首先检查是否是被主动提取的三级标题
            is_extracted_level3 = feature in extracted_level3_titles
        
            # 检查功能点是否在核心章节的内容范围内（用于处理编号格式不完整的情况）
            feature_in_core_section = False
            if all_core_sections:
                # 尝试在文档中查找该功能点标题，检查是否在核心章节范围内
                feature_title_clean = feature.strip()
                # 去除可能的编号前缀（如 ".1 标题" -> "标题"）
                feature_title_without_number = re.sub(r'^\.?\d+(?:\.\d+)*\s*', '', feature_title_clean)
            
                print(f"🔍 [DEBUG] 检查功能点 '{feature}' 是否在核心章节中:")
                print(f"   feature_title_clean: '{feature_title_clean}'")
                print(f"   feature_title_without_number: '{feature_title_without_number}'")
            
                # 对所有功能点都检查，不管是否有编号前缀
                for section_start, section_end, section_name, section_number in all_core_sections:
                    print(f"   检查核心章节 '{section_name}' (行 {section_start}-{section_end})")
                    matched_line_num = None
                    matched_reason = None
                    # 检查标题是否在核心章节内容中出现（支持多种格式）
                    # 1. 检查完整标题（包含编号）
                    # 2. 检查去除编号后的标题
                    # 3. 检查标题的关键部分（去除括号内容）
                    # 4. 检查是否匹配文档中的标题格式（如 "## 3.1 标题" 或 "### 3.1.1 标题"）
                    for i in range(section_start, min(section_end, len(lines))):
                        line = lines[i].strip()
                    
                        # 检查完整标题是否在行中
                        if feature_title_clean in line:
                            feature_in_core_section = True
                            matched_line_num = i
                            matched_reason = f"完整标题匹配: '{feature_title_clean}'"
                            break
                    
                        # 检查去除编号后的标题是否在行中（如果标题包含编号）
                        if feature_title_without_number != feature_title_clean:
                            if feature_title_without_number in line:
                                feature_in_core_section = True
                                matched_line_num = i
                                matched_reason = f"去除编号后匹配: '{feature_title_without_number}'"
                                break
                        # 如果标题本身没有编号前缀，直接检查标题是否在行中
                        elif not feature_title_clean.startswith('.'):
                            if feature_title_clean in line:
                                feature_in_core_section = True
                                matched_line_num = i
                                matched_reason = f"无编号前缀标题匹配: '{feature_title_clean}'"
                                break
                    
                        # 检查标题的关键部分（去除括号内容）是否匹配
                        # 例如 ".1 列表示例（增加筛选显示）" -> "列表示例"
                        # 或者 "列表示例（增加筛选显示）" -> "列表示例"
                        title_key_part = re.sub(r'[（(].*?[）)]', '', feature_title_without_number).strip()
                        if title_key_part and len(title_key_part) >= 3:
                            # 检查关键部分是否在行中
                            if title_key_part in line:
                                # 如果行是标题行（以 # 开头），则更可能是匹配的
                                if line.startswith('#'):
                                    feature_in_core_section = True
                                    matched_line_num = i
                                    matched_reason = f"关键部分在标题行匹配: '{title_key_part}'"
                                    break
                                # 或者检查关键部分前后是否有合理的分隔符（用于匹配正文中的标题）
                                elif re.search(rf'\b{re.escape(title_key_part)}\b', line):
                                    feature_in_core_section = True
                                    matched_line_num = i
                                    matched_reason = f"关键部分匹配: '{title_key_part}'"
                                    break
                    
                        # 对于没有编号前缀的标题，尝试匹配标题的关键部分
                        # 例如 "模块详情-编辑" 应该匹配 "## 3.2 模块详情-编辑"
                        if not feature_title_clean.startswith('.') and feature_title_without_number:
                            # 检查标题的关键部分是否在标题行中
                            if title_key_part and line.startswith('#'):
                                # 匹配格式：## 数字.数字 标题关键部分
                                if re.search(rf'^#+\s*\d+(?:\.\d+)*\s+.*?{re.escape(title_key_part)}', line):
                                    feature_in_core_section = True
                                    matched_line_num = i
                                    matched_reason = f"标题行关键部分匹配: '{title_key_part}'"
                                    break
                            # 或者直接检查完整标题是否在行中（允许前后有编号）
                            if feature_title_without_number in line and line.startswith('#'):
                                feature_in_core_section = True
                                matched_line_num = i
                                matched_reason = f"标题行完整匹配: '{feature_title_without_number}'"
                                break
                    
                        # 检查是否匹配文档中的标题格式
                        # 例如 ".1 列表示例" 应该匹配 "## 3.1 列表示例" 或 "### 3.1.1 列表示例"
                        if feature_title_without_number:
                            # 尝试匹配标题行格式：## 3.1 标题 或 ### 3.1.1 标题
                            # 使用更灵活的匹配：允许标题前后有空格或其他字符
                            title_pattern = re.escape(feature_title_without_number)
                            # 匹配格式：## 数字.数字 标题 或 ### 数字.数字.数字 标题
                            # 允许标题前后有空格、括号等
                            if re.search(rf'^#+\s*\d+(?:\.\d+)*\s+.*?{title_pattern}', line):
                                feature_in_core_section = True
                                matched_line_num = i
                                matched_reason = f"标题行正则匹配: '{feature_title_without_number}'"
                                break
                            # 也尝试匹配：如果标题的关键部分在标题行中
                            if title_key_part and line.startswith('#'):
                                if re.search(rf'^#+\s*\d+(?:\.\d+)*\s+.*?{re.escape(title_key_part)}', line):
                                    feature_in_core_section = True
                                    matched_line_num = i
                                    matched_reason = f"标题行关键部分正则匹配: '{title_key_part}'"
                                    break
                
                    if feature_in_core_section:
                        print(f"   ✓ 匹配成功！行 {matched_line_num}: {matched_reason}")
                        if matched_line_num is not None:
                            print(f"   匹配的行内容: {lines[matched_line_num].strip()[:100]}")
                        break
                    else:
                        print(f"   ✗ 在核心章节 '{section_name}' 中未找到匹配")
            
                if not feature_in_core_section:
                    print(f"   ✗ 功能点 '{feature}' 在所有核心章节中都未找到匹配")
        
            if feature in title_to_number:
                number_str = title_to_number[feature]
                # 如果编号包含两个或更多小数点（如 3.1.1），则是子章节
                if number_str.count('.') >= 2:
                    # 检查该三级标题是否是被主动提取的（即其父二级标题下没有其他二级标题）
                    # 如果该功能点在 feature_titles 中，说明是被主动提取的，应该保留
                    # 这里通过检查编号来判断：如果该三级标题的父二级标题下没有其他二级标题，
                    # 则该三级标题应该被提取
                    parent_level2 = '.'.join(number_str.split('.')[:2])  # 获取父二级标题编号
                    # 检查文档中该父二级标题下是否有其他二级标题
                    has_other_level2 = False
                    parent_level2_index = -1
                    for i, line in enumerate(lines):
                        line_stripped = line.strip()
                        match = re.match(r'^(?:###\s+)?(\d+\.\d+)(?!\.\d)\s+(.+)$', line_stripped)
                        if match:
                            other_number = match.group(1)
                            if other_number == parent_level2:
                                parent_level2_index = i
                            elif other_number.count('.') == 1 and other_number != parent_level2:
                                # 检查是否是同级或更高级的二级标题
                                parent_num = parent_level2.split('.')[0]
                                other_parent = other_number.split('.')[0]
                                if parent_level2_index != -1 and i > parent_level2_index:
                                    if other_parent == parent_num or int(other_parent) > int(parent_num):
                                        has_other_level2 = True
                                        break
                
                    # 如果父二级标题下没有其他二级标题，则该三级标题应该被保留
                    if not has_other_level2:
                        is_extracted_level3 = True
                        is_subsection = False  # 不要过滤掉被主动提取的三级标题
                # 检查编号是否属于任何核心章节的编号范围
                elif core_section_numbers:
                    # 检查编号是否以任何核心章节编号开头（如3.x, 4.x等）
                    belongs_to_core = any(
                        number_str.startswith(f'{section_num}.') 
                        for section_num in core_section_numbers
                    )
                    if not belongs_to_core:
                        # 如果编号不在核心章节范围内，但功能点在核心章节内容中，则保留
                        if not feature_in_core_section:
                            is_not_core_section = True
            else:
                # 如果不在 title_to_number 中，检查标题本身是否包含编号
                # 直接检查标题是否匹配三级标题格式（如 "3.1.1 用户管理列表"）
                if re.match(r'^\d+\.\d+\.\d+\s+', feature):
                    # 如果该功能点在 feature_titles 中，说明是被主动提取的，应该保留
                    # 这里简化处理：如果标题格式是三级标题，但已经在 feature_titles 中，则保留
                    is_extracted_level3 = True
                    is_subsection = False  # 不要过滤掉被主动提取的三级标题
                # 检查是否是其他章节的标题
                number_match = re.search(r'^\.?(\d+)(?:\.(\d+))?(?:\.(\d+))?\s+', feature)
                if number_match:
                    # 匹配编号格式：.1、.1.1、3.1、3.1.1 等
                    first_num = number_match.group(1)
                    second_num = number_match.group(2)
                    third_num = number_match.group(3)
                
                    # 如果编号以.开头（如 .1），尝试补全为核心章节编号
                    if feature.startswith('.'):
                        # 尝试补全编号：如果核心章节编号是3，则.1补全为3.1
                        if core_section_numbers and second_num:
                            # .1.1 格式，补全为 3.1.1
                            for section_num in core_section_numbers:
                                full_number = f"{section_num}.{first_num}.{second_num}"
                                if third_num:
                                    full_number = f"{section_num}.{first_num}.{second_num}.{third_num}"
                                # 检查补全后的编号是否在核心章节范围内
                                if any(full_number.startswith(f'{s}.') for s in core_section_numbers):
                                    feature_in_core_section = True
                                    break
                        elif core_section_numbers:
                            # .1 格式，补全为 3.1
                            for section_num in core_section_numbers:
                                full_number = f"{section_num}.{first_num}"
                                # 检查补全后的编号是否在核心章节范围内
                                if any(full_number.startswith(f'{s}.') for s in core_section_numbers):
                                    feature_in_core_section = True
                                    break
                    else:
                        # 正常编号格式（如 3.1）
                        number_str = number_match.group(0).strip()
                        if number_str.count('.') == 1 and core_section_numbers:
                            belongs_to_core = any(
                                number_str.startswith(f'{section_num}.') 
                                for section_num in core_section_numbers
                            )
                            if not belongs_to_core:
                                # 如果编号不在核心章节范围内，但功能点在核心章节内容中，则保留
                                if not feature_in_core_section:
                                    is_not_core_section = True
                # 如果标题包含"Q-"（如"Q-01"），说明是补充说明章节的内容
                elif re.search(r'Q-\d+', feature):
                    is_not_core_section = True
                # 如果功能点在核心章节内容中，即使编号格式不完整也保留
                elif feature_in_core_section:
                    # 功能点在核心章节内容中，保留
                    pass
        
            # 综合判断：只有通过所有检查的标题才保留
            # 如果是被主动提取的三级标题，不要因为 is_subsection 或 contains_exclude_keyword 而被过滤
            if is_extracted_level3:
                is_subsection = False
                contains_exclude_keyword = False  # 被主动提取的三级标题不应该被排除关键词过滤
        
            # 如果功能点在核心章节内容中，即使编号格式不完整也保留
            if feature_in_core_section:
                is_not_core_section = False
                print(f"✓ 功能点 '{feature}' 在核心章节内容中，保留（编号格式可能不完整）")
        
            print(f"🔍 [DEBUG] 功能点 '{feature}' 过滤检查结果:")
            print(f"   is_reference: {is_reference}")
            print(f"   is_invalid: {is_invalid}")
            print(f"   is_subsection: {is_subsection}, is_extracted_level3: {is_extracted_level3}")
            print(f"   is_not_core_section: {is_not_core_section}")
            print(f"   contains_exclude_keyword: {contains_exclude_keyword}")
            print(f"   feature_in_core_section: {feature_in_core_section}")
        
            if is_reference or is_invalid or (is_subsection and not is_extracted_level3) or (is_not_core_section and not feature_in_core_section) or contains_exclude_keyword:
                if is_subsection:
                    print(f"⚠️  跳过于章节: {feature} (编号: {title_to_number.get(feature, '未知')})")
                elif is_not_core_section and not feature_in_core_section:
                    print(f"⚠️  跳过非核心章节: {feature} (编号: {title_to_number.get(feature, '未知')})")
                elif contains_exclude_keyword:
                    print(f"⚠️  跳过包含排除关键词: {feature}")
                else:
                    print(f"⚠️  跳过参考/无效章节: {feature}")
                continue
        
            # 通过所有检查，添加到结果列表
            print(f"✓ 功能点 '{feature}' 通过所有检查，保留")
            filtered_feature_titles.append(feature)

    # 最终去重（虽然前面已经去重，但为了保险再执行一次）
    if not normalized_prd_active:
        feature_titles = list(dict.fromkeys(filtered_feature_titles))  # 保持顺序的去重
        print(f"最终提取到的功能点（已过滤）: {feature_titles}")

    # 无「产品需求详述」的短模块 PRD：优先用 ## N. 标题作为可测模块
    try:
        from src.utils.feature_module_extract import extract_standalone_h2_modules

        h2_modules = extract_standalone_h2_modules(
            md_content,
            reference_keywords=reference_section_indicators,
            invalid_keywords=invalid_section_indicators,
        )
        core_found = bool(all_core_sections)
        overview_only = bool(feature_titles) and all(
            any(
                kw and kw in f
                for kw in (
                    "目标",
                    "用户故事",
                    "相关用户角色",
                    "概述",
                    "进入方式",
                    "埋点",
                )
            )
            for f in feature_titles
        )
        if h2_modules and (not core_found) and (not feature_titles or overview_only):
            feature_titles = h2_modules
            print(f"📐 无核心章节，改用 ## 模块标题（{len(feature_titles)}）: {feature_titles}")
    except Exception as h2_exc:
        print(f"⚠️ ## 模块兜底提取失败（继续原列表）: {h2_exc}")

    if not feature_titles:
        raise ValueError("未识别到可测功能模块，请检查需求文档结构")

    # 功能点颗粒度：按业务模块生成，全局/术语不进并发；禁止按 #### 模板子标题拆分
    original_module_desc_map = {
        feat: extract_section_content(md_content, feat) or ""
        for feat in feature_titles
    }
    feature_desc_map = dict(original_module_desc_map)
    gran_cfg = load_granularity_settings()
    processing_units, gen_feature_names, ref_feature_names, ref_feature_appendix = balance_processing_units(
        feature_titles,
        feature_desc_map,
        min_feature_chars=int(gran_cfg["min_feature_chars"]),
        max_feature_chars=int(gran_cfg["max_feature_chars"]),
        max_feature_splits=int(gran_cfg["max_feature_splits"]),
        generation_exclude=gran_cfg["generation_exclude"],
        reference_section_indicators=gran_cfg["reference_section_indicators"],
        template_subheadings=gran_cfg["template_subheadings"],
        merge_short_features=bool(gran_cfg["merge_short_features"]),
        forced_generation_modules=gran_cfg["forced_generation_modules"],
    )
    # 自动推导 forced_generation_modules：如果未配置，从 PRD 动态提取
    if not gran_cfg["forced_generation_modules"]:
        from src.utils.global_module_guard import _detect_global_modules_from_prd
        deduced = _detect_global_modules_from_prd(
            md_content, global_prefix_pattern=gran_cfg["global_prefix_pattern"]
        )
        if deduced:
            print(f"📐 颗粒度均衡：自动推导强制生成模块 {deduced}")
            # 重新执行 balance_processing_units
            processing_units, gen_feature_names, ref_feature_names, ref_feature_appendix = balance_processing_units(
                feature_titles,
                feature_desc_map,
                min_feature_chars=int(gran_cfg["min_feature_chars"]),
                max_feature_chars=int(gran_cfg["max_feature_chars"]),
                max_feature_splits=int(gran_cfg["max_feature_splits"]),
                generation_exclude=gran_cfg["generation_exclude"],
                reference_section_indicators=gran_cfg["reference_section_indicators"],
                template_subheadings=gran_cfg["template_subheadings"],
                merge_short_features=bool(gran_cfg["merge_short_features"]),
                forced_generation_modules=deduced,
            )

    feature_titles = [name for name, _ in processing_units]
    feature_desc_map = {name: text for name, text in processing_units}
    print(
        f"📦 功能点颗粒度均衡完成：提取={len(filtered_feature_titles)}，"
        f"并发生成={len(gen_feature_names)}，仅参考={len(ref_feature_names)}，"
        f"任务数={len(feature_titles)}，阈值[min={gran_cfg['min_feature_chars']}, "
        f"max={gran_cfg['max_feature_chars']}]"
    )
    if ref_feature_names:
        print(f"ℹ️  以下功能点仅作 reference，不单独调 LLM：{ref_feature_names}")

    # 关键词提取后不再需要 process_md_content 副本
    processed_content = None

    capability_budget_enabled = bool(
        generation_settings.get("capability_budget_enabled", True)
    )
    module_budget_base = int(generation_settings.get("module_budget_base", 3))
    module_budget_per_cap = int(
        generation_settings.get("module_budget_per_capability", 2)
    )
    max_cases_module_total = int(
        generation_settings.get("max_cases_per_module_total", 25)
    )
    two_phase_scenario_enabled = bool(
        generation_settings.get("two_phase_scenario_enabled", True)
    )
    reference_on_demand_enabled = bool(
        generation_settings.get("reference_on_demand_enabled", True)
    )
    reference_on_demand_max_chars = int(
        generation_settings.get("reference_on_demand_max_chars", 2500)
    )
    post_merge_trim_enabled = bool(
        generation_settings.get("post_merge_trim_enabled", True)
    )
    post_merge_validation_enabled = bool(
        generation_settings.get("post_merge_validation_enabled", True)
    )
    feature_point_whitelist_enabled = bool(
        generation_settings.get("feature_point_whitelist_enabled", True)
    )
    capability_guard_enabled = bool(
        generation_settings.get("capability_guard_enabled", True)
    )
    capability_guard_terms = list(
        generation_settings.get(
            "capability_guard_terms",
            ["分页", "搜索", "筛选", "排序"],
        )
    )
    module_domain_guard_enabled = bool(
        generation_settings.get("module_domain_guard_enabled", True)
    )
    trim_quality_rank_enabled = bool(
        generation_settings.get("trim_quality_rank_enabled", True)
    )
    min_p0_per_module = int(generation_settings.get("min_p0_per_module", 1))
    min_total_per_module = int(generation_settings.get("min_total_per_module", 1))
    module_floor_overrides = dict(
        generation_settings.get("module_floor_overrides", {}) or {}
    )
    global_cross_modules = list(generation_settings.get("global_cross_modules", []) or [])
    # 自动推导：如果未配置 global_cross_modules，从 PRD 动态提取
    global_prefix_pattern = str(generation_settings.get("global_cross_section_prefix", "2."))
    if not global_cross_modules:
        from src.utils.global_module_guard import _detect_global_modules_from_prd
        global_cross_modules = _detect_global_modules_from_prd(
            md_content, global_prefix_pattern=global_prefix_pattern
        )
        if global_cross_modules:
            print(f"📐 自动推导全局跨模块章节: {global_cross_modules}")
    # forced_generation_modules 与 global_cross_modules 保持同步
    forced_generation_modules = list(generation_settings.get("forced_generation_modules", []) or [])
    if not forced_generation_modules and global_cross_modules:
        forced_generation_modules = list(global_cross_modules)
        print(f"📐 自动推导强制生成模块: {forced_generation_modules}")
    persona_scenarios_enabled = bool(
        generation_settings.get("persona_scenarios_enabled", True)
    )
    scenario_coherence_guard_enabled = bool(
        generation_settings.get("scenario_coherence_guard_enabled", True)
    )

    prd_item_index = build_prd_item_index(
        md_content,
        title_bodies=original_module_desc_map,
    )
    item_trim_base = int(generation_settings.get("item_trim_base", module_budget_base))
    item_trim_per_item = int(
        generation_settings.get("item_trim_per_item", module_budget_per_cap)
    )

    module_budgets: dict = {}
    if capability_budget_enabled:
        for feat, desc in original_module_desc_map.items():
            item_count = len(extract_testable_items_from_module(feat, desc))
            if item_count < 1:
                item_count = max(1, len(extract_module_capabilities(desc)))
            module_budgets[feat] = compute_trim_budget_from_items(
                item_count,
                base=item_trim_base,
                per_item=item_trim_per_item,
                max_module_total=max_cases_module_total,
            )
        print(
            f"📐 模块条目预算已计算：{len(module_budgets)} 个模块，"
            f"公式 min({max_cases_module_total}, {item_trim_base}+PRD条目数×{item_trim_per_item})"
        )

    all_test_cases = []

    # 提取参考文档的内容（概述、背景、全局说明等章节，作为上下文背景）
    reference_content = extract_reference_content(md_content)
    print(f"引用文档内容长度: {len(reference_content)}")
    if reference_content:
        print(f"引用文档内容预览: {reference_content[:200]}...")

    # 预生成全局术语表：为并发任务提供统一术语约束，降低跨功能点命名漂移
    glossary_enabled = bool(generation_settings.get("global_glossary_enabled", True))
    glossary_max_items = int(generation_settings.get("global_glossary_max_items", 30))
    glossary_max_chars = int(generation_settings.get("global_glossary_max_chars", 1500))
    glossary_content = ""
    if glossary_enabled:
        glossary_content = extract_global_glossary(
            md_content,
            max_items=glossary_max_items,
            max_chars=glossary_max_chars,
        )
        if glossary_content:
            print(
                f"📚 全局术语表已生成：items<={glossary_max_items}, "
                f"length={len(glossary_content)}"
            )

    merged_reference_content = reference_content
    if ref_feature_appendix:
        merged_reference_content = (
            f"{ref_feature_appendix}\n\n{merged_reference_content}".strip()
            if merged_reference_content
            else ref_feature_appendix
        )
    reference_pool = merged_reference_content

    structured_parse_enabled = bool(generation_settings.get("structured_parse_enabled", True))
    structured_parse_max_chars = int(generation_settings.get("structured_parse_max_chars", 2000))
    scenario_layer_enabled = bool(generation_settings.get("scenario_layer_enabled", True))
    max_cases_p0 = int(generation_settings.get("max_cases_per_feature_p0", 3))
    max_cases_p1 = int(generation_settings.get("max_cases_per_feature_p1", 4))
    max_cases_total = int(generation_settings.get("max_cases_per_feature_total", 8))
    trim_excess_cases_enabled = bool(generation_settings.get("trim_excess_cases_enabled", True))
    test_point_plan_enabled = bool(generation_settings.get("test_point_plan_enabled", True))
    test_point_post_merge_trim = bool(
        generation_settings.get("test_point_post_merge_trim", False)
    )
    # 测点模式下放宽生成期数量上限，避免清单条目被截断
    if test_point_plan_enabled:
        max_cases_p0 = max(max_cases_p0, 20)
        max_cases_p1 = max(max_cases_p1, 40)
        max_cases_total = max(max_cases_total, 60)
        trim_excess_cases_enabled = False

    prd_constraints = {}
    if structured_parse_enabled:
        extra_state_patterns = settings.get("state_line_extra_patterns") or []
        prd_constraints = extract_prd_constraints(md_content, extra_state_patterns=extra_state_patterns)
        if not reference_on_demand_enabled:
            constraints_block = format_constraints_for_prompt(
                prd_constraints,
                max_chars=structured_parse_max_chars,
            )
            if constraints_block:
                merged_reference_content = f"{constraints_block}\n\n{merged_reference_content}".strip()
                reference_pool = merged_reference_content
            print(
                f"📋 PRD 结构化约束已注入："
                f"goals={len(prd_constraints.get('goals', []))}, "
                f"states={len(prd_constraints.get('states', []))}, "
                f"constraints={len(prd_constraints.get('constraints', []))}"
            )
    if glossary_content and not reference_on_demand_enabled:
        merged_reference_content = (
            f"{glossary_content}\n\n"
            "## 术语一致性要求\n"
            "以下并发生成的所有功能点必须优先复用上述术语，避免同义改写。\n\n"
            f"{merged_reference_content}".strip()
        ).strip()
        reference_pool = merged_reference_content
    elif glossary_content and reference_on_demand_enabled:
        print(f"📚 全局术语表按需注入（max_chars={reference_on_demand_max_chars}）")

    if scenario_layer_enabled:
        if capability_budget_enabled:
            print(
                f"🧭 场景分层已启用：按模块能力点动态预算，"
                f"上限 min({max_cases_module_total}, {module_budget_base}+N×{module_budget_per_cap})"
            )
        else:
            print(
                f"🧭 场景分层已启用：P0≤{max_cases_p0}, P1≤{max_cases_p1}, 合计≤{max_cases_total}"
            )

    trim_stats = {"removed": 0}
    validation_stats = {
        "removed_whitelist": 0,
        "removed_capability": 0,
        "post_merge_trimmed": 0,
    }

    # 为每个功能点生成测试用例（并发执行）
    import concurrent.futures
    from concurrent.futures import ThreadPoolExecutor, as_completed

    memory_flags = apply_memory_efficient_runtime(
        generation_settings,
        all_settings.get("format", {}),
        agent=agent,
    )
    if memory_flags["enabled"]:
        print(
            "🧠 低内存模式：串行 LLM、缩小 prompt/token 上限、"
            "合并后释放 feature_results"
        )

    def process_single_feature(feature: str) -> tuple[str, str]:
        """处理单个功能点，返回 (feature, test_cases)"""
        try:
            import time
            print(f"\n🚀 正在处理功能点: {feature}")

            # 获取特定标题下的内容（使用颗粒度均衡后的文本）
            desc = feature_desc_map.get(feature, "")
            canonical_feature = _canonical_module_title(feature)
            print(f"功能点'{feature}'的内容长度: {len(desc)}")

            if not desc:
                print(f"ℹ️  功能点'{feature}'内容为空，跳过生成（避免无依据幻觉）")
                return feature, f"\n\n## {canonical_feature}\n\n⚠️ 该模块正文为空，未生成用例"

            if capability_budget_enabled and canonical_feature in module_budgets:
                feat_p0, feat_p1, feat_total = module_budgets[canonical_feature]
            else:
                feat_p0, feat_p1, feat_total = max_cases_p0, max_cases_p1, max_cases_total
            print(
                f"📐 模块预算：P0≤{feat_p0}, P1≤{feat_p1}, 合计≤{feat_total}"
            )

            per_feature_reference = merged_reference_content
            if reference_on_demand_enabled:
                constraints_snippet = ""
                if structured_parse_enabled and prd_constraints:
                    constraints_snippet = format_constraints_for_prompt(
                        prd_constraints,
                        max_chars=min(800, structured_parse_max_chars),
                    )
                per_feature_reference = build_on_demand_reference(
                    canonical_feature,
                    desc,
                    reference_pool,
                    glossary=glossary_content,
                    constraints_snippet=constraints_snippet,
                    max_chars=reference_on_demand_max_chars,
                )
            
            # 调用 run 生成该功能的测试用例，传入category参数
            # 添加超时保护，防止单个任务无限期阻塞
            test_cases = None
            gen_elapsed = None  # 实际生成耗时
            try:
                # 标记开始生成，避免排队阶段被误判为超时
                gen_start_time = time.time()
                task_monitor.setdefault(feature, {})['gen_start_time'] = gen_start_time
                task_monitor.setdefault(feature, {})['status'] = 'generating'
                feature_gen_start_times[feature] = gen_start_time

                feature_content = f"## {canonical_feature}\n{desc}".strip()
                scenario_plan = ""
                test_point_plan = ""
                if test_point_plan_enabled:
                    tp_entries = build_test_point_plan(canonical_feature, desc)
                    test_point_plan = render_test_point_plan(tp_entries)
                    task_monitor.setdefault(feature, {})["test_point_count"] = len(
                        tp_entries
                    )
                elif scenario_layer_enabled:
                    scenario_plan = build_feature_scenario_plan(
                        canonical_feature,
                        desc,
                        prd_constraints,
                        max_p0=feat_p0,
                        max_p1=feat_p1,
                        max_total=feat_total,
                        two_phase=two_phase_scenario_enabled,
                        persona_scenarios_enabled=persona_scenarios_enabled,
                    )
                result = agent.run(
                    user_query=f"{canonical_feature}",
                    content=feature_content,
                    reference_content=per_feature_reference,
                    category=category,  # 传入category参数
                    prd_path=prd_path,  # 传入prd_path参数
                    usecase_path=usecase_path,  # 传入usecase_path参数
                    use_knowledge_base=use_knowledge_base,  # 传入use_knowledge_base参数
                    scenario_plan=scenario_plan,
                    test_point_plan=test_point_plan,
                    max_cases_p0=None if test_point_plan_enabled else (
                        feat_p0 if scenario_layer_enabled else None
                    ),
                    max_cases_p1=None if test_point_plan_enabled else (
                        feat_p1 if scenario_layer_enabled else None
                    ),
                    max_cases_total=None if test_point_plan_enabled else (
                        feat_total if scenario_layer_enabled else None
                    ),
                )
                
                # 标记生成结束，进入后处理阶段
                gen_end_time = time.time()
                task_monitor.setdefault(feature, {})['gen_end_time'] = gen_end_time
                task_monitor.setdefault(feature, {})['status'] = 'post_processing'

                # 处理新的返回结构（字典）或旧的返回结构（字符串）
                if isinstance(result, dict):
                    test_cases = result.get('test_cases', '')
                    gen_elapsed = result.get('gen_elapsed', None)
                    gen_start_time = result.get('gen_start_time', None)
                    # 将实际生成耗时存储到共享变量中
                    if gen_elapsed is not None:
                        feature_gen_times[feature] = gen_elapsed
                    # 将LLM提交时间点存储到共享变量中（用于计算"生成中"的实时耗时）
                    if gen_start_time is not None:
                        feature_gen_start_times[feature] = gen_start_time
                else:
                    # 兼容旧的返回结构（字符串）
                    test_cases = result
            except Exception as run_exc:
                print(f"❌ 功能点'{feature}'调用agent.run()时发生异常: {run_exc}")
                import traceback
                print(f"   详细错误: {traceback.format_exc()}")
                task_monitor.setdefault(feature, {})['status'] = 'error'
                return feature, f"\n\n## {feature}\n\n❌ 测试用例生成失败: {run_exc}"
            
            # 确保 test_cases 不为 None，如果为 None 则使用错误信息
            if test_cases is None:
                print(f"⚠️  功能点'{feature}'生成用例返回None，使用错误信息")
                test_cases = f"\n\n## {feature}\n\n❌ 测试用例生成失败: LLM返回None"

            if (
                trim_excess_cases_enabled
                and test_cases
                and "失败" not in test_cases
            ):
                trimmed, removed = trim_excess_cases_in_block(
                    test_cases,
                    max_p0=feat_p0,
                    max_p1=feat_p1,
                    max_total=feat_total,
                )
                if removed > 0:
                    print(
                        f"✂️  功能点'{feature}' 裁剪过量用例：删除 {removed} 条 "
                        f"(上限 total={max_cases_total})"
                    )
                    trim_stats["removed"] += removed
                    test_cases = trimmed
            
            # 对生成的用例进行初步去重处理（去除操作步骤中的重复）
            if test_cases and "失败" not in test_cases:
                print(f"  📝 [DEBUG] 功能点'{feature}' - LLM原始生成内容长度: {len(test_cases)}")
                # 检查原始生成内容是否包含完整字段
                has_priority = "优先级" in test_cases
                has_operation_steps = "操作步骤" in test_cases
                has_expected_result = "预期结果" in test_cases
                has_case_dependency = "用例依赖" in test_cases
                print(f"  📝 [DEBUG] 功能点'{feature}' - LLM原始生成字段检查: 优先级={has_priority}, 操作步骤={has_operation_steps}, 预期结果={has_expected_result}, 用例依赖={has_case_dependency}")
                
                local_dedup_enabled = bool(generation_settings.get("local_dedup_enabled", False))
                if local_dedup_enabled and len(test_cases) <= 20000:
                    test_cases_before = test_cases
                    try:
                        test_cases = remove_duplicate_operation_steps(test_cases)
                    except Exception as dedup_exc:
                        print(f"⚠️  功能点'{feature}'去重处理失败: {dedup_exc}，使用原始内容")
                        test_cases = test_cases_before
                    
                    # 检查处理后是否丢失字段
                    has_priority_after = "优先级" in test_cases
                    has_operation_steps_after = "操作步骤" in test_cases
                    has_expected_result_after = "预期结果" in test_cases
                    has_case_dependency_after = "用例依赖" in test_cases
                    if (has_priority != has_priority_after or has_operation_steps != has_operation_steps_after or 
                        has_expected_result != has_expected_result_after or has_case_dependency != has_case_dependency_after):
                        print(f"  ⚠️ [DEBUG] 功能点'{feature}' - remove_duplicate_operation_steps 处理后字段丢失!")
                        print(f"     之前: 优先级={has_priority}, 操作步骤={has_operation_steps}, 预期结果={has_expected_result}, 用例依赖={has_case_dependency}")
                        print(f"     之后: 优先级={has_priority_after}, 操作步骤={has_operation_steps_after}, 预期结果={has_expected_result_after}, 用例依赖={has_case_dependency_after}")
                else:
                    if local_dedup_enabled and len(test_cases) > 20000:
                        print(
                            f"ℹ️  功能点'{feature}'输出过长({len(test_cases)}字符)，"
                            f"跳过本地去重以防卡死"
                        )
                    else:
                        print(f"ℹ️  功能点'{feature}'本地去重已关闭，跳过该步骤")
            
            task_monitor.setdefault(feature, {})['status'] = 'completed'
            task_monitor.setdefault(feature, {})['end_time'] = time.time()
            if memory_flags.get("clear_kb_each_feature") and hasattr(agent, "clear_kb_cache"):
                agent.clear_kb_cache()
            return feature, test_cases
        except Exception as exc:
            # 捕获所有未预期的异常，防止线程卡住
            print(f"❌ 功能点'{feature}'处理时发生未预期异常: {exc}")
            import traceback
            print(f"   详细错误: {traceback.format_exc()}")
            task_monitor.setdefault(feature, {})['status'] = 'error'
            return feature, f"\n\n## {feature}\n\n❌ 测试用例生成失败: 未预期的异常 - {exc}"
    
    # 检查是否有功能点需要处理（禁止返回空字符串冒充成功）
    if not feature_titles:
        raise ValueError(
            "未找到任何可生成的功能点（可能均被判为参考章节）。"
            "请检查需求文档是否包含可测功能模块。"
        )
    
    # 使用线程池并发处理所有功能点
    configured_max_workers = generation_settings.get("max_workers", 5)
    max_workers = max(1, min(len(feature_titles), int(configured_max_workers)))  # 至少1个并发，最多配置上限
    print(f"\n🚀 开始并发处理 {len(feature_titles)} 个功能点，并发数: {max_workers}")
    
    feature_results = {}
    # 任务监控：记录每个任务的开始时间和状态
    task_monitor = {}  # {feature: {'start_time': float, 'gen_start_time': float, 'gen_elapsed': float, 'status': str, 'future': Future}}
    # 用于存储每个功能点的实际生成耗时（从"✍️ 开始生成测试用例..."开始）
    feature_gen_times = {}  # {feature: gen_elapsed}
    # 用于存储每个功能点的LLM提交时间点（用于计算"生成中"的实时耗时）
    feature_gen_start_times = {}  # {feature: gen_start_time}
    
    try:
        import time
        from concurrent.futures import as_completed, TimeoutError as FutureTimeoutError
        from datetime import datetime
        
        start_time = time.time()
        global_timeout = int(generation_settings.get("global_timeout", 7200))
        heartbeat_interval = int(generation_settings.get("heartbeat_interval", 60))
        heartbeat_enabled = bool(generation_settings.get("heartbeat_enabled", True))
        simplified_concurrency = bool(generation_settings.get("simplified_concurrency", True))
        task_timeout = int(generation_settings.get("task_timeout", 600))
        force_timeout = int(generation_settings.get("force_timeout", 900))
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务并记录开始时间
            print(f"📊 [DEBUG] 提交 {len(feature_titles)} 个任务到线程池...")
            future_to_feature = {}
            for feature in feature_titles:
                future = executor.submit(process_single_feature, feature)
                future_to_feature[future] = feature
                task_monitor[feature] = {
                    'start_time': time.time(),
                    'status': 'running',
                    'future': future
                }
            print(f"📊 [DEBUG] 所有任务已提交，开始等待结果...")
            print(f"📊 [DEBUG] 待处理功能点列表: {list(future_to_feature.values())}")
            print(f"📊 [DEBUG] 全局超时设置: {global_timeout}秒（{global_timeout//60}分钟）")
            print(f"📊 [DEBUG] 任务超时设置: {task_timeout}秒（{task_timeout//60}分钟）")
            print(f"📊 [DEBUG] 强制超时设置: {force_timeout}秒（{force_timeout//60}分钟）")
            
            last_heartbeat = time.time()
            completed_futures = set()  # 记录已处理完成的future

            # 简化并发路径：直接消费 as_completed，不做复杂轮询/心跳状态机
            if simplified_concurrency:
                print("📊 [简化并发] 启用简化收集路径")
                try:
                    for future in as_completed(future_to_feature, timeout=global_timeout):
                        feature = future_to_feature[future]
                        try:
                            result_feature, test_cases = future.result(timeout=0.2)
                            original_feature = future_to_feature.get(future, result_feature)
                            if original_feature != result_feature:
                                result_feature = original_feature
                            feature_results[result_feature] = test_cases
                            task_monitor[result_feature]["status"] = "completed"
                        except Exception as exc:
                            feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: {exc}"
                            task_monitor[feature]["status"] = "error"
                        completed_futures.add(future)
                except FutureTimeoutError:
                    elapsed_time = time.time() - start_time
                    print(f"⏱️ [简化并发] 全局超时（{elapsed_time:.1f}s），回收已完成任务并标记未完成任务")
                    for future, feature in future_to_feature.items():
                        if future in completed_futures:
                            continue
                        if future.done() and not future.cancelled():
                            try:
                                result_feature, test_cases = future.result(timeout=0.2)
                                feature_results[result_feature] = test_cases
                                task_monitor[result_feature]["status"] = "completed"
                            except Exception as exc:
                                feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: {exc}"
                                task_monitor[feature]["status"] = "error"
                        else:
                            future.cancel()
                            feature_results[feature] = (
                                f"\n\n## {feature}\n\n❌ 测试用例生成失败: 全局超时（>{global_timeout}秒）"
                            )
                            task_monitor[feature]["status"] = "timeout"
                        completed_futures.add(future)
                print(f"📊 [简化并发] 完成收集：{len(feature_results)}/{len(feature_titles)}")
            
            if not simplified_concurrency:
                print("📊 [兼容路径] 使用精简版旧并发收集（已关闭复杂心跳状态机）")
                try:
                    for future in as_completed(future_to_feature, timeout=global_timeout):
                        feature = future_to_feature[future]
                        try:
                            result_feature, test_cases = future.result(timeout=0.2)
                            original_feature = future_to_feature.get(future, result_feature)
                            if original_feature != result_feature:
                                result_feature = original_feature
                            feature_results[result_feature] = test_cases
                            task_monitor[result_feature]["status"] = "completed"
                        except Exception as exc:
                            feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: {exc}"
                            task_monitor[feature]["status"] = "error"
                        completed_futures.add(future)
                except FutureTimeoutError:
                    elapsed_time = time.time() - start_time
                    print(f"⏱️ [兼容路径] 全局超时（{elapsed_time:.1f}s），标记剩余任务为超时")
                    for future, feature in future_to_feature.items():
                        if future in completed_futures:
                            continue
                        if future.done() and not future.cancelled():
                            try:
                                result_feature, test_cases = future.result(timeout=0.2)
                                feature_results[result_feature] = test_cases
                                task_monitor[result_feature]["status"] = "completed"
                            except Exception as recover_exc:
                                feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: {recover_exc}"
                                task_monitor[feature]["status"] = "error"
                        else:
                            future.cancel()
                            feature_results[feature] = (
                                f"\n\n## {feature}\n\n❌ 测试用例生成失败: 全局超时（>{global_timeout}秒）"
                            )
                            task_monitor[feature]["status"] = "timeout"
                        completed_futures.add(future)
            
            print(f"📊 [DEBUG] 主循环已退出，开始处理结果...")
            print(f"📊 [DEBUG] feature_results 数量: {len(feature_results)}, feature_titles 数量: {len(feature_titles)}")
            print(f"📊 [DEBUG] completed_futures 数量: {len(completed_futures)}, future_to_feature 数量: {len(future_to_feature)}")
            
            # 检查是否有遗漏的任务（包括超时和未完成的任务）
            try:
                all_futures = set(future_to_feature.keys())
                remaining_futures = all_futures - completed_futures
                print(f"📊 [DEBUG] 遗漏检查: all_futures={len(all_futures)}, completed_futures={len(completed_futures)}, remaining_futures={len(remaining_futures)}")
            except Exception as check_exc:
                print(f"⚠️ 检查遗漏任务时出错: {type(check_exc).__name__}: {check_exc}")
                import traceback
                print(f"   详细错误: {traceback.format_exc()}")
                remaining_futures = set()  # 设置为空，继续执行
                print(f"📊 [DEBUG] 设置 remaining_futures 为空，继续执行")
            
            if remaining_futures:
                print(f"⚠️ 警告: 有 {len(remaining_futures)} 个功能点未处理完成")
                # 再次尝试获取已完成的任务结果，使用更长的等待时间
                for future in list(remaining_futures):  # 使用list避免迭代时修改集合
                    feature = future_to_feature[future]
                    task_info = task_monitor.get(feature, {})
                    gen_start_time = task_info.get('gen_start_time')
                    task_start_time = task_info.get('start_time', start_time)
                    task_elapsed = time.time() - task_start_time
                    run_elapsed = time.time() - gen_start_time if gen_start_time else None
                    task_info = task_monitor.get(feature, {})
                    task_start_time = task_info.get('start_time', start_time)
                    task_elapsed = time.time() - task_start_time
                    
                    # 先检查任务是否已经在 feature_results 中（可能已完成但未标记）
                    if feature in feature_results:
                        completed_futures.add(future)
                        print(f"✅ 功能点 '{feature}' 已在结果中，标记为完成")
                        continue
                    
                    if feature not in feature_results:
                        # 优先检查任务是否已完成
                        if future.done():
                            # 先检查 future 是否被取消
                            if future.cancelled():
                                print(f"⚠️ [遗漏检查] 功能点 '{feature}' 的future已被取消，标记为完成")
                                feature_results[feature] = f"\n\n## {feature}\n\n⚠️ 测试用例生成任务被取消"
                                completed_futures.add(future)
                                task_monitor.setdefault(feature, {})['status'] = 'cancelled'
                                continue
                            
                            try:
                                # 增加超时时间，给任务更多时间返回结果
                                result_feature, test_cases = future.result(timeout=5.0)
                                # 使用 future_to_feature 中的原始 feature，确保一致性
                                original_feature = future_to_feature.get(future, result_feature)
                                # 如果返回的 feature 和原始 feature 不一致，使用原始 feature
                                if original_feature != result_feature:
                                    print(f"⚠️ [遗漏检查] 功能点标题不一致: 原始='{original_feature}', 返回='{result_feature}'，使用原始标题")
                                    result_feature = original_feature
                                feature_results[result_feature] = test_cases
                                completed_futures.add(future)
                                task_monitor.setdefault(result_feature, {})['status'] = 'completed'
                                print(f"✅ 功能点 '{result_feature}' 延迟完成，耗时: {task_elapsed:.1f}秒")
                                continue  # 跳过超时检查
                            except concurrent.futures.CancelledError:
                                # Future 被取消
                                print(f"⚠️ [遗漏检查] 功能点 '{feature}' 获取结果时发现future已被取消")
                                feature_results[feature] = f"\n\n## {feature}\n\n⚠️ 测试用例生成任务被取消"
                                completed_futures.add(future)
                                task_monitor.setdefault(feature, {})['status'] = 'cancelled'
                                continue
                            except concurrent.futures.TimeoutError:
                                # 超时（虽然future已完成，但获取结果超时）
                                print(f"⚠️ [遗漏检查] 功能点 '{feature}' 获取结果超时（future已完成但result()超时）")
                                feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: 获取结果超时"
                                completed_futures.add(future)
                                task_monitor.setdefault(feature, {})['status'] = 'error'
                                continue
                            except Exception as exc:
                                # 获取结果失败，但任务已完成，可能是异常导致
                                print(f"❌ [遗漏检查] 功能点 '{feature}' 任务完成但获取结果失败: {type(exc).__name__}: {exc}")
                                import traceback
                                print(f"   详细错误: {traceback.format_exc()}")
                                feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: 任务完成但获取结果失败 - {type(exc).__name__}: {exc}"
                                completed_futures.add(future)
                                task_monitor.setdefault(feature, {})['status'] = 'error'
                                continue  # 跳过超时检查
                        else:
                            # 任务未完成，检查是否真的超时了
                            if run_elapsed is not None and run_elapsed >= force_timeout:
                                # 真正超时了，才标记为失败
                                feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: 任务运行超时（{run_elapsed:.1f}秒，超过强制超时{force_timeout}秒）"
                                completed_futures.add(future)
                                task_monitor[feature]['status'] = 'force_timeout'
                                print(f"⏱️ 功能点 '{feature}' 超时（运行{run_elapsed:.1f}秒，超过{force_timeout}秒），标记为失败")
                                # 尝试取消任务
                                if not future.done():
                                    future.cancel()
                            else:
                                # 还没超时，等待一段时间，尝试获取结果
                                import time as time_module
                                wait_start = time_module.time()
                                wait_timeout = min(10.0, force_timeout - (run_elapsed or 0.0))  # 最多等待10秒或剩余超时时间
                                waited = False
                                check_interval = 0.5  # 每0.5秒检查一次
                                while time_module.time() - wait_start < wait_timeout:
                                    if future.done():
                                        try:
                                            result_feature, test_cases = future.result(timeout=1.0)
                                            # 使用 future_to_feature 中的原始 feature，确保一致性
                                            original_feature = future_to_feature.get(future, result_feature)
                                            # 如果返回的 feature 和原始 feature 不一致，使用原始 feature
                                            if original_feature != result_feature:
                                                print(f"⚠️ [等待完成] 功能点标题不一致: 原始='{original_feature}', 返回='{result_feature}'，使用原始标题")
                                                result_feature = original_feature
                                            feature_results[result_feature] = test_cases
                                            completed_futures.add(future)
                                            print(f"✅ 功能点 '{result_feature}' 最终完成，耗时: {run_elapsed or task_elapsed:.1f}秒")
                                            waited = True
                                            break
                                        except Exception as wait_exc:
                                            print(f"⚠️ 功能点 '{feature}' 等待完成时获取结果失败: {wait_exc}")
                                            # 即使获取结果失败，也标记为已完成，避免无限等待
                                            feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: 获取结果时发生异常 - {wait_exc}"
                                            completed_futures.add(future)
                                            waited = True
                                            break
                                    time_module.sleep(check_interval)
                                
                                if not waited and not future.done():
                                    # 如果等待后仍未完成，且未超时，标记为超时（避免无限等待）
                                    if run_elapsed is not None and run_elapsed + wait_timeout >= force_timeout:
                                        feature_results[feature] = f"\n\n## {feature}\n\n❌ 测试用例生成失败: 任务运行超时（{run_elapsed + wait_timeout:.1f}秒，超过强制超时{force_timeout}秒）"
                                        completed_futures.add(future)
                                        print(f"⏱️ 功能点 '{feature}' 等待后超时（运行{run_elapsed + wait_timeout:.1f}秒），标记为失败")
                                        if not future.done():
                                            future.cancel()
                                    else:
                                        # 如果等待后仍未完成，且未超时，不标记为失败
                                        # 让任务继续运行，后续可能会完成
                                        print(f"⚠️ 功能点 '{feature}' 未完成（运行{run_elapsed or task_elapsed:.1f}秒），但未超时，不标记为失败，等待后续完成")
            
            # 线程池退出前，确保所有结果都已收集
            print(f"📊 [DEBUG] 准备退出线程池，feature_results 数量: {len(feature_results)}")
        
        # with ThreadPoolExecutor 块结束
        print(f"📊 [DEBUG] 线程池已退出，共处理 {len(feature_results)}/{len(feature_titles)} 个功能点")
    except Exception as pool_exc:
        print(f"❌ 线程池执行过程中出错: {type(pool_exc).__name__}: {pool_exc}")
        import traceback
        print(f"   详细错误: {traceback.format_exc()}")
        # 即使出错，也尝试继续合并已有的结果
    finally:
        # 确保线程池正确关闭
        try:
            print(f"📊 [DEBUG] 线程池 finally 块执行，feature_results 数量: {len(feature_results)}")
        except Exception as finally_exc:
            print(f"⚠️ 线程池退出时记录日志出错: {finally_exc}")
            # 不影响后续流程
    
    # 按 PRD 模块智能合并（替代简单字符串拼接）
    merge_stats: Dict[str, int] = {}
    print(f"\n📊 [DEBUG] 开始合并 {len(feature_titles)} 个功能点的测试用例...")
    try:
        if smart_merge_enabled and feature_results:
            final_test_cases, merge_stats = merge_feature_results_by_module(
                feature_results,
                feature_titles,
                md_content,
                document_title="功能测试用例",
                global_modules=global_cross_modules or None,
                checkout_keywords=list(generation_settings.get("checkout_keywords", []) or []),
                global_prefix_pattern=global_prefix_pattern,
            )
            print(
                f"📦 智能合并：片段={merge_stats.get('fragments', 0)}, "
                f"入={merge_stats.get('blocks_in', 0)}, "
                f"出={merge_stats.get('blocks_out', 0)}, "
                f"内容去重={merge_stats.get('deduped', 0)}, "
                f"未归类={merge_stats.get('unassigned', 0)}"
            )
        else:
            chunks = []
            for feature in feature_titles:
                if feature in feature_results and feature_results[feature]:
                    chunks.append(feature_results[feature])
            final_test_cases = strip_llm_meta_blocks("\n\n".join(chunks))
            print(f"📊 [DEBUG] 传统拼接合并，长度: {len(final_test_cases)}")
    except Exception as merge_exc:
        print(f"❌ 智能合并失败，回退传统拼接: {merge_exc}")
        import traceback
        print(f"   详细错误: {traceback.format_exc()}")
        chunks = [
            feature_results[f]
            for f in feature_titles
            if f in feature_results and feature_results[f]
        ]
        final_test_cases = strip_llm_meta_blocks("\n\n".join(chunks))

    # 合并前先记录 LLM 失败特征（随后可能清空 feature_results）
    llm_fail_blob = "\n".join(
        str(v) for v in (feature_results or {}).values() if v
    )
    llm_auth_failed = bool(
        re.search(r"401|Unauthorized|invalid.?api.?key|Incorrect API key", llm_fail_blob, re.I)
    )

    if memory_flags.get("release_after_merge"):
        feature_results.clear()
        task_monitor.clear()
        release_gc("合并后")

    case_ids = len(_extract_case_ids(final_test_cases))
    print(f"📊 [DEBUG] 合并后用例ID数: {case_ids}")

    # ========== 清理与后处理 ==========
    print(f"📊 [DEBUG] 开始清理流程...")
    processed_test_cases = final_test_cases
    if memory_flags.get("enabled"):
        final_test_cases = None
        release_gc("清理开始")

    processed_test_cases = _normalize_merged_test_case_markdown(
        processed_test_cases, product_name
    )
    processed_test_cases = processed_test_cases.replace("操作步骤：", "操作步骤")

    try:
        processed_test_cases, org_stats = reorganize_merged_markdown(
            processed_test_cases,
            md_content,
            document_title="功能测试用例",
            global_modules=global_cross_modules or None,
            checkout_keywords=list(generation_settings.get("checkout_keywords", []) or []),
            global_prefix_pattern=global_prefix_pattern,
        )
        merge_stats.update(org_stats)
        print(
            f"📐 结构重整：保留={org_stats.get('reorganized', 0)}, "
            f"去重={org_stats.get('deduped', 0)}, "
            f"功能点修正={org_stats.get('feature_points_fixed', 0)}, "
            f"语义归位={org_stats.get('reassigned', 0)}"
        )
    except Exception as org_exc:
        print(f"⚠️ 结构重整失败（继续后续流程）: {org_exc}")

    processed_test_cases = postprocess_merged_functional_case_body(
        processed_test_cases,
        content_dedup_enabled=content_dedup_enabled,
    )

    # normalize_feature_points_in_document 已在 reorganize_merged_markdown 内部执行，
    # 此处不再重复调用

    if post_merge_validation_enabled:
        processed_test_cases, vstats = validate_and_filter_merged_cases(
            processed_test_cases,
            prd_content=md_content,
            feature_desc_map=original_module_desc_map,
            whitelist_enabled=feature_point_whitelist_enabled,
            guard_enabled=capability_guard_enabled,
            domain_guard_enabled=module_domain_guard_enabled,
            guard_terms=capability_guard_terms,
            global_modules=global_cross_modules,
            semantic_reassign_enabled=bool(
                generation_settings.get("semantic_reassign_enabled", True)
            ),
            scenario_coherence_enabled=scenario_coherence_guard_enabled,
            incoherent_rules=generation_settings.get("scenario_incoherent_rules"),
            checkout_keywords=list(generation_settings.get("checkout_keywords", []) or []),
            global_prefix_pattern=global_prefix_pattern,
        )
        validation_stats["removed_whitelist"] = vstats.get("removed_whitelist", 0)
        validation_stats["removed_capability"] = vstats.get("removed_capability", 0)
        validation_stats["removed_domain"] = vstats.get("removed_domain", 0)
        validation_stats["removed_incoherent"] = vstats.get("removed_incoherent", 0)
        validation_stats["reassigned"] = vstats.get("reassigned", 0)
        validation_stats["kept_after_validation"] = vstats.get("kept", 0)
        print(
            f"🛡️ 合并后校验：语义归位={vstats.get('reassigned', 0)}, "
            f"白名单移除={vstats.get('removed_whitelist', 0)}, "
            f"能力守卫移除={vstats.get('removed_capability', 0)}, "
            f"域守卫移除={vstats.get('removed_domain', 0)}, "
            f"场景不连贯移除={vstats.get('removed_incoherent', 0)}, "
            f"保留={vstats.get('kept', 0)}"
        )

    do_post_trim = post_merge_trim_enabled and not (
        test_point_plan_enabled and not test_point_post_merge_trim
    )
    if do_post_trim:
        processed_test_cases, post_trimmed = trim_merged_by_module_budget(
            processed_test_cases,
            module_budgets if capability_budget_enabled else {},
            default_budget=(max_cases_p0, max_cases_p1, max_cases_total),
            feature_desc_map=original_module_desc_map,
            min_p0_per_module=min_p0_per_module,
            min_total_per_module=min_total_per_module,
            quality_rank_enabled=trim_quality_rank_enabled,
            module_floor_overrides=module_floor_overrides,
            prd_item_index=prd_item_index,
            item_trim_base=item_trim_base,
            item_trim_per_item=item_trim_per_item,
            max_module_total=max_cases_module_total,
        )
        if post_trimmed > 0:
            print(f"✂️  合并后按模块预算裁剪：删除 {post_trimmed} 条")
        validation_stats["post_merge_trimmed"] = post_trimmed
        trim_stats["removed"] += post_trimmed
    elif test_point_plan_enabled:
        print("🧭 测试点模式：跳过合并后数量裁剪，保留清单覆盖")
        validation_stats["post_merge_trimmed"] = 0

    if content_dedup_enabled:
        processed_test_cases, content_deduped = dedupe_markdown_cases(processed_test_cases)
        if content_deduped:
            print(f"✂️  最终内容去重：删除 {content_deduped} 条重复用例")
            merge_stats["final_content_deduped"] = content_deduped

    from src.utils.case_merge import collapse_duplicate_module_sections
    processed_test_cases, collapsed_secs = collapse_duplicate_module_sections(processed_test_cases)
    if collapsed_secs:
        print(f"📐 合并重复模块节：{collapsed_secs} 处")
        merge_stats["sections_collapsed"] = collapsed_secs

    case_ids_after = len(_extract_case_ids(processed_test_cases))
    print(f"📊 [DEBUG] 后处理后用例ID数: {case_ids_after}")

    processed_test_cases, global_case_id_renamed = _ensure_global_case_id_uniqueness(processed_test_cases)
    if global_case_id_renamed > 0:
        print(f"📊 [全局编排器] 已重命名重复用例ID数量: {global_case_id_renamed}")
    print(f"📊 [DEBUG] 文本替换后最终长度: {len(processed_test_cases)}")

    # 检测是否有明显的重复内容；合并后按配置执行 LLM 全局去重（须在写文件之前）
    has_duplicates = False
    lines = processed_test_cases.split('\n')
    step_lines = [line.strip() for line in lines if re.search(r'(点击|填写|选择)', line.strip())]
    near_duplicate_steps = _count_near_duplicate_steps(step_lines)
    # 只有当近似重复占比超过 30% 且绝对数量>20 时才视为需要 LLM 去重
    near_dup_ratio = near_duplicate_steps / len(step_lines) if step_lines else 0
    if (len(step_lines) != len(set(step_lines)) and len(step_lines) > 10) or (near_duplicate_steps > 20 and near_dup_ratio > 0.3):
        has_duplicates = True
        print(
            f"⚠️  检测到重复/近似重复操作步骤（近似重复数={near_duplicate_steps}，占比={near_dup_ratio:.0%}），"
            f"将执行 LLM 全局去重..."
        )
    case_ids = _extract_case_ids(processed_test_cases)
    if len(case_ids) != len(set(case_ids)) and len(case_ids) > 5:
        has_duplicates = True
        print("⚠️  检测到重复的用例ID，将执行 LLM 全局去重...")

    llm_dedup_enabled = bool(generation_settings.get("llm_dedup_enabled", False))
    llm_dedup_force_global = bool(
        generation_settings.get("llm_dedup_force_global", llm_dedup_enabled)
    )
    llm_dedup_max_length = int(generation_settings.get("llm_dedup_max_length", 250000))
    should_llm_dedup = llm_dedup_enabled and (
        llm_dedup_force_global or has_duplicates
    )
    content_len = len(processed_test_cases)
    pre_llm_dedup_cases = processed_test_cases
    if should_llm_dedup and content_len >= llm_dedup_max_length:
        print(
            f"⚠️  用例全文过长（{content_len} 字符 ≥ {llm_dedup_max_length}），"
            f"跳过 LLM 全局去重"
        )
        should_llm_dedup = False

    if should_llm_dedup:
        try:
            mode = "强制全局" if llm_dedup_force_global else "检测到重复"
            print(f"🔄 开始 LLM 全局去重（{mode}，{content_len} 字符）...")
            optimized_test_cases = optimize_test_cases_with_llm(
                processed_test_cases,
                category,
                prd_content=md_content,
            )
            if optimized_test_cases and "失败" not in optimized_test_cases and len(optimized_test_cases) > 100:
                processed_test_cases = optimized_test_cases
                print("✅ LLM 全局去重完成")
                if content_dedup_enabled:
                    processed_test_cases, post_dedup = dedupe_markdown_cases(
                        processed_test_cases
                    )
                    if post_dedup:
                        print(f"✂️  LLM 去重后再指纹去重：删除 {post_dedup} 条")
                        merge_stats["post_llm_content_deduped"] = post_dedup
            else:
                print("⚠️  LLM 去重结果异常，保留去重前用例")
        except Exception as e:
            print(f"⚠️  LLM 去重失败，保留原始测试用例: {str(e)}")
    elif not llm_dedup_enabled:
        print("ℹ️  LLM 全局去重已关闭（llm_dedup_enabled=false）")
    elif not has_duplicates and not llm_dedup_force_global:
        print("ℹ️  未检测到明显重复且未开启强制全局去重，跳过 LLM 去重")

    # 如果提供了产品名称，根据产品配置拉取代码并在对应目录下生成用例
    product_code_dir = None
    if product_name:
        try:
            from src.utils.product_manager import ProductManager
            product_manager = ProductManager(base_dir=project_root)
            
            # 拉取或更新产品代码
            product_code_dir = product_manager.ensure_product_code(product_name)
            
            if product_code_dir:
                print(f"\n✅ 产品代码已准备: {product_name} -> {product_code_dir}")
                
                # 在产品代码目录下创建测试用例目录
                test_cases_dir = product_code_dir / "test_cases"
                test_cases_dir.mkdir(parents=True, exist_ok=True)
                
                # 保存用例文件到产品目录
                from datetime import datetime
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                product_test_file = test_cases_dir / f"{product_name}_测试用例_{timestamp}.md"
                
                with open(product_test_file, "w", encoding="utf-8") as f:
                    f.write(processed_test_cases)
                
                print(f"📄 测试用例已保存到产品目录: {product_test_file}")
                
                # 如果启用了执行测试，执行生成的用例
                if execute_tests and product_code_dir:
                    try:
                        from src.utils.test_executor import TestExecutor  # type: ignore
                        executor = TestExecutor(product_code_dir)
                        execution_result = executor.execute_test_case(product_test_file, executor_type="auto")
                        
                        if execution_result.get("success"):
                            print(f"✅ 测试用例执行成功")
                        else:
                            print(f"⚠️ 测试用例执行失败: {execution_result.get('error', '未知错误')}")
                    except ImportError:
                        print("⚠️ test_executor 模块不存在，跳过自动执行步骤（仅生成并保存用例）")
                    except Exception as e:
                        print(f"⚠️ 执行测试用例时发生错误: {e}")
                        import traceback
                        traceback.print_exc()
            else:
                print(f"⚠️ 产品代码拉取失败: {product_name}，用例仅保存到 MinIO")
        except Exception as e:
            print(f"⚠️ 处理产品配置时发生错误: {e}，用例仅保存到 MinIO")
            import traceback
            traceback.print_exc()

    # 按测试点清单重建层级 + 步骤/用例序号规范化
    if test_point_plan_enabled and original_module_desc_map:
        try:
            plans_by_section = {
                title: build_test_point_plan(title, body or "")
                for title, body in original_module_desc_map.items()
            }
            processed_test_cases = rebuild_hierarchy_markdown(
                processed_test_cases,
                plans_by_section,
                document_title=product_name or "功能测试用例",
            )
            print("🌳 已按测试点清单重建 Markdown 层级（章节→字段/测试点→用例）")
        except Exception as hier_exc:
            print(f"⚠️ 测试点层级重建失败（继续）：{hier_exc}")
    try:
        processed_test_cases = normalize_case_document(processed_test_cases)
        print("🔢 已规范化操作步骤编号与全局用例序号")
    except Exception as norm_exc:
        print(f"⚠️ 用例格式规范化失败（继续）：{norm_exc}")

    # 空结果门禁：禁止写出空文件
    final_case_ids = _extract_case_ids(processed_test_cases)
    if not final_case_ids:
        if llm_auth_failed:
            raise ValueError(
                "LLM 鉴权失败（HTTP 401），未产生任何用例。"
                "请检查 .env 的 LLM_API_KEY 与 LLM_BASE_URL 是否匹配当前厂商，"
                "保存后务必重启服务（改 .env 不重启不会生效）。"
            )
        removed_wl = int(validation_stats.get("removed_whitelist", 0) or 0)
        if removed_wl > 0:
            raise ValueError(
                f"LLM 已生成用例，但合并后校验移除了全部结果（白名单移除 {removed_wl} 条）。"
                "常见于短模块 PRD：功能点未命中标题白名单。请查看生成日志中的「白名单移除」统计。"
            )
        raise ValueError(
            "生成结果为空，未产生任何用例。"
            "若日志中出现 401/Unauthorized，请检查 LLM_API_KEY；"
            "若耗时为 0 秒且无 LLM 请求日志，多半是旧服务未重启；"
            "否则请检查需求文档是否包含可测功能模块。"
        )

    # 保存为 XMind（默认不再落盘 Markdown）
    from src.utils.xmind_exporter import write_xmind_file

    local_dest = dest_file or "generated_test_cases.xmind"
    if local_dest.lower().endswith(".md"):
        local_dest = local_dest[:-3] + ".xmind"
    elif not local_dest.lower().endswith(".xmind"):
        local_dest = f"{local_dest}.xmind"
    root_title = (
        os.path.splitext(os.path.basename(md_filepath or ""))[0]
        or product_name
        or "功能测试用例"
    )
    local_dest = write_xmind_file(
        processed_test_cases,
        local_dest,
        root_title=root_title,
    )
    dest_file = local_dest
    print(f"📄 测试用例已保存到本地：{local_dest}")

    save_to_minio = bool(generation_settings.get("save_to_minio", False))
    if save_to_minio:
        print("ℹ️  当前产物为 XMind 二进制，已跳过 MinIO 文本上传")
    else:
        print("ℹ️  save_to_minio=false，跳过 MinIO 上传（仅保留本地文件）")

    # 输出生成质量报告（供评估和回归使用）
    try:
        quality_metrics = analyze_functional_case_markdown(processed_test_cases)
        case_ids_after_opt = _extract_case_ids(processed_test_cases)
        step_lines_after_opt = [
            line.strip()
            for line in processed_test_cases.split('\n')
            if re.search(r'(点击|填写|选择)', line.strip())
        ]
        repeated_case_id_count = max(0, len(case_ids_after_opt) - len(set(case_ids_after_opt)))
        repeated_step_line_count = max(0, len(step_lines_after_opt) - len(set(step_lines_after_opt)))
        repeated_step_line_count_fuzzy = _count_near_duplicate_steps(step_lines_after_opt)
        prd_h3_whitelist = extract_prd_h3_whitelist(md_content)
        feature_points_after_opt = _extract_feature_points(processed_test_cases)
        heading_hits = sum(
            1 for fp in feature_points_after_opt
            if feature_point_hits_whitelist(fp, prd_h3_whitelist)
        )
        heading_hit_rate = round(heading_hits / len(feature_points_after_opt), 4) if feature_points_after_opt else 1.0
        lifecycle_order_violations = _count_lifecycle_order_violations(case_ids_after_opt)
        quality_report = {
            "doc_path": md_filepath,
            "output_target": dest_file,
            "total_case_ids": len(case_ids_after_opt),
            "duplicate_case_ids": repeated_case_id_count,
            "duplicate_step_lines": repeated_step_line_count,
            "duplicate_step_lines_fuzzy": repeated_step_line_count_fuzzy,
            "has_duplicates_detected": has_duplicates,
            "heading_whitelist_total": len(prd_h3_whitelist),
            "feature_points_total": len(feature_points_after_opt),
            "feature_point_heading_hits": heading_hits,
            "feature_point_heading_hit_rate": heading_hit_rate,
            "lifecycle_order_violations": lifecycle_order_violations,
            "global_case_id_renamed": global_case_id_renamed,
            "field_heading_issues": quality_metrics.get("field_heading_issues", 0),
            "field_heading_fixable": quality_metrics.get("field_heading_fixable", 0),
            "orphan_field_blocks": quality_metrics.get("orphan_field_blocks", 0),
            "duplicate_h3_titles": quality_metrics.get("duplicate_h3_titles", 0),
            "llm_dedup_enabled": llm_dedup_enabled,
            "llm_dedup_force_global": llm_dedup_force_global,
            "local_dedup_enabled": bool(generation_settings.get("local_dedup_enabled", False)),
            "scenario_layer_enabled": scenario_layer_enabled,
            "structured_parse_enabled": structured_parse_enabled,
            "capability_budget_enabled": capability_budget_enabled,
            "two_phase_scenario_enabled": two_phase_scenario_enabled,
            "reference_on_demand_enabled": reference_on_demand_enabled,
            "post_merge_validation_enabled": post_merge_validation_enabled,
            "removed_by_whitelist": validation_stats.get("removed_whitelist", 0),
            "removed_by_capability_guard": validation_stats.get("removed_capability", 0),
            "removed_by_domain_guard": validation_stats.get("removed_domain", 0),
            "semantic_reassigned": validation_stats.get("reassigned", 0),
            "max_cases_per_module_total": max_cases_module_total,
            "cases_trimmed": trim_stats.get("removed", 0),
            "post_merge_trimmed": validation_stats.get("post_merge_trimmed", 0),
            "smart_merge_stats": merge_stats,
            "module_budgets": {
                k: {"p0": v[0], "p1": v[1], "total": v[2]}
                for k, v in module_budgets.items()
            } if module_budgets else {},
        }
        report_base = os.path.splitext(dest_file)[0] if dest_file else "generated_test_cases"
        report_path = f"{report_base}_quality_report.json"
        report_dir = os.path.dirname(report_path)
        if report_dir:
            os.makedirs(report_dir, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as rf:
            json.dump(quality_report, rf, ensure_ascii=False, indent=2)
        print(f"📊 质量报告已写入: {report_path}")

        try:
            from src.memory.extractor import run_auto_extract_after_generation

            mem_stats = run_auto_extract_after_generation(
                quality_report=quality_report,
                baseline_md=pre_llm_dedup_cases if should_llm_dedup else "",
                adopted_md=processed_test_cases if should_llm_dedup else "",
                project_root=Path(project_root) if project_root else None,
            )
            if mem_stats.get("skipped"):
                pass
            elif any(v for k, v in mem_stats.items() if k != "skipped" and v):
                print(f"🧠 记忆已更新: {mem_stats}")
        except Exception as mem_exc:
            print(f"⚠️ 记忆自动提取失败（不影响主流程）: {mem_exc}")
    except Exception as report_exc:
        print(f"⚠️ 质量报告生成失败（不影响主流程）: {report_exc}")

    if memory_flags.get("enabled"):
        if hasattr(agent, "clear_kb_cache"):
            agent.clear_kb_cache()
        release_gc("完成")

    return {
        "test_cases": processed_test_cases,
        "dest_file": dest_file,
        "case_count": len(final_case_ids),
    }


def optimize_test_cases_with_llm(
    test_cases_content: str,
    category: str = None,
    prd_content: str = "",
) -> str:
    """
    使用LLM对测试用例进行去重和优化

    Args:
        test_cases_content: 原始测试用例内容
        category: 产品类别，如果为None则使用默认值"通用"
        prd_content: PRD 正文，供优化提示词中的标题白名单使用

    Returns:
        str: 优化后的测试用例内容
    """
    from src.generation.case_generator import CaseGenerator
    import time

    # 如果category为None，使用默认值
    category = category if category else "通用"

    # 添加重试机制
    for attempt in range(3):
        try:
            # 使用上下文管理器确保资源被正确释放
            with CaseGenerator() as generator:
                optimized_content = generator.optimize_cases(
                    test_cases_content,
                    category,
                    prd_content=prd_content,
                )

                # 检查返回内容是否有效
                if not optimized_content or "失败" in optimized_content:
                    raise Exception("优化结果无效")

                return optimized_content

        except Exception as e:
            print(f"⚠️  LLM优化第{attempt + 1}次尝试失败: {str(e)}")
            if attempt < 2:  # 不是最后一次尝试
                time.sleep(2 ** attempt)  # 指数退避
                continue
            else:
                print(f"⚠️  LLM优化失败，使用原始测试用例")
                return test_cases_content

    return test_cases_content


def process_md_content(md_content: str) -> str:
    """ 处理Markdown内容，提取结构化信息
    Args:
        md_content (str): Markdown文件的完整内容

    Returns:
        str: 处理后的Markdown内容
    """
    # 提取功能点列表
    analyzer = DocumentAnalyzer(llm_client=None)
    keywords = analyzer.extract_keywords(md_content)
    feature_titles = keywords.get("feature_titles", [])

    # 调试输出
    print(f"通过DocumentAnalyzer提取到的功能点标题: {feature_titles}")

    # 如果没有提取到标题，尝试使用正则表达式手动提取
    if not feature_titles:
        import re
        # 匹配类似 "3.1 用户问答功能" 这样的标题
        pattern = r'\d+\.\d+\s+(.+功能)'
        matches = re.findall(pattern, md_content)
        feature_titles = list(set(matches))  # 去重
        print(f"正则表达式提取到的功能点标题: {feature_titles}")

    # 如果仍未提取到标题，尝试提取所有二级标题作为功能点
    if not feature_titles:
        import re
        # 匹配二级标题（以##开头）
        pattern = r'^##\s+(.+)$'
        matches = re.findall(pattern, md_content, re.MULTILINE)
        feature_titles = list(set(matches))  # 去重
        print(f"从二级标题提取到的功能点标题: {feature_titles}")

    # 构建结构化内容
    processed_content = ""
    for feature in feature_titles:
        desc = extract_section_content(md_content, feature)
        if desc:  # 只有当描述内容不为空时才添加
            processed_content += f"## {feature}\n{desc}\n\n"
        else:
            print(f"警告: 未找到功能点 '{feature}' 的详细描述")

    return processed_content

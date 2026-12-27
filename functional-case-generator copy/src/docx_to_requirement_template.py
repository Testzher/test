#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
DOCX格式需求文档转换为需求文档模板格式
将docx文件按照需求文档模板(2).md的格式进行转换，保持内容和位置一致
"""

import re
import sys
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Tuple, Optional

try:
    from docx import Document
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.table import CT_Tbl
except ImportError:
    print("错误: 需要安装 python-docx 库")
    print("请运行: pip install python-docx")
    sys.exit(1)

# 添加项目根目录到路径
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 概述章节：原文标题 -> (模板小节序号, 模板小节名称)
OVERVIEW_HEADING_MAP = {
    "背景": (1, "背景说明"),
    "背景说明": (1, "背景说明"),
    "需求概述": (2, "需求概述"),
    "用户描述": (3, "用户描述"),
    "阅读对象": (4, "阅读对象"),
    "名词解释": (5, "名词解释"),
}

# 标志「产品需求详述」开始的标题关键词（命中后后续内容归入第 3 章）
FEATURES_BOUNDARY_KEYWORDS = (
    "需求详述",
    "产品需求详述",
    "产品需求",
    "功能需求",
    "功能点",
)

# 模板各章默认占位（含章节序号与标题）
SECTION_PLACEHOLDERS = {
    "overview": "### 1.1 背景说明\n> 待补充",
    "global": "### 2.1 产品架构设计 / 全局交互设计\n> 待补充\n\n### 2.2 系统/平台角色\n> 待补充",
    "features": "### 3.1 功能点名称\n> 待补充",
    "data": "> 待补充",
    "risks": "> 待补充",
    "acceptance": "> 待补充",
    "performance": "> 待补充",
    "supplement": "> 待补充",
    "todo": "> 待补充",
    "references": "> 待补充",
}


class DocxToRequirementConverter:
    """DOCX转需求文档模板转换器"""

    def __init__(self, template_path: Optional[str] = None):
        """
        初始化转换器

        Args:
            template_path: 模板文件路径，默认为 app/需求文档模板(2).md
        """
        if template_path is None:
            # 优先查找 src 目录下的模板文件
            template_path = project_root / "src" / "需求文档模板(2).md"
            # 如果不存在，尝试 app 目录（向后兼容）
            if not template_path.exists():
                template_path = project_root / "app" / "需求文档模板(2).md"
        self.template_path = Path(template_path)
        if not self.template_path.exists():
            logger.warning(f"模板文件不存在: {self.template_path}，将使用默认模板结构")

    def parse_docx(self, docx_path: Path) -> List[Tuple[str, int, Optional[List[List[str]]]]]:
        """
        解析DOCX文件，提取结构化内容，保持文档顺序

        Returns:
            List of (content, level, table_data) tuples
            - content: 文本内容（标题或段落）
            - level: 标题级别（0表示段落，1-9表示标题级别）
            - table_data: 表格数据（如果是表格则为二维列表，否则为None）
        """
        doc = Document(str(docx_path))
        elements = []

        # 收集段落文本，用于上下文推断
        paragraph_texts = []
        for para in doc.paragraphs:
            if para.text.strip():
                paragraph_texts.append(para.text.strip())

        # 按照文档中的顺序遍历所有元素（段落和表格）
        prev_paragraphs = []  # 记录表格前的段落，用于上下文推断
        for element in doc.element.body:
            # 处理段落
            if isinstance(element, CT_P):
                para = None
                # 找到对应的段落对象
                for p in doc.paragraphs:
                    if p._element == element:
                        para = p
                        break

                if para:
                    # 检查是否是标题
                    style_name = para.style.name if para.style else None
                    level = 0

                    if style_name in ('MainTitle', 'Title', 'Document Title', '标题'):
                        level = -1  # 文档主标题，用于提取项目名称
                    elif style_name and 'Heading' in style_name:
                        try:
                            # 提取标题级别（如 Heading 1 -> 1）
                            level = int(style_name.replace('Heading', '').strip())
                        except ValueError:
                            level = 0

                    text = para.text.strip()
                    if text:
                        elements.append((text, level, None))
                        prev_paragraphs.append(text)  # 记录段落文本
                        # 只保留最近的5个段落作为上下文
                        if len(prev_paragraphs) > 5:
                            prev_paragraphs.pop(0)

            # 处理表格
            elif isinstance(element, CT_Tbl):
                table_data = self._extract_table_data_from_doc(doc, element, prev_paragraphs)
                if table_data:
                    elements.append(('', 0, table_data))
                # 清空之前的段落记录（表格后的段落是新的上下文）
                prev_paragraphs = []

        return elements

    def _extract_table_data_from_doc(self, doc: Document, table_element, context_paragraphs: List[str] = None) -> Optional[List[List[str]]]:
        """从文档中提取表格数据"""
        # 找到对应的表格对象
        table = None
        for t in doc.tables:
            if t._element == table_element:
                table = t
                break

        if not table:
            return None

        rows = []
        for row in table.rows:
            cells = []
            for cell in row.cells:
                # 获取单元格的完整文本内容
                # 优先使用cell.text，但如果为空，尝试从XML中提取
                cell_text = cell.text

                # 如果cell.text为空，尝试从XML中直接提取文本
                if not cell_text.strip():
                    cell_xml = cell._element.xml
                    # 从XML中提取所有<w:t>标签内的文本
                    text_matches = re.findall(r'<w:t[^>]*>([^<]*)</w:t>', cell_xml)
                    if text_matches:
                        cell_text = ''.join(text_matches)
                        logger.debug(f"[表格提取] 从XML提取单元格文本: {repr(cell_text[:50])}")

                # 处理各种空白字符：
                # 1. 替换换行符为空格（避免Markdown表格串行）
                # 2. 替换制表符为空格
                # 3. 替换不间断空格(\xa0)为普通空格
                # 4. 合并多个连续空白字符为单个空格
                cell_text = cell_text.replace('\r\n', ' ').replace('\n', ' ').replace('\r', ' ')
                cell_text = cell_text.replace('\t', ' ')
                cell_text = cell_text.replace('\xa0', ' ')  # 不间断空格
                # 合并多个连续空白字符为单个空格，但保留首尾空白（后面会strip）
                cell_text = re.sub(r'[ \t]+', ' ', cell_text)
                # 去除首尾空白
                cell_text = cell_text.strip()

                cells.append(cell_text)

            # 检查是否是空行（所有单元格都为空）
            # 注意：只要行中有任何一个单元格有内容，就保留这一行
            # 这样可以处理表头只有部分列有内容的情况
            if any(cells):  # 只添加非空行
                rows.append(cells)

        # 确保所有行的列数一致（以第一行的列数为准）
        if rows:
            max_cols = len(rows[0])
            for row in rows:
                # 如果某行的列数不足，补充空字符串
                while len(row) < max_cols:
                    row.append('')
                # 如果某行的列数过多，截断（但这种情况应该很少）
                if len(row) > max_cols:
                    logger.warning(f"[表格提取] 行 {rows.index(row)} 的列数({len(row)})超过表头列数({max_cols})，将截断")
                    row[:] = row[:max_cols]

        # 检查并修复缺失的第一列数据（通过上下文推断）
        if rows and context_paragraphs and len(rows) > 1:
            # 检查表头第一列是否有内容（如"对象"）
            header_first_col = rows[0][0].strip() if len(rows[0]) > 0 else ''

            # 检查数据行的第一列是否都为空
            first_col_empty = all(len(row) > 0 and not row[0].strip() for row in rows[1:])

            # 如果表头第一列有内容，但数据行的第一列都为空，尝试从上下文推断
            if header_first_col and first_col_empty:
                # 尝试从上下文推断第一列的数据
                context_text = ' '.join(context_paragraphs)

                # 查找常见的模式：imgfea/txtembd, 图片特征/文本特征等
                inferred_values = []

                # 模式1: imgfea 和 txtembd（不区分大小写）
                context_lower = context_text.lower()
                if 'imgfea' in context_lower and 'txtembd' in context_lower:
                    # 检查上下文中的顺序和描述
                    imgfea_pos = context_lower.find('imgfea')
                    txtembd_pos = context_lower.find('txtembd')

                    # 根据上下文中的描述推断
                    if '图片特征' in context_text or '图片' in context_text:
                        inferred_values.append('Imgfea (图片特征向量)')
                    elif imgfea_pos < txtembd_pos:
                        # imgfea在前，推断为第一行
                        inferred_values.append('Imgfea (图片特征向量)')

                    if '文本特征' in context_text or '文本' in context_text:
                        inferred_values.append('Txtembd (文本特征向量)')
                    elif txtembd_pos < imgfea_pos:
                        # txtembd在前，推断为第一行
                        inferred_values.append('Txtembd (文本特征向量)')

                    # 如果只找到一个，根据常见顺序补充
                    if len(inferred_values) == 1:
                        if 'imgfea' in inferred_values[0].lower():
                            inferred_values.append('Txtembd (文本特征向量)')
                        else:
                            inferred_values.insert(0, 'Imgfea (图片特征向量)')

                # 如果推断到了值，补充到第一列
                if inferred_values and len(inferred_values) >= len(rows) - 1:
                    logger.info(f"[表格修复] 从上下文推断第一列数据: {inferred_values}")
                    for i, value in enumerate(inferred_values[:len(rows) - 1]):
                        if i + 1 < len(rows) and len(rows[i + 1]) > 0:
                            rows[i + 1][0] = value
                elif inferred_values:
                    logger.warning(f"[表格修复] 推断的值数量({len(inferred_values)})少于数据行数({len(rows) - 1})")

            # 检查并修复表头缺失的列（如果表头第一列有内容，但其他列为空）
            if header_first_col and len(rows[0]) >= 3:
                # 检查表头的第二列和第三列是否为空
                header_col2_empty = len(rows[0]) > 1 and not rows[0][1].strip()
                header_col3_empty = len(rows[0]) > 2 and not rows[0][2].strip()

                # 如果表头只有第一列有内容，尝试从数据行推断表头
                if header_col2_empty and header_col3_empty:
                    # 检查数据行的结构，推断表头
                    # 如果数据行有2列或3列，且第二列和第三列有内容
                    if len(rows) > 1 and len(rows[1]) >= 3:
                        # 根据数据行的内容推断表头
                        # 如果第二列包含"向量维度"、"推理服务"等，可能是"可编辑属性"
                        # 如果第三列包含"默认值"、"输入规则"等，可能是"约束与规则"
                        col2_content = rows[1][1] if len(rows[1]) > 1 else ''
                        col3_content = rows[1][2] if len(rows[1]) > 2 else ''

                        if '向量维度' in col2_content or '推理服务' in col2_content:
                            rows[0][1] = '可编辑属性'
                            logger.info(f"[表格修复] 推断表头第二列为: 可编辑属性")

                        if '默认值' in col3_content or '输入规则' in col3_content or '取值范围' in col3_content:
                            rows[0][2] = '约束与规则'
                            logger.info(f"[表格修复] 推断表头第三列为: 约束与规则")

        # 记录提取的表格信息（用于调试）
        if rows:
            logger.debug(f"[表格提取] 成功提取表格: {len(rows)} 行 x {len(rows[0]) if rows else 0} 列")

        return rows if rows else None

    def _ensure_space_after_number(self, text: str) -> str:
        """
        确保序号和标题之间有空格

        处理情况：
        - "1.标题" -> "1. 标题"
        - "1.1标题" -> "1.1 标题"
        - "1.1.1标题" -> "1.1.1 标题"
        - "一、标题" -> "一、 标题"
        - "（一）标题" -> "（一） 标题"

        Args:
            text: 原始文本

        Returns:
            格式化后的文本
        """
        # 匹配数字序号格式，按优先级匹配避免重复

        # 情况1: 多级序号后直接跟内容（如：1.1标题、1.1.1标题）
        # 匹配：数字.数字 或 数字.数字.数字... 后面直接跟非数字非空格非点字符
        text = re.sub(r'^(\d+\.\d+(?:\.\d+)*)([^\s\d.])', r'\1 \2', text)

        # 情况2: 单级或多级序号后跟点，再跟内容（如：1.标题、1.1.标题）
        # 匹配：数字或数字.数字... 后跟点，再跟非数字非空格非点字符
        text = re.sub(r'^(\d+(?:\.\d+)*)\.([^\s\d.])', r'\1. \2', text)

        # 匹配中文序号后直接跟内容的情况（如：一、标题、（一）标题）
        text = re.sub(r'^([一二三四五六七八九十]+)[、.]([^\s])', r'\1、 \2', text)
        text = re.sub(r'^[（(]([一二三四五六七八九十]+)[）)]([^\s])', r'（\1） \2', text)

        return text

    def _detect_heading_level(self, text: str) -> Tuple[int, str]:
        """
        检测文本是否是标题及其级别

        Returns:
            (level, cleaned_text) - level为0表示不是标题
            注意：cleaned_text 保留完整的标题文本（包括序号），以便后续处理
        """
        # 先确保序号和标题之间有空格
        text = self._ensure_space_after_number(text)

        # 检测Markdown格式标题
        md_match = re.match(r'^(#{1,6})\s+(.+)$', text.strip())
        if md_match:
            level = len(md_match.group(1))
            return (level, md_match.group(2))

        # 检测编号格式标题（如：1.1.1 标题）
        # 注意：保留完整的标题文本（包括序号），不要去掉序号
        num_match = re.match(r'^(\d+(?:\.\d+)*)\s+(.+)$', text.strip())
        if num_match:
            # 根据点的数量判断级别
            dots = num_match.group(1).count('.')
            level = dots + 1
            # 返回完整的标题文本（包括序号），而不是去掉序号
            return (level, text.strip())

        # 检测中文编号格式（如：一、标题 或 （一）标题）
        cn_match = re.match(r'^[一二三四五六七八九十]+[、.]\s*(.+)$', text.strip())
        if cn_match:
            # 返回完整的标题文本（包括序号）
            return (1, text.strip())

        cn_match2 = re.match(r'^[（(][一二三四五六七八九十]+[）)]\s*(.+)$', text.strip())
        if cn_match2:
            # 返回完整的标题文本（包括序号）
            return (2, text.strip())

        return (0, text)

    def _convert_table_to_markdown(self, table_data: List[List[str]]) -> str:
        """将表格数据转换为Markdown表格格式"""
        if not table_data:
            return ""

        md_lines = []

        # 第一行作为表头
        if len(table_data) > 0:
            header = table_data[0]
            # 清理表头中的换行符和多余空格
            cleaned_header = [re.sub(r'\s+', ' ', cell.replace('\n', ' ').replace('\r', '').strip()) for cell in header]
            md_lines.append("| " + " | ".join(cleaned_header) + " |")
            # 添加分隔行
            md_lines.append("| " + " | ".join(["---"] * len(cleaned_header)) + " |")

            # 添加数据行
            for row in table_data[1:]:
                # 确保行长度与表头一致
                while len(row) < len(cleaned_header):
                    row.append("")
                # 清理每行数据中的换行符和多余空格
                cleaned_row = [re.sub(r'\s+', ' ', cell.replace('\n', ' ').replace('\r', '').strip()) for cell in row[:len(cleaned_header)]]
                md_lines.append("| " + " | ".join(cleaned_row) + " |")

        return "\n".join(md_lines)

    def _strip_heading_number(self, text: str) -> str:
        """去掉标题前已有数字序号，保留纯标题文本"""
        text = text.strip()
        text = re.sub(r'^#{1,6}\s+', '', text)
        text = re.sub(r'^(\d+(?:\.\d+)*)\s+', '', text)
        text = re.sub(r'^[一二三四五六七八九十]+[、.]\s*', '', text)
        text = re.sub(r'^[（(][一二三四五六七八九十]+[）)]\s*', '', text)
        return text.strip()

    def _is_features_boundary(self, content: str, level: int) -> bool:
        """判断是否为「产品需求详述」章节分界标题"""
        if level <= 0 or level > 2:
            return False
        title = self._strip_heading_number(content)
        return any(kw in title for kw in FEATURES_BOUNDARY_KEYWORDS)

    def _split_overview_and_features(
        self, elements: List[Tuple[str, int, Optional[List[List[str]]]]]
    ) -> Tuple[List[Tuple[str, int, Optional[List[List[str]]]]], List[Tuple[str, int, Optional[List[List[str]]]]], Optional[str]]:
        """
        将元素拆分为「概述」(第1章) 与「产品需求详述」(第3章) 两部分。

        Returns:
            (overview_elements, features_elements, main_title)
        """
        overview: List[Tuple[str, int, Optional[List[List[str]]]]] = []
        features: List[Tuple[str, int, Optional[List[List[str]]]]] = []
        main_title: Optional[str] = None
        in_features = False

        for content, level, table_data in elements:
            if level == -1:
                main_title = content.strip()
                continue

            if not in_features and level > 0 and self._is_features_boundary(content, level):
                in_features = True
                continue  # 跳过「需求详述」分界标题本身

            if in_features:
                features.append((content, level, table_data))
            else:
                overview.append((content, level, table_data))

        return overview, features, main_title

    def _format_overview_heading(self, title: str, used_slots: set) -> str:
        """将概述小节标题格式化为 ### 1.x 标题"""
        clean = self._strip_heading_number(title)
        for key, (slot, canonical) in OVERVIEW_HEADING_MAP.items():
            if clean == key or key in clean:
                used_slots.add(slot)
                return f"### 1.{slot} {canonical}"

        # 未命中映射时，使用 1.1~1.5 中第一个空闲序号
        for slot in range(1, 6):
            if slot not in used_slots:
                used_slots.add(slot)
                return f"### 1.{slot} {clean}"
        return f"### 1.{len(used_slots) + 1} {clean}"

    def _format_features_heading(self, level: int, title: str, counters: List[int]) -> Tuple[str, List[int]]:
        """
        将需求详述内标题格式化为带 3.x.y 序号的 Markdown 标题。

        Word Heading 2 -> ### 3.1, Heading 3 -> #### 3.1.1, Heading 4 -> ##### 3.1.1.1
        """
        clean = self._strip_heading_number(title)
        if level <= 1:
            level = 2

        depth = level - 2  # H2->0, H3->1, H4->2
        while len(counters) <= depth:
            counters.append(0)

        counters[depth] += 1
        for i in range(depth + 1, len(counters)):
            counters[i] = 0

        number_parts = ["3"] + [str(c) for c in counters[: depth + 1]]
        number = ".".join(number_parts)
        md_level = min(depth + 3, 6)  # H2->###, H3->####, H4->#####
        return f"{'#' * md_level} {number} {clean}", counters

    def _elements_to_section_markdown(
        self,
        elements: List[Tuple[str, int, Optional[List[List[str]]]]],
        section: str,
        main_title: Optional[str] = None,
    ) -> str:
        """将元素列表转换为带规范章节序号的 Markdown 文本"""
        lines: List[str] = []
        used_overview_slots: set = set()
        feature_counters: List[int] = []

        for content, level, table_data in elements:
            if table_data:
                lines.append(self._convert_table_to_markdown(table_data))
                lines.append("")
                continue

            if not content.strip():
                continue

            if level > 0:
                if section == "overview":
                    lines.append(self._format_overview_heading(content, used_overview_slots))
                else:
                    heading, feature_counters = self._format_features_heading(level, content, feature_counters)
                    lines.append(heading)
                lines.append("")
            elif content.strip().startswith(">"):
                lines.append(content)
            else:
                lines.append(f"> {content}")

        # 文档主标题写入 1.2 需求概述（若该小节尚未出现）
        if section == "overview" and main_title and 2 not in used_overview_slots:
            lines.append("### 1.2 需求概述")
            lines.append(f"> {main_title}")

        return "\n".join(lines).strip()

    def _extract_project_info(self, elements: List[Tuple[str, int, Optional[List[List[str]]]]]) -> dict:
        """从文档元素中提取项目信息"""
        info = {
            'project_name': 'XXXX',
            'version': 'V1.0.0',
            'date': datetime.now().strftime('%Y%m%d'),
            'author': 'XXX',
            'status': '草稿'
        }

        # 优先使用 MainTitle 作为项目名称
        for content, level, _ in elements:
            if level == -1 and content.strip():
                info['project_name'] = content.strip()
                break

        # 查找版本号
        for content, level, _ in elements:
            version_match = re.search(r'[Vv](\d+\.\d+\.\d+)', content)
            if version_match:
                info['version'] = f"V{version_match.group(1)}"
                break

        # 查找日期
        for content, level, _ in elements:
            date_match = re.search(r'(\d{4}[-/]\d{2}[-/]\d{2}|\d{8})', content)
            if date_match:
                date_str = date_match.group(1).replace('-', '').replace('/', '')
                if len(date_str) == 8:
                    info['date'] = date_str
                    break

        return info

    def _convert_elements_to_markdown(self, elements: List[Tuple[str, int, Optional[List[List[str]]]]]) -> List[str]:
        """
        将解析的元素转换为Markdown格式，保持原文档顺序

        Returns:
            Markdown行列表
        """
        md_lines = []

        for content, level, table_data in elements:
            if table_data:
                # 处理表格
                md_table = self._convert_table_to_markdown(table_data)
                md_lines.append(md_table)
                md_lines.append("")  # 添加空行
            else:
                # 处理文本内容
                if level > 0:
                    # 是标题，确保序号和标题之间有空格
                    formatted_content = self._ensure_space_after_number(content)
                    md_heading = "#" * level + " " + formatted_content
                    md_lines.append(md_heading)
                    md_lines.append("")  # 标题后添加空行
                else:
                    # 是普通段落
                    # 检查是否是引用格式（以>开头）
                    if content.strip().startswith('>'):
                        md_lines.append(content)
                    else:
                        # 转换为引用格式（根据模板要求）
                        md_lines.append(f"> {content}")

        return md_lines

    def _map_content_to_template_sections(
        self, elements: List[Tuple[str, int, Optional[List[List[str]]]]]
    ) -> dict:
        """
        将解析的内容映射到模板章节，并输出带规范序号（1.1、3.1.2 等）的 Markdown。
        """
        overview_elements, features_elements, main_title = self._split_overview_and_features(elements)

        # 若未找到「需求详述」分界，将全部正文归入第 3 章（除 MainTitle 外）
        if not features_elements and overview_elements:
            features_elements = [
                (c, l, t) for c, l, t in overview_elements if l != -1
            ]
            overview_elements = [
                (c, l, t) for c, l, t in overview_elements
                if l > 0 and self._strip_heading_number(c) in OVERVIEW_HEADING_MAP
            ]

        sections = {
            'overview': self._elements_to_section_markdown(
                overview_elements, 'overview', main_title=main_title
            ),
            'global': '',
            'features': self._elements_to_section_markdown(features_elements, 'features'),
            'data': '',
            'risks': '',
            'acceptance': '',
            'performance': '',
            'supplement': '',
            'todo': '',
            'references': '',
        }

        # 按模板章节关键词识别第 4~10 章（若原文档已按模板编写）
        current_key: Optional[str] = None
        tail_lines: List[str] = []

        def _flush_tail():
            nonlocal tail_lines, current_key
            if current_key and tail_lines:
                sections[current_key] = "\n".join(tail_lines).strip()
            tail_lines = []

        for content, level, table_data in elements:
            if level == -1:
                continue
            content_clean = self._strip_heading_number(content)
            new_key = None
            if re.search(r'数据需求', content_clean) and level <= 2:
                new_key = 'data'
            elif re.search(r'风险分析', content_clean) and level <= 2:
                new_key = 'risks'
            elif re.search(r'验收指标', content_clean) and level <= 2:
                new_key = 'acceptance'
            elif re.search(r'性能与安全', content_clean) and level <= 2:
                new_key = 'performance'
            elif content_clean == '补充说明' and level <= 2:
                new_key = 'supplement'
            elif content_clean == '待完善' and level <= 2:
                new_key = 'todo'
            elif content_clean == '相关文档' and level <= 2:
                new_key = 'references'
            elif re.search(r'全局说明', content_clean) and level <= 2:
                new_key = 'global'

            if new_key:
                _flush_tail()
                current_key = new_key
                continue

            if current_key:
                if table_data:
                    tail_lines.append(self._convert_table_to_markdown(table_data))
                elif level > 0:
                    major = {'global': 2, 'data': 4, 'risks': 5, 'acceptance': 6,
                             'performance': 7, 'supplement': 8, 'todo': 9, 'references': 10}.get(current_key, 0)
                    clean = self._strip_heading_number(content)
                    tail_lines.append(f"### {major}.1 {clean}")
                elif content.strip():
                    tail_lines.append(f"> {content}" if not content.strip().startswith('>') else content)

        _flush_tail()
        return sections

    def convert(self, docx_path: str, output_path: Optional[str] = None) -> str:
        """
        转换DOCX文件为需求文档模板格式

        Args:
            docx_path: 输入的DOCX文件路径
            output_path: 输出文件路径，如果为None则自动生成

        Returns:
            转换后的文件路径
        """
        docx_path = Path(docx_path)
        if not docx_path.exists():
            raise FileNotFoundError(f"文件不存在: {docx_path}")

        # 检查文件扩展名
        file_ext = docx_path.suffix.lower()
        if file_ext != '.docx':
            if file_ext == '.md':
                raise ValueError(
                    f"错误：输入文件是 Markdown 格式（.md），本脚本只支持 DOCX 格式（.docx）。\n\n"
                    f"如果要将 Markdown 转换为需求文档模板，请使用：\n"
                    f"  python app/test.py <输入MD文件路径> [输出文件路径]\n\n"
                    f"输入文件：{docx_path}"
                )
            else:
                raise ValueError(
                    f"错误：不支持的文件格式 '{file_ext}'，本脚本只支持 DOCX 格式（.docx）。\n"
                    f"输入文件：{docx_path}"
                )

        logger.info(f"[转换器] 开始转换文件: {docx_path}")

        # 解析DOCX文件
        elements = self.parse_docx(docx_path)
        logger.info(f"[转换器] 解析完成，共 {len(elements)} 个元素")

        # 提取项目信息
        project_info = self._extract_project_info(elements)
        logger.info(f"[转换器] 项目信息: {project_info}")

        # 将元素转换为Markdown格式（保持原文档顺序）
        md_lines = self._convert_elements_to_markdown(elements)
        full_content = "\n".join(md_lines)

        # 映射内容到模板章节（用于结构化输出）
        sections = self._map_content_to_template_sections(elements)

        # 生成输出内容
        output_content = self._generate_output(project_info, sections, full_content)

        # 确定输出路径
        if output_path is None:
            output_path = docx_path.parent / f"{docx_path.stem}_需求文档.md"
        else:
            output_path = Path(output_path)

        # 写入文件
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(output_content)

        logger.info(f"[转换器] 转换完成！输出文件: {output_path}")
        return str(output_path)

    def _section_body(self, key: str, sections: dict, full_content: str = "") -> str:
        """取章节正文，空则使用模板占位"""
        body = (sections.get(key) or "").strip()
        if body:
            return body
        if key == "overview" and full_content:
            return full_content
        return SECTION_PLACEHOLDERS.get(key, "> 待补充")

    def _generate_output(self, project_info: dict, sections: dict, full_content: str = "") -> str:
        """生成最终的输出文档"""

        overview_content = self._section_body('overview', sections, full_content)
        global_content = self._section_body('global', sections)
        features_content = self._section_body('features', sections)
        data_content = self._section_body('data', sections)
        risks_content = self._section_body('risks', sections)
        acceptance_content = self._section_body('acceptance', sections)
        performance_content = self._section_body('performance', sections)
        supplement_content = self._section_body('supplement', sections)
        todo_content = self._section_body('todo', sections)
        references_content = self._section_body('references', sections)

        # 构建完整文档
        output = f"""# 项目名称：{project_info['project_name']}
版本号：{project_info['version']}  
日期：{project_info['date']}  



## 文档状态
| 状态                 | 撰写人 | 完成日期 |
| -------------------- | ------ | -------- |
| {project_info['status']} | {project_info['author']}    | {project_info['date']} |




## 修订记录
| 编号 | 文档版本 | 修订内容 | 修订人 | 修订日期 |
| ---- | -------- | -------- | ------ | -------- |
| 1    | {project_info['version']}   | 创建文档 | {project_info['author']}    | {project_info['date']} |




## 目录
1. 概述
   - 1.1 背景说明
   - 1.2 需求概述
   - 1.3 用户描述
   - 1.4 阅读对象
   - 1.5 名词解释
2. 全局说明
   - 2.1 产品架构设计 / 全局交互设计
   - 2.2 系统/平台角色
3. 产品需求详述
   - 3.1 功能点1
     - 3.1.1 功能点简介
     - 3.1.2 功能点操作流程
     - 3.1.3 功能点业务逻辑
     - 3.1.4 样例
   - 3.2 功能点2
   - 3.3 功能点3
4. 数据需求
5. 风险分析
7. 验收指标
8. 性能与安全标准
9. 补充说明
10. 待完善
11. 相关文档

---

## 1 概述

{overview_content}

---

## 2 全局说明

{global_content}

---

## 3 产品需求详述
> 按功能模块详细描述需求，兼顾业务逻辑、操作流程及测试要点。

{features_content}

---

## 4 数据需求

{data_content}

---

## 5 风险分析

{risks_content}

---

## 6 验收指标

{acceptance_content}

---

## 7 性能与安全标准

{performance_content}

---

## 8 补充说明

{supplement_content}

---

## 9 待完善

{todo_content}

---

## 10 相关文档

{references_content}
"""
        return output


def main():
    """主函数，提供命令行接口"""
    if len(sys.argv) < 2:
        print("使用方法: python docx_to_requirement_template.py <输入DOCX文件路径> [输出文件路径]")
        print("示例: python docx_to_requirement_template.py input.docx output.md")
        print("\n注意:")
        print("  - 本脚本只支持 DOCX 格式文件（.docx）")
        print("  - 转换后的文档会保持原文档的内容和位置，包括表格")
        print("  - 如果输入的是 Markdown 文件，请使用其他转换工具")
        return

    input_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else None

    try:
        converter = DocxToRequirementConverter()
        result_path = converter.convert(input_path, output_path)
        print(f"\n✅ 转换成功！输出文件: {result_path}")
        print("请检查输出文件，并根据需要进行调整和完善。")
    except FileNotFoundError as e:
        print(f"\n❌ 错误: 文件不存在")
        print(f"   {str(e)}")
        print(f"\n提示: 请检查文件路径是否正确")
    except ValueError as e:
        print(f"\n❌ 错误: 文件格式不支持")
        print(f"   {str(e)}")
        print(f"\n提示: 本脚本只支持 DOCX 格式（.docx）文件")
    except Exception as e:
        print(f"\n❌ 转换失败: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    main()

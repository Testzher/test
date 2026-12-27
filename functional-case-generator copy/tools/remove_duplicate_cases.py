#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
资深测试工程师：智能识别并删除MD文件中重复的测试用例

功能：
1. 完整解析每个测试用例的所有字段（用例ID、功能点、优先级、前置条件、操作步骤、预期结果等）
2. 智能识别重复用例：
   - 用例ID完全相同
   - 操作步骤高度相似（内容重复）
   - 预期结果相同且操作步骤相似（可能是重复用例的不同版本）
3. 删除前面出现的重复用例，保留最后一个（通常是最新版本）

使用方法：
    python tools/remove_duplicate_cases.py <md_file_path> [--output <output_file>] [--dry-run] [--similarity-threshold <0.0-1.0>]

参数：
    md_file_path: 要处理的MD文件路径
    --output: 输出文件路径（可选，默认覆盖原文件）
    --dry-run: 仅统计不删除（可选）
    --similarity-threshold: 相似度阈值，默认0.85（0.0-1.0之间，值越大越严格）

示例：
    # 处理文件并覆盖原文件
    python tools/remove_duplicate_cases.py tests/sample_ui_testcase.md
    
    # 输出到新文件
    python tools/remove_duplicate_cases.py tests/sample_ui_testcase.md --output output.md
    
    # 仅统计不删除
    python tools/remove_duplicate_cases.py tests/sample_ui_testcase.md --dry-run
    
    # 使用更严格的相似度阈值（0.9）
    python tools/remove_duplicate_cases.py tests/sample_ui_testcase.md --similarity-threshold 0.9
"""

import re
import sys
import argparse
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from collections import defaultdict
from difflib import SequenceMatcher


class TestCase:
    """测试用例类"""
    def __init__(self, case_id: str, start_line: int, end_line: int):
        self.case_id = case_id
        self.start_line = start_line
        self.end_line = end_line
        self.feature_point = ""
        self.priority = ""
        self.preconditions = []
        self.steps = []
        self.expectations = []
        self.dependencies = ""
        self.raw_lines = []  # 原始行内容
        
    def get_content_signature(self) -> str:
        """获取用例内容签名（用于相似度比较）"""
        # 组合关键字段作为签名
        steps_text = " ".join(self.steps)
        expectations_text = " ".join(self.expectations)
        preconditions_text = " ".join(self.preconditions)
        return f"{steps_text} {expectations_text} {preconditions_text}"
    
    def get_normalized_steps(self) -> str:
        """获取规范化的操作步骤（去除序号、标点等）"""
        normalized = []
        for step in self.steps:
            # 移除序号（如 "1. ", "2. "）
            step = re.sub(r'^\d+[\.。、]\s*', '', step)
            # 移除特殊标记（如【】、引号等）
            step = re.sub(r'[【】\[\]""''（）()]', '', step)
            # 转换为小写并去除多余空格
            step = ' '.join(step.lower().split())
            if step:
                normalized.append(step)
        return " ".join(normalized)
    
    def get_normalized_expectations(self) -> str:
        """获取规范化的预期结果"""
        normalized = []
        for exp in self.expectations:
            exp = re.sub(r'^\d+[\.。、]\s*', '', exp)
            exp = re.sub(r'[【】\[\]""''（）()]', '', exp)
            exp = ' '.join(exp.lower().split())
            if exp:
                normalized.append(exp)
        return " ".join(normalized)
    
    def similarity_to(self, other: 'TestCase') -> float:
        """计算与另一个用例的相似度（0.0-1.0）"""
        if not isinstance(other, TestCase):
            return 0.0
        
        # 1. 用例ID完全相同（100%相似）
        if self.case_id == other.case_id:
            return 1.0
        
        # 2. 比较操作步骤相似度（权重60%）
        steps_sim = SequenceMatcher(None, 
                                   self.get_normalized_steps(),
                                   other.get_normalized_steps()).ratio()
        
        # 3. 比较预期结果相似度（权重30%）
        exp_sim = SequenceMatcher(None,
                                 self.get_normalized_expectations(),
                                 other.get_normalized_expectations()).ratio()
        
        # 4. 比较前置条件相似度（权重10%）
        pre_sim = 0.0
        if self.preconditions and other.preconditions:
            pre_sim = SequenceMatcher(None,
                                     " ".join(self.preconditions),
                                     " ".join(other.preconditions)).ratio()
        
        # 综合相似度
        total_sim = steps_sim * 0.6 + exp_sim * 0.3 + pre_sim * 0.1
        
        return total_sim


def extract_case_id(line: str) -> Optional[str]:
    """从行中提取用例ID"""
    # 匹配四级或五级标题中的用例ID
    pattern = r'^#{4,5}\s*用例ID[：:]\s*(.+)$'
    match = re.match(pattern, line)
    if match:
        case_id = match.group(1).strip()
        # 移除可能的标注，如 [new], [mod] 等
        case_id = re.sub(r'\s*\[(new|mod|update|delete)\]\s*$', '', case_id, flags=re.IGNORECASE)
        return case_id
    return None


def parse_test_cases(lines: List[str]) -> List[TestCase]:
    """解析所有测试用例"""
    cases = []
    current_case: Optional[TestCase] = None
    current_section = None
    
    for i, line in enumerate(lines):
        stripped = line.strip()
        
        # 检查是否是用例ID行
        case_id = extract_case_id(stripped)
        if case_id:
            # 保存上一个用例
            if current_case:
                current_case.end_line = i - 1
                cases.append(current_case)
            
            # 开始新用例
            current_case = TestCase(case_id, i, i)
            current_section = None
            current_case.raw_lines.append(line)
            continue
        
        # 如果当前没有用例，跳过
        if not current_case:
            continue
        
        current_case.raw_lines.append(line)
        
        # 检查是否是字段标题
        if stripped.startswith('######'):
            heading_text = re.sub(r'^#+\s*', '', stripped).strip()
            
            # 功能点
            if '功能点' in heading_text:
                match = re.search(r'功能点[：:]\s*(.+)', heading_text)
                if match:
                    current_case.feature_point = match.group(1).strip()
                current_section = None
            
            # 优先级
            elif '优先级' in heading_text:
                match = re.search(r'优先级[：:]\s*(.+)', heading_text)
                if match:
                    current_case.priority = match.group(1).strip()
                current_section = None
            
            # 前置条件
            elif '前置条件' in heading_text:
                current_section = 'preconditions'
                # 尝试从标题行提取内容
                match = re.search(r'前置条件[：:]?\s*(.+)', heading_text)
                if match and match.group(1).strip():
                    current_case.preconditions.append(match.group(1).strip())
            
            # 操作步骤
            elif '操作步骤' in heading_text:
                current_section = 'steps'
            
            # 预期结果
            elif '预期结果' in heading_text:
                current_section = 'expectations'
                # 尝试从标题行提取内容
                match = re.search(r'预期结果[：:]?\s*(.+)', heading_text)
                if match and match.group(1).strip():
                    current_case.expectations.append(match.group(1).strip())
            
            # 用例依赖
            elif '用例依赖' in heading_text or '依赖' in heading_text:
                current_section = None
                match = re.search(r'用例依赖[：:]?\s*(.+)', heading_text)
                if match:
                    current_case.dependencies = match.group(1).strip()
            
            else:
                current_section = None
        
        # 处理内容行
        elif current_section and stripped:
            # 跳过空行和只有标点的行
            if len(stripped) < 2:
                continue
            
            if current_section == 'preconditions':
                current_case.preconditions.append(stripped)
            elif current_section == 'steps':
                current_case.steps.append(stripped)
            elif current_section == 'expectations':
                current_case.expectations.append(stripped)
    
    # 保存最后一个用例
    if current_case:
        current_case.end_line = len(lines) - 1
        cases.append(current_case)
    
    return cases


def find_duplicate_cases(cases: List[TestCase], similarity_threshold: float = 0.85) -> Dict[int, Tuple[int, float, str]]:
    """
    找出重复的用例
    
    返回: {要删除的用例索引: (保留的用例索引, 相似度, 原因)}
    """
    duplicates = {}
    n = len(cases)
    
    # 从后往前遍历，保留最后一个
    for i in range(n - 1, -1, -1):
        case_i = cases[i]
        
        # 检查前面是否有重复的用例
        for j in range(i - 1, -1, -1):
            case_j = cases[j]
            
            similarity = case_i.similarity_to(case_j)
            
            if similarity >= similarity_threshold:
                # 找到重复，标记前面的用例（j）为要删除
                reason = ""
                if similarity == 1.0:
                    if case_i.case_id == case_j.case_id:
                        reason = f"用例ID完全相同: {case_i.case_id}"
                    else:
                        reason = f"内容完全相同（用例ID不同: {case_j.case_id} vs {case_i.case_id}）"
                else:
                    reason = f"高度相似（相似度: {similarity:.2%}，用例ID: {case_j.case_id} vs {case_i.case_id}）"
                
                duplicates[j] = (i, similarity, reason)
                break  # 每个用例只标记一次（保留最后一个）
    
    return duplicates


def remove_duplicate_cases(md_content: str, dry_run: bool = False, similarity_threshold: float = 0.85) -> Tuple[str, Dict]:
    """
    删除重复的用例，保留最后一个
    
    参数:
        md_content: MD文件内容
        dry_run: 是否仅统计不删除
        similarity_threshold: 相似度阈值（0.0-1.0）
    
    返回:
        (处理后的内容, 统计信息字典)
    """
    lines = md_content.splitlines(keepends=True)
    
    # 解析所有用例
    cases = parse_test_cases([line.rstrip('\n\r') for line in lines])
    
    if not cases:
        print("⚠️  未找到任何测试用例")
        return md_content, {}
    
    print(f"\n📊 解析结果：")
    print(f"   总用例数: {len(cases)}")
    
    # 找出重复用例
    duplicates = find_duplicate_cases(cases, similarity_threshold)
    
    if not duplicates:
        print(f"   ✅ 未发现重复用例（相似度阈值: {similarity_threshold:.0%}）")
        return md_content, {"total": len(cases), "duplicates": 0}
    
    # 统计信息
    duplicate_by_id = defaultdict(int)
    duplicate_by_similarity = defaultdict(int)
    
    print(f"\n📋 发现的重复用例（相似度阈值: {similarity_threshold:.0%}）：")
    for j, (i, sim, reason) in sorted(duplicates.items()):
        case_j = cases[j]
        case_i = cases[i]
        duplicate_by_id[case_j.case_id] += 1
        duplicate_by_similarity[f"{sim:.0%}"] += 1
        print(f"   [{j+1}] {case_j.case_id}")
        print(f"       相似度: {sim:.2%}")
        print(f"       原因: {reason}")
        print(f"       保留: [{i+1}] {case_i.case_id}")
        print()
    
    print(f"\n📈 统计摘要：")
    print(f"   将删除 {len(duplicates)} 个重复用例")
    print(f"   将保留 {len(cases) - len(duplicates)} 个唯一用例")
    
    if dry_run:
        print("\n🔍 仅统计模式，不执行删除操作")
        return md_content, {
            "total": len(cases),
            "duplicates": len(duplicates),
            "duplicate_details": duplicates
        }
    
    # 确定要删除的行
    lines_to_remove = set()
    for j in duplicates.keys():
        case = cases[j]
        lines_to_remove.update(range(case.start_line, case.end_line + 1))
    
    # 从后往前删除，避免索引变化
    lines_to_remove_sorted = sorted(lines_to_remove, reverse=True)
    
    # 删除重复的用例块
    for line_num in lines_to_remove_sorted:
        del lines[line_num]
    
    # 重新组合内容
    result_content = ''.join(lines)
    
    print(f"\n✅ 已删除 {len(lines_to_remove_sorted)} 行，保留 {len(cases) - len(duplicates)} 个用例")
    
    return result_content, {
        "total": len(cases),
        "duplicates": len(duplicates),
        "removed_lines": len(lines_to_remove_sorted)
    }


def main():
    parser = argparse.ArgumentParser(
        description='资深测试工程师：智能识别并删除MD文件中重复的测试用例',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    parser.add_argument('md_file', type=str, help='要处理的MD文件路径')
    parser.add_argument('--output', '-o', type=str, help='输出文件路径（默认覆盖原文件）')
    parser.add_argument('--dry-run', action='store_true', help='仅统计不删除')
    parser.add_argument('--similarity-threshold', type=float, default=0.85,
                       help='相似度阈值（0.0-1.0，默认0.85，值越大越严格）')
    
    args = parser.parse_args()
    
    # 验证相似度阈值
    if not 0.0 <= args.similarity_threshold <= 1.0:
        print("❌ 错误：相似度阈值必须在 0.0 到 1.0 之间")
        sys.exit(1)
    
    # 解析文件路径
    md_file_path = Path(args.md_file)
    if not md_file_path.is_absolute():
        # 如果是相对路径，尝试从项目根目录解析
        project_root = Path(__file__).resolve().parent.parent
        md_file_path = project_root / args.md_file
    
    # 检查文件是否存在
    if not md_file_path.exists():
        print(f"❌ 错误：文件不存在: {md_file_path}")
        sys.exit(1)
    
    # 读取文件内容
    try:
        md_content = md_file_path.read_text(encoding='utf-8')
    except Exception as e:
        print(f"❌ 错误：读取文件失败: {e}")
        sys.exit(1)
    
    print(f"📄 处理文件: {md_file_path}")
    print(f"   文件大小: {len(md_content)} 字符")
    print(f"   相似度阈值: {args.similarity_threshold:.0%}")
    
    # 处理文件
    result_content, stats = remove_duplicate_cases(md_content, dry_run=args.dry_run, 
                                                   similarity_threshold=args.similarity_threshold)
    
    # 确定输出文件
    if args.dry_run:
        print("\n✅ 统计完成（仅统计模式，未修改文件）")
        return
    
    output_file_path = Path(args.output) if args.output else md_file_path
    if not output_file_path.is_absolute() and args.output:
        project_root = Path(__file__).resolve().parent.parent
        output_file_path = project_root / args.output
    
    # 保存结果
    try:
        output_file_path.write_text(result_content, encoding='utf-8')
        print(f"\n✅ 处理完成，结果已保存到: {output_file_path}")
        
        # 显示文件大小变化
        original_size = len(md_content)
        new_size = len(result_content)
        reduction = original_size - new_size
        reduction_percent = (reduction / original_size * 100) if original_size > 0 else 0
        print(f"   原始大小: {original_size:,} 字符")
        print(f"   处理后大小: {new_size:,} 字符")
        print(f"   减少: {reduction:,} 字符 ({reduction_percent:.2f}%)")
    except Exception as e:
        print(f"❌ 错误：保存文件失败: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()

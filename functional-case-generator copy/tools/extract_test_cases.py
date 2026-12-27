#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
从 Markdown 文件中提取测试用例名称并保存为 CSV 文件
"""

import re
import csv
import os
from pathlib import Path
from typing import List, Optional


def extract_test_case_names(md_file_path: str) -> List[str]:
    """
    从 Markdown 文件中提取所有用例名称
    
    Args:
        md_file_path: Markdown 文件路径
        
    Returns:
        list: 用例名称列表
    """
    case_names = []
    
    with open(md_file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 匹配格式：##### 用例ID：用例名称[new] 或 ##### 用例ID：用例名称_[new] 或 ##### 用例ID：用例名称
    pattern = r'^##### 用例ID：(.+?)(?:\[new\]|_\[new\])?$'
    
    for line in content.split('\n'):
        match = re.match(pattern, line.strip())
        if match:
            case_name = match.group(1).strip()
            if case_name:
                case_names.append(case_name)
    
    return case_names


def save_to_csv(case_names: List[str], output_file_path: str, default_adopted: int = 1) -> None:
    """
    将用例名称保存到 CSV 文件
    
    Args:
        case_names: 用例名称列表
        output_file_path: 输出 CSV 文件路径
        default_adopted: 默认 adopted 值（1 表示已采用，0 表示未采用）
    """
    # 确保输出目录存在
    output_dir = os.path.dirname(output_file_path)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)
    
    with open(output_file_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        # 写入表头
        writer.writerow(['case_id', 'adopted'])
        # 写入用例数据
        for case_name in case_names:
            writer.writerow([case_name, default_adopted])


def extract_and_save(md_file_path: str, output_file_path: str, default_adopted: int = 1) -> dict:
    """
    提取用例名称并保存到 CSV 文件的完整流程
    
    Args:
        md_file_path: Markdown 文件路径
        output_file_path: 输出 CSV 文件路径
        default_adopted: 默认 adopted 值
        
    Returns:
        dict: 包含提取结果的字典
    """
    # 检查输入文件是否存在
    if not os.path.exists(md_file_path):
        return {
            "success": False,
            "error": f"文件不存在: {md_file_path}",
            "case_count": 0
        }
    
    # 提取用例名称
    case_names = extract_test_case_names(md_file_path)
    
    if not case_names:
        return {
            "success": False,
            "error": "未找到任何用例名称",
            "case_count": 0
        }
    
    # 保存到 CSV
    save_to_csv(case_names, output_file_path, default_adopted)
    
    return {
        "success": True,
        "case_count": len(case_names),
        "output_file": output_file_path,
        "case_names": case_names
    }


def main():
    """命令行入口"""
    # 输入文件路径
    md_file = 'KAX/response-全部.md'
    
    # 输出文件路径（可以根据需要修改）
    output_file = 'KAX/test_cases_extracted.csv'
    
    result = extract_and_save(md_file, output_file)
    
    if result["success"]:
        print(f"成功提取 {result['case_count']} 个用例名称")
        print(f"已保存到: {result['output_file']}")
    else:
        print(f"错误: {result.get('error', '未知错误')}")


if __name__ == '__main__':
    main()

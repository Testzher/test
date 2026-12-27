#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试用例提取智能体
从 Markdown 文件中提取测试用例名称并保存为 CSV 文件
"""

import os
from typing import Dict, Any, Optional
from pathlib import Path

# 添加项目根目录到路径
import sys
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tools.extract_test_cases import extract_test_case_names, save_to_csv, extract_and_save


class TestCaseExtractorAgent:
    """测试用例提取智能体"""
    
    def __init__(self):
        """初始化智能体"""
        pass
    
    def run(self, 
            md_file_path: str,
            output_file_path: Optional[str] = None,
            default_adopted: int = -1,
            **kwargs: Any) -> Dict[str, Any]:
        """
        运行测试用例提取流程
        
        Args:
            md_file_path: Markdown 文件路径
            output_file_path: 输出 CSV 文件路径（可选，默认与输入文件同目录）
            default_adopted: 默认 adopted 值（1 表示已采用，0 表示未采用，-1 表示占位符）
            **kwargs: 其他参数
            
        Returns:
            dict: 提取结果
        """
        # 如果没有指定输出文件路径，自动生成
        if not output_file_path:
            md_path = Path(md_file_path)
            output_file_path = str(md_path.parent / f"{md_path.stem}_extracted.csv")
        
        # 调用提取函数
        result = extract_and_save(md_file_path, output_file_path, default_adopted)
        
        return result
    
    def extract_only(self, md_file_path: str) -> Dict[str, Any]:
        """
        仅提取用例名称，不保存文件
        
        Args:
            md_file_path: Markdown 文件路径
            
        Returns:
            dict: 提取结果
        """
        if not os.path.exists(md_file_path):
            return {
                "success": False,
                "error": f"文件不存在: {md_file_path}",
                "case_count": 0,
                "case_names": []
            }
        
        case_names = extract_test_case_names(md_file_path)
        
        return {
            "success": True,
            "case_count": len(case_names),
            "case_names": case_names
        }

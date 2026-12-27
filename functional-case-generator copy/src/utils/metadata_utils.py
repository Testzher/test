"""元数据处理通用工具。"""


def pick_newer(existing_version: str, candidate_version: str) -> bool:
    """
    比较两个版本字符串，判断候选版本是否更新。
    
    Args:
        existing_version: 现有版本
        candidate_version: 候选版本
        
    Returns:
        如果候选版本更新，返回 True；否则返回 False
    """
    if not existing_version:
        return True
    if not candidate_version:
        return False
    return candidate_version >= existing_version


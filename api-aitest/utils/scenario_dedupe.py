"""场景化用例去重：合集批量与单场景文件二选一，避免重复执行。"""

from __future__ import annotations

from pathlib import Path


BATCH_FLOW_NAME = "test_flow_all_mall.py"


def list_individual_flow_tests(directory: Path) -> list[Path]:
    """同目录下除批量入口、variants 外的单场景 Happy Path 文件。"""
    if not directory.is_dir():
        return []
    return sorted(
        p
        for p in directory.glob("test_flow_*.py")
        if p.name != BATCH_FLOW_NAME and not p.name.endswith("_variants.py")
    )


def should_ignore_batch_flow(path: Path) -> bool:
    """
    若目录内已有单场景 test_flow_*.py，则忽略 test_flow_all_mall.py，
    避免与 P0/F1～F6 单文件重复收集同一批场景。
    显式指定只跑 all_mall 时不会走到目录级 ignore。
    """
    if path.name != BATCH_FLOW_NAME:
        return False
    return bool(list_individual_flow_tests(path.parent))


def batch_ignore_path_for_target(target: Path) -> Path | None:
    """执行目录时返回应 --ignore 的 all_mall 路径（若需去重）。"""
    directory = target if target.is_dir() else target.parent
    batch = directory / BATCH_FLOW_NAME
    if batch.is_file() and should_ignore_batch_flow(batch):
        return batch
    return None

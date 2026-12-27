"""功能用例生成记忆与反馈子系统。"""

from src.memory.store import MemoryStore, resolve_memory_dir
from src.memory.injector import build_memory_block
from src.memory.kb_filter import filter_kb_by_suppressed_sources
from src.memory.extractor import (
    extract_from_quality_report,
    extract_from_case_diff,
    extract_module_patterns_from_adopted,
    extract_rejected_cases_from_md,
    record_kb_feedback,
    run_auto_extract_after_generation,
    ingest_feedback,
)

__all__ = [
    "MemoryStore",
    "resolve_memory_dir",
    "build_memory_block",
    "filter_kb_by_suppressed_sources",
    "extract_from_quality_report",
    "extract_from_case_diff",
    "extract_module_patterns_from_adopted",
    "extract_rejected_cases_from_md",
    "record_kb_feedback",
    "run_auto_extract_after_generation",
    "ingest_feedback",
]

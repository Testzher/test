"""
功能用例生成：将 generate_test_cases 中的 print 输出同时写入磁盘日志（与控制台一致）。

read_file 内大量使用 print 而非 logger，故在 API 层对 stdout/stderr 做 Tee。
"""
from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Mapping, Optional, TextIO

from src.utils.stdio_utf8 import ensure_utf8_stdio, safe_write

# 兼容旧 import：from src.utils.functional_case_generation_log import ensure_utf8_stdio
__all__ = ["ensure_utf8_stdio", "generation_session_log", "_Tee"]


class _Tee(TextIO):
    """写入主流（如控制台）与附加流（日志文件）。"""

    def __init__(self, primary: TextIO, *extra: TextIO) -> None:
        self._primary = primary
        self._extra = extra

    def write(self, data: str) -> int:
        # 主控台在 Windows GBK 下可能无法编码 emoji；日志文件保持原文
        safe_write(self._primary, data)
        for f in self._extra:
            f.write(data)
        return len(data)

    def flush(self) -> None:
        self._primary.flush()
        for f in self._extra:
            f.flush()

    def isatty(self) -> bool:
        return self._primary.isatty()


def _write_metadata(logf: TextIO, metadata: Mapping[str, Any]) -> None:
    logf.write("=== 功能用例生成 / 会话元信息 ===\n")
    for k, v in metadata.items():
        logf.write(f"{k}: {v}\n")
    logf.write("---\n")
    logf.flush()


@contextmanager
def generation_session_log(
    log_path: Path,
    metadata: Optional[Mapping[str, Any]] = None,
):
    """
    将当前线程的 sys.stdout / sys.stderr 重定向为 Tee(原流, 日志文件)。
    须在调用 generate_test_cases 的同步函数内使用（executor 线程内）。
    """
    ensure_utf8_stdio()
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # 优先使用已 reconfigure 的当前流，避免 __stdout__ 仍为 GBK
    primary_out = sys.stdout
    primary_err = sys.stderr
    # 若当前已是 Tee，回退到底层，避免嵌套
    if isinstance(primary_out, _Tee):
        primary_out = primary_out._primary
    if isinstance(primary_err, _Tee):
        primary_err = primary_err._primary

    old_out = sys.stdout
    old_err = sys.stderr
    logf: Optional[Any] = None
    try:
        logf = open(log_path, "w", encoding="utf-8", newline="\n")
        if metadata:
            _write_metadata(logf, metadata)
        sys.stdout = _Tee(primary_out, logf)
        sys.stderr = _Tee(primary_err, logf)
        yield log_path
    finally:
        sys.stdout = old_out
        sys.stderr = old_err
        if logf is not None:
            try:
                logf.flush()
            finally:
                logf.close()

"""Windows 控制台（常见 GBK）下安全输出 UTF-8 / emoji。"""
from __future__ import annotations

import sys
from typing import Iterable, Optional, TextIO


def _reconfigure_stream(stream: Optional[TextIO]) -> None:
    if stream is None:
        return
    reconfigure = getattr(stream, "reconfigure", None)
    if not callable(reconfigure):
        return
    try:
        reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        # 部分嵌入式/重定向流不支持 reconfigure
        pass


def ensure_utf8_stdio() -> None:
    """将 stdout/stderr（含 __stdout__/__stderr__）尽量切换为 UTF-8。"""
    streams: Iterable[Optional[TextIO]] = (
        getattr(sys, "stdout", None),
        getattr(sys, "stderr", None),
        getattr(sys, "__stdout__", None),
        getattr(sys, "__stderr__", None),
    )
    seen: set[int] = set()
    for stream in streams:
        if stream is None:
            continue
        ident = id(stream)
        if ident in seen:
            continue
        seen.add(ident)
        _reconfigure_stream(stream)


def safe_write(stream: TextIO, data: str) -> int:
    """向文本流写入；若当前编码无法表示字符，则替换后重试。"""
    try:
        return stream.write(data)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "utf-8"
        safe = data.encode(encoding, errors="replace").decode(encoding, errors="replace")
        return stream.write(safe)


def safe_print(
    *args,
    sep: str = " ",
    end: str = "\n",
    file: Optional[TextIO] = None,
    flush: bool = False,
) -> None:
    """print 的容错封装，优先用于含 emoji 的诊断输出。"""
    target = file if file is not None else sys.stdout
    text = sep.join(str(a) for a in args) + end
    safe_write(target, text)
    if flush:
        flush_fn = getattr(target, "flush", None)
        if callable(flush_fn):
            flush_fn()

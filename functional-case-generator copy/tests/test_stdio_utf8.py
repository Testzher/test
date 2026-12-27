"""Windows GBK 控制台下含 emoji 的 print 不应导致生成失败。"""
import io

from src.utils.functional_case_generation_log import _Tee
from src.utils.stdio_utf8 import ensure_utf8_stdio, safe_write

# 与线上报错一致：'\u26a0'（⚠）无法被 gbk 编码
_WARNING_LINE = "⚠️ category 为空，自动禁用知识库\n"


def test_gbk_stream_rejects_warning_emoji_without_helper():
    """对照：严格 GBK 流直接写入会失败（复现根因）。"""
    buf = io.BytesIO()
    gbk_stream = io.TextIOWrapper(buf, encoding="gbk", errors="strict", write_through=True)
    raised = False
    try:
        gbk_stream.write(_WARNING_LINE)
    except UnicodeEncodeError as e:
        raised = True
        assert "\\u26a0" in repr(e) or "\u26a0" in str(e) or e.object.startswith("\u26a0")
    assert raised, "预期 GBK 严格模式无法编码 ⚠"


def test_safe_write_to_gbk_stream_with_warning_emoji():
    buf = io.BytesIO()
    gbk_stream = io.TextIOWrapper(buf, encoding="gbk", errors="strict", write_through=True)
    safe_write(gbk_stream, _WARNING_LINE)
    gbk_stream.flush()
    assert len(buf.getvalue()) > 0


def test_tee_write_to_gbk_primary_with_warning_emoji():
    primary_buf = io.BytesIO()
    primary = io.TextIOWrapper(primary_buf, encoding="gbk", errors="strict", write_through=True)
    log_buf = io.StringIO()
    tee = _Tee(primary, log_buf)
    tee.write(_WARNING_LINE)
    assert "category" in log_buf.getvalue()


def test_ensure_utf8_stdio_is_idempotent():
    ensure_utf8_stdio()
    ensure_utf8_stdio()


def test_generation_session_log_accepts_str_path(tmp_path):
    from src.utils.functional_case_generation_log import generation_session_log

    log_file = tmp_path / "gen.log"
    with generation_session_log(str(log_file), metadata={"k": "v"}):
        print("⚠️ ok")
    text = log_file.read_text(encoding="utf-8")
    assert "ok" in text
    assert "k: v" in text

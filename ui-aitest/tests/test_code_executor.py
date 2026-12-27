from unittest.mock import MagicMock

import pytest

from ui.code_executor import (
    execute_playwright_code,
    normalize_playwright_code,
    validate_playwright_code,
)


def test_validate_rejects_import():
    with pytest.raises(ValueError):
        validate_playwright_code("import os\npage.click('x')")


def test_validate_rejects_open():
    with pytest.raises(ValueError):
        validate_playwright_code("open('x','w')")


def test_validate_rejects_eval():
    with pytest.raises(ValueError):
        validate_playwright_code("eval('1')\npage.click('x')")


def test_validate_rejects_exec():
    with pytest.raises(ValueError):
        validate_playwright_code("exec('page.click(\"x\")')")


def test_validate_allows_page_click():
    validate_playwright_code("page.get_by_role('button', name='登录').click()")


def test_normalize_strips_await():
    out = normalize_playwright_code('await page.click("x")')
    assert "await" not in out
    assert 'page.click("x")' in out or "page.click('x')" in out


def test_normalize_adds_exact_true_to_placeholder():
    out = normalize_playwright_code(
        'page.get_by_placeholder("请输入密码").fill("123456")'
    )
    assert "exact=True" in out or "exact = True" in out
    assert "请输入密码" in out


def test_normalize_keeps_existing_exact_on_placeholder():
    src = 'page.get_by_placeholder("请输入密码", exact=False).fill("1")'
    out = normalize_playwright_code(src)
    assert "exact=False" in out or "exact = False" in out
    assert out.count("exact") == 1


def test_validate_strips_await_and_passes():
    cleaned = validate_playwright_code(
        'await page.get_by_role("button", name="登录").click()'
    )
    assert "await" not in cleaned
    assert "page.get_by_role" in cleaned


def test_validate_rejects_re_compile():
    with pytest.raises(ValueError, match="name not allowed"):
        validate_playwright_code(
            'page.get_by_text(re.compile(r"添加")).first.wait_for(state="visible")'
        )


def test_validate_allows_true_false_none():
    validate_playwright_code('page.get_by_placeholder("请输入密码", exact=True)')


def test_execute_strips_await_before_run():
    page = MagicMock()
    cleaned = execute_playwright_code(page, 'await page.evaluate("1")', wait_ms=100)
    assert "await" not in cleaned
    page.evaluate.assert_called()


def test_execute_waits_then_runs():
    page = MagicMock()
    execute_playwright_code(page, "page.evaluate('1')", wait_ms=2000)
    page.wait_for_timeout.assert_called_with(2000)
    call_names = [c[0] for c in page.method_calls]
    assert call_names.index("wait_for_timeout") < call_names.index("evaluate")

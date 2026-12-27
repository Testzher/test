from pathlib import Path

from src.execution.functional_case_parse import FunctionalCase
import re

from src.execution.case_to_ui_md import (
    REWRITE_SYSTEM_PROMPT,
    build_rewrite_prompt,
    normalize_ui_case_entry,
    safe_case_filename,
    write_ui_case_file,
    parse_llm_ui_markdown,
    rewrite_all_cases,
    rewrite_one_case,
    validate_ui_case_markdown,
)
import pytest


def test_rewrite_prompt_requires_explicit_page_entry():
    assert "打开 URL" in REWRITE_SYSTEM_PROMPT or "#/login" in REWRITE_SYSTEM_PROMPT
    assert "免费注册" in REWRITE_SYSTEM_PROMPT


def test_normalize_ui_case_entry_register_vague_open():
    text = """# 注册提交成功
id: register_submit_success_73
base_url: ${BASE_URL}

## 场景说明
注册

## 步骤
1. 打开注册页面
2. 输入手机号
3. 断言：注册成功
"""
    out = normalize_ui_case_entry(text)
    assert "base_url: ${BASE_URL}#/login?type=register" in out
    assert "打开注册页面" not in out
    assert "注册」Tab" in out or "注册 Tab" in out
    assert "2. 输入手机号" in out


def test_normalize_ui_case_entry_keeps_click_free_register():
    text = """# 注册并登录
id: reg_login
base_url: ${BASE_URL}

## 场景说明
从首页注册

## 步骤
1. 点击「免费注册」
2. 输入手机号
"""
    out = normalize_ui_case_entry(text)
    assert "base_url: ${BASE_URL}" in out
    assert "#/login?type=register" not in out.split("## 步骤")[0]
    assert "点击「免费注册」" in out


def test_rewrite_one_case_normalizes_register_entry():
    case = FunctionalCase(
        case_id="注册_01", title="注册成功", priority="P0", feature="注册",
        preconditions="无", steps=["打开注册页", "提交"], expected=["成功"],
    )
    raw = """# 注册成功
id: register_01
base_url: ${BASE_URL}

## 场景说明
注册

## 步骤
1. 打开登录/注册页面，切换至「注册」Tab
2. 点击注册
3. 断言：成功
"""

    def chat_fn(prompt, system=None):
        return raw

    out = rewrite_one_case(case, chat_fn=chat_fn)
    assert "base_url: ${BASE_URL}#/login?type=register" in out
    assert "打开登录/注册页面" not in out


def test_normalize_replaces_ephemeral_register_success_toast_assert():
    text = """# 注册流程_注册成功提示
id: register_success_14
base_url: ${BASE_URL}#/login?type=register

## 场景说明
注册成功

## 步骤
1. 确认当前在「注册」Tab；若为「登录」Tab则点击「注册」
2. 输入手机号
3. 输入密码
4. 确认密码
5. 点击「注册」按钮
6. 断言：页面提示「注册成功，请登录」
7. 断言：页面自动切换至登录 Tab
8. 断言：手机号输入框自动填入已注册手机号
9. 断言：成功 Toast 轻提示约 3 秒后自动消失
"""
    out = normalize_ui_case_entry(text)
    assert "注册成功，请登录" not in out
    assert "Toast" not in out
    assert "登录」Tab" in out or "登录 Tab" in out
    assert "请确认密码" in out  # 用稳定后果：确认密码框不可见
    assert "手机号" in out
    # 步骤应可重新编号且无空洞
    assert "5. 点击「注册」按钮" in out
    assert re.search(r"(?m)^6\. 断言：", out)


def test_rewrite_prompt_mentions_stable_register_success_assert():
    assert "Toast" in REWRITE_SYSTEM_PROMPT or "登录」Tab" in REWRITE_SYSTEM_PROMPT
    assert "短时" in REWRITE_SYSTEM_PROMPT or "稳定" in REWRITE_SYSTEM_PROMPT


def test_safe_filename():
    assert safe_case_filename("注册/合法:手机号_01") == "注册_合法_手机号_01"


def test_build_rewrite_prompt_contains_steps():
    c = FunctionalCase(
        case_id="登录_01", title="登录_01", priority="P0", feature="登录",
        preconditions="无", steps=["点击登录"], expected=["出现首页"],
    )
    p = build_rewrite_prompt(c)
    assert "点击登录" in p
    assert "出现首页" in p
    assert "断言：" in p


def test_write_ui_case_file(tmp_path):
    text = """# 后台登录
id: login_01
base_url: ${BASE_URL}

## 场景说明
登录

## 步骤
1. 点击登录
2. 断言：页面出现首页
"""
    path = write_ui_case_file(tmp_path, "login_01", text)
    assert path.is_file()
    assert "id: login_01" in path.read_text(encoding="utf-8")


def test_parse_llm_ui_markdown_strips_fence():
    raw = "```markdown\n# T\nid: t1\nbase_url: ${BASE_URL}\n\n## 场景说明\nx\n\n## 步骤\n1. a\n```"
    out = parse_llm_ui_markdown(raw)
    assert out.startswith("# T")
    assert "```" not in out


def test_validate_ui_case_markdown_ok():
    text = "# T\nid: t1\nbase_url: ${BASE_URL}\n\n## 步骤\n1. a\n"
    validate_ui_case_markdown(text)


@pytest.mark.parametrize(
    "bad",
    [
        "id: t1\n## 步骤\n1. a\n",
        "# T\n## 步骤\n1. a\n",
        "# T\nid: t1\n## 场景说明\nx\n",
    ],
)
def test_validate_ui_case_markdown_rejects(bad):
    with pytest.raises(ValueError):
        validate_ui_case_markdown(bad)


def test_rewrite_one_case_rejects_invalid_schema():
    case = FunctionalCase(
        case_id="坏_01", title="坏", priority="P0", feature="F",
        preconditions="无", steps=["点"], expected=["好"],
    )

    def chat_fn(prompt, system=None):
        return "这不是合法 ui-aitest 用例"

    with pytest.raises(ValueError, match="schema"):
        rewrite_one_case(case, chat_fn=chat_fn)


def test_rewrite_all_cases_invalid_schema_counts_failed(tmp_path):
    case = FunctionalCase(
        case_id="坏_01", title="坏", priority="P0", feature="F",
        preconditions="无", steps=["点"], expected=["好"],
    )

    def chat_fn(prompt, system=None):
        return "随便一段话，没有标题和步骤"

    result = rewrite_all_cases([case], tmp_path, chat_fn=chat_fn)
    assert result["total"] == 1
    assert result["ok"] == 0
    assert result["failed"] == 1
    assert result["files"] == []
    assert not (tmp_path / "坏_01.md").exists()
    assert "坏_01:" in result["errors"][0]


def test_rewrite_all_cases_partial_success(tmp_path):
    """两条用例：首条成功、次条异常 → ok=1 failed=1，成功文件落盘。"""
    case_ok = FunctionalCase(
        case_id="登录_01", title="登录", priority="P0", feature="登录",
        preconditions="无", steps=["点击登录"], expected=["出现首页"],
    )
    case_fail = FunctionalCase(
        case_id="注册_02", title="注册", priority="P1", feature="注册",
        preconditions="无", steps=["填写手机号"], expected=["注册成功"],
    )
    valid_md = """# 登录
id: login_01
base_url: ${BASE_URL}

## 场景说明
登录

## 步骤
1. 点击登录
2. 断言：页面出现首页
"""
    calls: list[tuple[str, str | None]] = []

    def mock_chat_fn(prompt: str, system: str | None = None) -> str:
        calls.append((prompt, system))
        if "点击登录" in prompt:
            return valid_md
        raise RuntimeError("LLM error")

    result = rewrite_all_cases([case_ok, case_fail], tmp_path, chat_fn=mock_chat_fn)

    assert result == {
        "total": 2,
        "ok": 1,
        "failed": 1,
        "files": [str(tmp_path / "登录_01.md")],
        "errors": ["注册_02: LLM error"],
    }
    success_path = tmp_path / "登录_01.md"
    assert success_path.is_file()
    assert "id: login_01" in success_path.read_text(encoding="utf-8")

    assert len(calls) == 2
    ok_prompt, ok_system = calls[0]
    assert "点击登录" in ok_prompt
    assert ok_system == REWRITE_SYSTEM_PROMPT
    fail_prompt, fail_system = calls[1]
    assert "填写手机号" in fail_prompt
    assert fail_system == REWRITE_SYSTEM_PROMPT

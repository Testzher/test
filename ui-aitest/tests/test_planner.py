from unittest.mock import patch

from ui.planner import SYSTEM_PROMPT, plan_step_code


def test_system_prompt_requires_dropdown_open_and_select():
    """自然语言「省份选择浙江省」须生成打开+点选项，禁止只点占位文案。"""
    assert "下拉" in SYSTEM_PROMPT
    assert "打开" in SYSTEM_PROMPT and "选项" in SYSTEM_PROMPT
    assert "禁止只点击占位" in SYSTEM_PROMPT or "禁止只点占位" in SYSTEM_PROMPT
    assert "同一自然语言步骤内可写多行" in SYSTEM_PROMPT


@patch("ui.planner.chat_json")
def test_plan_step_code_parses_llm_json(mock_chat):
    mock_chat.return_value = (
        '{"code":"page.get_by_role(\'button\', name=\'登录\').click()"}'
    )
    code = plan_step_code("点击登录", {"elements": []}, description="登录场景")
    assert "get_by_role" in code
    assert "登录" in code


@patch("ui.planner.chat_json")
def test_plan_step_code_includes_error_context(mock_chat):
    mock_chat.return_value = '{"code":"page.locator(\'#ok\').click()"}'
    plan_step_code(
        "点击",
        {"url": "x"},
        description="",
        previous_error="Timeout",
        previous_code="page.locator('#bad').click()",
    )
    user = mock_chat.call_args[0][1]
    assert "Timeout" in user
    assert "#bad" in user

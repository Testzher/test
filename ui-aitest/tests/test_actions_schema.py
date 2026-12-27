import pytest

from ui.actions import (
    ACTION_TYPES,
    Action,
    execute_action,
    match_selector_from_snapshot,
    parse_action,
)


def test_parse_action_fill():
    action = parse_action(
        {"type": "fill", "target": "用户名", "value": "admin", "selector": "#username"}
    )
    assert action.type == "fill"
    assert action.value == "admin"
    assert action.selector == "#username"


def test_parse_action_rejects_unknown_type():
    with pytest.raises(ValueError):
        parse_action({"type": "drag", "target": "x"})


def test_match_selector_by_placeholder():
    snapshot = {
        "elements": [
            {"selector": "#user", "tag": "input", "placeholder": "用户名", "name": "", "text": ""},
            {"selector": "#pwd", "tag": "input", "placeholder": "密码", "name": "", "text": ""},
        ]
    }
    assert match_selector_from_snapshot(snapshot, "用户名") == "#user"


def test_action_types_cover_mvp():
    assert {"goto", "fill", "click", "assert_text", "assert_url", "wait"} <= set(ACTION_TYPES)


def test_parse_assert_text_maps_contains_to_text():
    """LLM 常把断言文案写进 contains；应规范为 text。"""
    action = parse_action({"type": "assert_text", "contains": "18000000022"})
    assert action.type == "assert_text"
    assert action.text == "18000000022"


def test_parse_assert_text_prefers_explicit_text():
    action = parse_action(
        {"type": "assert_text", "text": "欢迎", "contains": "忽略"}
    )
    assert action.text == "欢迎"


def test_click_prefers_button_over_wrong_input_selector(page):
    """LLM 误把输入框 id 当作登录按钮 selector 时，应点到 button。"""
    page.set_content(
        """
        <input id="el-id-4472-7" placeholder="请输入手机号" />
        <button type="button" id="login-btn">登录</button>
        <script>
          window.__clicked = null;
          document.getElementById('el-id-4472-7').addEventListener('click', () => {
            window.__clicked = 'input';
          });
          document.getElementById('login-btn').addEventListener('click', () => {
            window.__clicked = 'button';
          });
        </script>
        """
    )
    action = Action(type="click", target="登录按钮", selector="#el-id-4472-7")
    execute_action(page, action)
    assert page.evaluate("window.__clicked") == "button"


def test_click_get_by_role_when_selector_missing(page):
    page.set_content('<button type="submit">登录</button>')
    action = Action(type="click", target="登录")
    execute_action(page, action)
    # 能点到即可；若定位失败会抛 LookupError
    assert page.locator("button").count() == 1


def test_fill_still_prefers_explicit_selector(page):
    page.set_content(
        """
        <input id="phone" />
        <input id="other" placeholder="请输入手机号" />
        """
    )
    action = Action(
        type="fill",
        target="请输入手机号",
        value="18000000022",
        selector="#phone",
    )
    execute_action(page, action)
    assert page.locator("#phone").input_value() == "18000000022"
    assert page.locator("#other").input_value() == ""


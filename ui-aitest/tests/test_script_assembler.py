from pathlib import Path

from ui.script_assembler import assemble_script, write_generated_script


def test_assemble_script_contains_steps_and_waits():
    src = assemble_script(
        case_id="login_demo",
        base_url="https://example.com",
        steps_nl=["点击登录", "输入手机号"],
        step_codes=[
            "page.get_by_role('button', name='登录').click()",
            "page.get_by_placeholder('请输入手机号').fill('138')",
        ],
        wait_ms=2000,
    )
    assert "from playwright.sync_api import expect" in src
    assert "def test_login_demo(page):" in src
    assert 'page.goto("https://example.com")' in src
    assert "page.wait_for_timeout(2000)" in src
    assert "# step 1: 点击登录" in src
    assert "get_by_placeholder" in src


def test_write_generated_script(tmp_path, monkeypatch):
    monkeypatch.setattr("ui.script_assembler.GENERATED_DIR", tmp_path)
    path = write_generated_script(
        case_id="login_demo",
        base_url="https://example.com",
        steps_nl=["x"],
        step_codes=["page.goto('https://example.com')"],
        wait_ms=2000,
    )
    assert path == tmp_path / "login_demo.py"
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert "from playwright.sync_api import expect" in text
    assert "def test_login_demo(page):" in text

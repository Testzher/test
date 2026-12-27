from pathlib import Path

from ui.case_parser import parse_case_markdown, discover_cases


SAMPLE = """# 后台登录

id: login_demo
base_url: ${BASE_URL}

## 场景说明

打开登录页并登录。

## 步骤

1. 在用户名输入框输入 admin
2. 在密码输入框输入 123456
3. 点击登录按钮
4. 断言：页面应出现欢迎文案
"""


def test_parse_case_markdown_extracts_fields(tmp_path: Path):
    path = tmp_path / "login_demo.md"
    path.write_text(SAMPLE, encoding="utf-8")
    case = parse_case_markdown(path)
    assert case.id == "login_demo"
    assert case.name == "后台登录"
    assert case.base_url == "${BASE_URL}"
    assert "打开登录页" in case.description
    assert case.steps == [
        "在用户名输入框输入 admin",
        "在密码输入框输入 123456",
        "点击登录按钮",
        "断言：页面应出现欢迎文案",
    ]
    assert case.source_path == path


def test_discover_cases_finds_md(tmp_path: Path):
    (tmp_path / "a.md").write_text("# A\n\n## 步骤\n\n1. 点击确定\n", encoding="utf-8")
    (tmp_path / "skip.txt").write_text("x", encoding="utf-8")
    cases = discover_cases(tmp_path)
    assert len(cases) == 1
    assert cases[0].name == "A"
    assert cases[0].steps == ["点击确定"]

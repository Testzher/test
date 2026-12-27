### 任务 4：LLM 改写为 ui-aitest Markdown

**文件：**
- 创建：`src/execution/case_to_ui_md.py`
- 测试：`tests/test_case_to_ui_md.py`

- [ ] **步骤 1：编写失败的测试（不依赖真实 LLM）**

```python
# tests/test_case_to_ui_md.py
from pathlib import Path
from src.execution.functional_case_parse import FunctionalCase
from src.execution.case_to_ui_md import (
    build_rewrite_prompt,
    safe_case_filename,
    write_ui_case_file,
    parse_llm_ui_markdown,
)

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
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_case_to_ui_md.py -v`  
预期：FAIL

- [ ] **步骤 3：实现改写模块**

要点：

- `REWRITE_SYSTEM_PROMPT`：输出严格符合 ui-aitest schema；步骤自然语言；预期改写为 `断言：`；禁止 Playwright API
- `build_rewrite_prompt(case)`：填入字段
- `rewrite_one_case(case, chat_fn) -> str`：调用 `chat_fn(prompt, system)` 后 `parse_llm_ui_markdown`
- `rewrite_all_cases(cases, out_dir, chat_fn) -> dict`：返回 `{total, ok, failed, files: [...], errors: [...]}`；单条失败继续
- `chat_fn` 默认用 `LLMAdapter`（从 `load_settings` + env 取 key/url/model），测试可注入 mock

- [ ] **步骤 4：pytest 通过**

运行：`python -m pytest tests/test_case_to_ui_md.py -v`  
预期：PASS

---


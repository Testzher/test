# Sync 代码兼容加固 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 规范化剥除 `await`，校验拒绝仍不兼容的代码，并在 planner prompt 中约束 sync 输出。

**架构：** 在 `code_executor` 增加 `normalize_playwright_code`；`validate_playwright_code` 先 normalize 再 AST 检查（禁止残留 Await、未允许 Name）；`execute` 走同一路径；`planner._SYSTEM` 补充 sync 规则。

**技术栈：** Python 3.10+、ast、pytest、现有 ui-aitest

---

## 文件

| 文件 | 职责 |
|------|------|
| `ui/code_executor.py` | normalize + 加强 validate |
| `tests/test_code_executor.py` | 兼容性单元测试 |
| `ui/planner.py` | sync 约束 prompt |
| `README.md` | 简述生成代码须为 sync |

---

### 任务 1：规范化剥除 await（TDD）

**文件：**
- 修改：`ui/code_executor.py`
- 测试：`tests/test_code_executor.py`

- [ ] **步骤 1：编写失败的测试**

```python
def test_normalize_strips_await():
    from ui.code_executor import normalize_playwright_code
    assert normalize_playwright_code('await page.click("x")') == 'page.click("x")'


def test_validate_strips_await_and_passes():
    cleaned = validate_playwright_code('await page.get_by_role("button", name="登录").click()')
    assert "await" not in cleaned
    assert "page.get_by_role" in cleaned
```

- [ ] **步骤 2：运行测试验证失败**

```powershell
cd e:\0420\ui-aitest
.\.venv\Scripts\python.exe -m pytest tests/test_code_executor.py::test_normalize_strips_await tests/test_code_executor.py::test_validate_strips_await_and_passes -v
```

预期：FAIL（`normalize_playwright_code` 不存在或 validate 未剥 await）

- [ ] **步骤 3：实现 normalize + validate 调用 normalize**

```python
def normalize_playwright_code(code: str) -> str:
    cleaned = strip_code_fence(code)
    return re.sub(r"\bawait\s+", "", cleaned).strip()
```

在 `validate_playwright_code` 开头用 `normalize_playwright_code` 替代仅 `strip_code_fence`。

- [ ] **步骤 4：运行测试验证通过**

同上 pytest 命令，预期 PASS。

---

### 任务 2：拒绝未允许名字与残留 await

**文件：**
- 修改：`ui/code_executor.py`
- 测试：`tests/test_code_executor.py`

- [ ] **步骤 1：编写失败的测试**

```python
def test_validate_rejects_re_compile():
    with pytest.raises(ValueError, match="name not allowed"):
        validate_playwright_code(
            'page.get_by_text(re.compile(r"添加")).first.wait_for(state="visible")'
        )


def test_validate_allows_true_false_none():
    validate_playwright_code(
        'page.get_by_placeholder("请输入密码", exact=True)'
    )
```

- [ ] **步骤 2：运行测试验证失败**

预期：`test_validate_rejects_re_compile` FAIL（当前未拒绝 `re`）

- [ ] **步骤 3：实现 Name 白名单**

```python
_ALLOWED_NAMES = frozenset({"page", "expect", "True", "False", "None"})
# Load 的 Name 必须在白名单；另 walk 若仍有 ast.Await 则 raise
```

- [ ] **步骤 4：运行全部 code_executor 测试**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_code_executor.py -v
```

预期：全部 PASS。

---

### 任务 3：Planner prompt 约束

**文件：**
- 修改：`ui/planner.py`
- 测试：若有 `tests/test_planner.py` 仅确认无回归；prompt 断言可选

- [ ] **步骤 1：在 `_SYSTEM` 增加规则**

- 必须使用 Playwright **sync_api** 风格
- **禁止** `await`
- **禁止** JS 正则 `/.../` 与 `re.compile`；文案匹配用普通字符串

- [ ] **步骤 2：更新 README 一句说明**

generate 模式生成的代码须为 sync，执行器会剥 await 并拒绝非法名字。

- [ ] **步骤 3：跑相关单元测试**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_code_executor.py tests/test_planner.py -v
```

---

### 任务 4：验证完成

- [ ] 确认规格条目均已覆盖
- [ ] 不主动 git commit（除非用户要求）

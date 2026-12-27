# ui-aitest 单步 Playwright 代码生成闭环 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 将 `ui-aitest` 从 Action JSON 解释执行改为「逐步 DOM → LLM 单步 Playwright 代码 → 立即执行 → 拼装 `generated/<case_id>.py` → regress 无 LLM 重放」闭环，并输出完整逐步日志与 2s 步进等待。

**架构：** `RUN_MODE=generate|regress`。generate：`runner` 逐步 `snapshot` → `planner`（JSON `{"code"}`）→ `code_executor`（白名单 + 受限 exec，exec 前等待）→ 收集成功代码 → `script_assembler` 全绿后写盘。regress：runner 加载并调用生成脚本中的测试函数。规划与执行仍分离，但 LLM 产出从 Action 改为代码片段。

**技术栈：** Python 3.10+、pytest、pytest-html、playwright、httpx、python-dotenv、`ast` 校验；单元测试 mock LLM，无 Key 时 generate 集成 skip。

**规格：** `docs/superpowers/specs/2026-08-06-ui-aitest-codegen-pipeline-design.md`

**说明：** 若用户未要求提交，跳过各任务的 Commit 步骤。

---

## 文件结构

| 文件 | 职责 |
|---|---|
| `ui-aitest/config.py` | 新增 `RUN_MODE`、`STEP_WAIT_MS`、`CODE_RETRY`、`GENERATED_DIR` |
| `ui-aitest/.env.example` | 补充上述变量示例 |
| `ui-aitest/ui/code_executor.py` | **新建**：剥离围栏、AST 白名单、`exec`、步进等待 |
| `ui-aitest/ui/script_assembler.py` | **新建**：拼装并写入 `generated/<case_id>.py` |
| `ui-aitest/ui/planner.py` | 改为返回 `str` 代码；system/user prompt 面向 Playwright |
| `ui-aitest/ui/runner.py` | generate/regress 分支；详细日志；重试；全绿写盘 |
| `ui-aitest/ui/snapshot.py` | 保持/微调可交互 DOM（无需大改即可先用现有） |
| `ui-aitest/tests/test_code_executor.py` | **新建**：校验拒绝危险代码、允许合法、等待被调用 |
| `ui-aitest/tests/test_script_assembler.py` | **新建**：拼装内容与路径 |
| `ui-aitest/tests/test_planner.py` | 改为断言返回 code 字符串 |
| `ui-aitest/tests/test_runner_modes.py` | **新建**：mock 规划/执行，测 generate 写盘与 regress 缺文件失败 |
| `ui-aitest/tests/test_ui_cases.py` | skip 条件：generate 需 Key；regress 需生成文件或仍走 runner |
| `ui-aitest/generated/.gitkeep` | 目录占位 |
| `ui-aitest/README.md` | 双模式说明 |
| `ui-aitest/ui/actions.py` | 保留文件但 runner 不再调用（旧单测可保留或标记，不阻塞主路径） |

---

### 任务 1：配置项

**文件：**
- 修改：`ui-aitest/config.py`
- 修改：`ui-aitest/.env.example`

- [ ] **步骤 1：在 `config.py` 追加配置**

在现有常量后增加：

```python
GENERATED_DIR = ROOT_DIR / "generated"
RUN_MODE = os.getenv("RUN_MODE", "generate").strip().lower()
STEP_WAIT_MS = int(os.getenv("STEP_WAIT_MS", "2000"))
CODE_RETRY = int(os.getenv("CODE_RETRY", "1"))
```

若 `RUN_MODE` 不在 `{"generate", "regress"}`，启动时不要硬崩；在 `runner` 里校验并抛清晰错误即可。

- [ ] **步骤 2：更新 `.env.example`**

追加：

```env
RUN_MODE=generate
STEP_WAIT_MS=2000
CODE_RETRY=1
```

- [ ] **步骤 3：Commit（若用户要求）**

```bash
git add ui-aitest/config.py ui-aitest/.env.example
git commit -m "feat(ui-aitest): add RUN_MODE and step wait config"
```

---

### 任务 2：`code_executor`（TDD）

**文件：**
- 创建：`ui-aitest/ui/code_executor.py`
- 测试：`ui-aitest/tests/test_code_executor.py`

- [ ] **步骤 1：编写失败的测试**

创建 `tests/test_code_executor.py`：

```python
from unittest.mock import MagicMock

import pytest

from ui.code_executor import execute_playwright_code, validate_playwright_code


def test_validate_rejects_import():
    with pytest.raises(ValueError):
        validate_playwright_code("import os\npage.click('x')")


def test_validate_rejects_open():
    with pytest.raises(ValueError):
        validate_playwright_code("open('x','w')")


def test_validate_allows_page_click():
    validate_playwright_code("page.get_by_role('button', name='登录').click()")


def test_execute_waits_then_runs():
    page = MagicMock()
    execute_playwright_code(page, "page.evaluate('1')", wait_ms=2000)
    page.wait_for_timeout.assert_called_with(2000)
```

- [ ] **步骤 2：运行确认失败**

```powershell
cd e:\0420\ui-aitest
.\.venv\Scripts\python.exe -m pytest tests/test_code_executor.py -v
```

预期：FAIL（模块不存在）

- [ ] **步骤 3：实现最少代码**

创建 `ui/code_executor.py`：

```python
from __future__ import annotations

import ast
import re
from typing import Any

_FENCE_RE = re.compile(r"^```(?:python)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)

# 允许的名称根
_ALLOWED_ROOTS = frozenset({"page", "expect"})

# Attribute 调用允许的方法名（可按需扩展）
_ALLOWED_METHODS = frozenset({
    "click", "fill", "press", "type", "check", "uncheck", "select_option",
    "hover", "focus", "blur", "clear", "wait_for", "wait_for_timeout",
    "goto", "reload", "get_by_role", "get_by_text", "get_by_label",
    "get_by_placeholder", "get_by_test_id", "get_by_alt_text", "get_by_title",
    "locator", "first", "nth", "filter", "or_", "and_",
    "evaluate", "inner_text", "text_content", "is_visible", "count",
    "to_be_visible", "to_contain_text", "to_have_url", "to_have_text",
    "to_have_value", "not_to_be_visible",
})


def strip_code_fence(code: str) -> str:
    s = code.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:python)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```$", "", s)
    return s.strip()


def validate_playwright_code(code: str) -> str:
    cleaned = strip_code_fence(code)
    if not cleaned:
        raise ValueError("empty code")
    try:
        tree = ast.parse(cleaned)
    except SyntaxError as exc:
        raise ValueError(f"syntax error: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ValueError("import not allowed")
        if isinstance(node, ast.Call):
            # 禁止裸调用 open/exec/eval/...
            if isinstance(node.func, ast.Name) and node.func.id not in _ALLOWED_ROOTS:
                # expect(...) 允许；其他 Name 调用禁止
                if node.func.id != "expect":
                    raise ValueError(f"call not allowed: {node.func.id}")
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id in {"__import__", "eval", "exec", "open", "compile", "input"}:
                raise ValueError(f"name not allowed: {node.id}")
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            if node.attr.startswith("__"):
                raise ValueError(f"dunder not allowed: {node.attr}")
            # 方法名白名单：仅当是 Call 的 func 时检查更严；属性读取放行常见链
            # 简化：若 attr 看起来像危险 API 则拒
            if node.attr in {"system", "popen", "remove", "unlink"}:
                raise ValueError(f"attr not allowed: {node.attr}")

    # 确保至少引用 page 或 expect
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    if not (names & _ALLOWED_ROOTS):
        raise ValueError("code must use page or expect")
    return cleaned


def execute_playwright_code(page: Any, code: str, wait_ms: int = 2000) -> str:
    cleaned = validate_playwright_code(code)
    page.wait_for_timeout(int(wait_ms))
    try:
        from playwright.sync_api import expect
    except Exception:  # noqa: BLE001
        expect = None  # type: ignore
    globals_dict = {"__builtins__": {}, "page": page, "expect": expect}
    exec(cleaned, globals_dict, {})  # noqa: S102
    return cleaned
```

实现时注意：`expect` 的链式断言方法可按测试需要微调白名单；核心是拒绝 `import`/`open`/`eval`。

- [ ] **步骤 4：运行测试确认通过**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_code_executor.py -v
```

预期：PASS

- [ ] **步骤 5：Commit（若用户要求）**

```bash
git add ui-aitest/ui/code_executor.py ui-aitest/tests/test_code_executor.py
git commit -m "feat(ui-aitest): add safe Playwright code executor"
```

---

### 任务 3：`script_assembler`（TDD）

**文件：**
- 创建：`ui-aitest/ui/script_assembler.py`
- 测试：`ui-aitest/tests/test_script_assembler.py`
- 创建：`ui-aitest/generated/.gitkeep`

- [ ] **步骤 1：编写失败的测试**

```python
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
    assert "def test_login_demo(page):" in text
```

- [ ] **步骤 2：运行确认失败**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_script_assembler.py -v
```

- [ ] **步骤 3：实现**

创建 `ui/script_assembler.py`：

```python
from __future__ import annotations

from pathlib import Path

from config import GENERATED_DIR


def _safe_func_name(case_id: str) -> str:
    name = "".join(c if c.isalnum() or c == "_" else "_" for c in case_id)
    if not name or name[0].isdigit():
        name = f"case_{name}"
    return f"test_{name}"


def assemble_script(
    *,
    case_id: str,
    base_url: str,
    steps_nl: list[str],
    step_codes: list[str],
    wait_ms: int,
) -> str:
    if len(steps_nl) != len(step_codes):
        raise ValueError("steps_nl and step_codes length mismatch")
    fn = _safe_func_name(case_id)
    lines = [
        "# auto-generated — do not edit by hand unless for hotfix",
        f"def {fn}(page):",
        f'    page.goto({base_url!r})',
    ]
    for i, (nl, code) in enumerate(zip(steps_nl, step_codes), start=1):
        lines.append(f"    page.wait_for_timeout({int(wait_ms)})")
        lines.append(f"    # step {i}: {nl}")
        for code_line in code.strip().splitlines():
            lines.append(f"    {code_line}")
    lines.append("")
    return "\n".join(lines)


def write_generated_script(
    *,
    case_id: str,
    base_url: str,
    steps_nl: list[str],
    step_codes: list[str],
    wait_ms: int,
    dest_dir: Path | None = None,
) -> Path:
    root = dest_dir or GENERATED_DIR
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{case_id}.py"
    path.write_text(
        assemble_script(
            case_id=case_id,
            base_url=base_url,
            steps_nl=steps_nl,
            step_codes=step_codes,
            wait_ms=wait_ms,
        ),
        encoding="utf-8",
    )
    return path
```

创建 `generated/.gitkeep`（空文件）。

- [ ] **步骤 4：运行测试通过**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_script_assembler.py -v
```

- [ ] **步骤 5：Commit（若用户要求）**

---

### 任务 4：改造 `planner` 输出代码（TDD）

**文件：**
- 修改：`ui-aitest/ui/planner.py`
- 修改：`ui-aitest/tests/test_planner.py`

- [ ] **步骤 1：改写测试为代码输出**

替换 `tests/test_planner.py`：

```python
from unittest.mock import patch

from ui.planner import plan_step_code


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
```

- [ ] **步骤 2：运行确认失败**（旧 `plan_step` / 新函数缺失）

- [ ] **步骤 3：重写 `planner.py`**

```python
from __future__ import annotations

import json

from config import LLM_RETRY
from ui.llm_client import chat_json

_SYSTEM = """你是 Playwright 单步代码生成器。根据自然语言步骤与页面可交互 DOM 快照，输出一个 JSON 对象。
只输出 JSON，不要 markdown。格式：{"code":"<单步 Python 代码>"}
规则：
- code 只能使用已注入变量 page 与 expect（必要时）
- 单步完成当前自然语言意图；不要写多步流程，不要 page.goto 除非步骤明确要求打开 URL
- 优先使用 snapshot.elements 中的 selector / placeholder / text / role
- 禁止 import、文件、网络、子进程、eval
- 点击按钮优先 page.get_by_role("button", name=...)
- 断言可见文案用 expect(page.get_by_text(...)).to_be_visible() 或 page.get_by_text(...).first.wait_for(state="visible")
"""


def plan_step_code(
    step: str,
    snapshot: dict,
    description: str = "",
    previous_error: str | None = None,
    previous_code: str | None = None,
) -> str:
    payload = {
        "description": (description or "")[:500],
        "step": step,
        "snapshot": snapshot,
    }
    if previous_error:
        payload["previous_error"] = previous_error
        payload["previous_code"] = previous_code or ""
    user = json.dumps(payload, ensure_ascii=False)
    last_error: Exception | None = None
    attempts = 1 + max(0, int(LLM_RETRY))
    for _ in range(attempts):
        try:
            raw = chat_json(_SYSTEM, user)
            data = json.loads(raw)
            if isinstance(data, dict) and "code" in data:
                code = data["code"]
            elif isinstance(data, dict) and "python" in data:
                code = data["python"]
            else:
                raise ValueError("LLM JSON missing code")
            if not isinstance(code, str) or not code.strip():
                raise ValueError("empty code from LLM")
            return code.strip()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
    raise RuntimeError(f"plan_step_code failed after retries: {last_error}")
```

删除或保留旧 `plan_step`：本任务直接替换为 `plan_step_code`，runner 不再引用 Action。

- [ ] **步骤 4：pytest `tests/test_planner.py` 通过**

---

### 任务 5：重写 `runner`（TDD + 集成入口）

**文件：**
- 修改：`ui-aitest/ui/runner.py`
- 创建：`ui-aitest/tests/test_runner_modes.py`
- 修改：`ui-aitest/tests/test_ui_cases.py`

- [ ] **步骤 1：编写 runner 模式单元测试**

`tests/test_runner_modes.py`：

```python
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from ui.case_parser import UiCase
from ui.runner import run_ui_case


def _case(tmp_path: Path) -> UiCase:
    return UiCase(
        id="demo",
        name="demo",
        description="desc",
        steps=["点击登录"],
        base_url=None,
        source_path=tmp_path / "demo.md",
    )


@patch("ui.runner.RUN_MODE", "generate")
@patch("ui.runner.write_generated_script")
@patch("ui.runner.execute_playwright_code")
@patch("ui.runner.plan_step_code")
@patch("ui.runner.collect_snapshot")
def test_generate_writes_script_on_success(
    mock_snap, mock_plan, mock_exec, mock_write, tmp_path, monkeypatch
):
    monkeypatch.setattr("ui.runner.GENERATED_DIR", tmp_path)
    mock_snap.return_value = {"elements": []}
    mock_plan.return_value = "page.get_by_role('button', name='登录').click()"
    mock_exec.side_effect = lambda page, code, wait_ms=2000: code
    page = MagicMock()
    case = _case(tmp_path)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    run_ui_case(page, case, run_dir)
    assert mock_write.called
    assert mock_plan.called


@patch("ui.runner.RUN_MODE", "regress")
def test_regress_missing_script_raises(tmp_path, monkeypatch):
    monkeypatch.setattr("ui.runner.GENERATED_DIR", tmp_path)
    page = MagicMock()
    case = _case(tmp_path)
    with pytest.raises(FileNotFoundError):
        run_ui_case(page, case, tmp_path / "run")
```

- [ ] **步骤 2：运行确认失败**

- [ ] **步骤 3：实现 `runner.py`**

要点实现（完整逻辑写入文件）：

```python
# 伪结构 — 实现时写成完整可运行模块
def run_ui_case(page, case, run_dir):
    if RUN_MODE == "regress":
        return _run_regress(page, case, run_dir)
    if RUN_MODE != "generate":
        raise ValueError(f"unsupported RUN_MODE={RUN_MODE!r}")
    return _run_generate(page, case, run_dir)

def _run_generate(...):
    # goto base
    # collected_codes = []
    # for idx, step in enumerate(steps):
    #   last_err = None; last_code = None
    #   for attempt in range(1 + CODE_RETRY):
    #     snapshot = collect_snapshot(page)
    #     user_payload / prompt 用于日志
    #     logger.info 打印 prompt、DOM、...
    #     code = plan_step_code(..., previous_error=last_err, previous_code=last_code)
    #     logger.info 打印 code
    #     try:
    #       cleaned = execute_playwright_code(page, code, wait_ms=STEP_WAIT_MS)
    #       logger.info 执行成功
    #       collected_codes.append(cleaned)
    #       append jsonl
    #       break
    #     except Exception as exc:
    #       last_err = str(exc); last_code = code
    #       screenshot; log; if last attempt: raise
    # write_generated_script(...)  # 仅全绿到达此处

def _run_regress(...):
    path = GENERATED_DIR / f"{case.id}.py"
    if not path.exists():
        raise FileNotFoundError(f"missing {path}; run RUN_MODE=generate first")
    # importlib 加载模块，找 test_* 函数并调用 test_fn(page)
```

日志必须包含：

- 用户提示词（完整 user JSON 或等价字符串）
- DOM（`json.dumps(snapshot, ensure_ascii=False)`，可截断过长 body_text 已在 snapshot 内）
- 生成的单步代码
- 执行开始/成功/失败与 attempt 编号

- [ ] **步骤 4：调整 `test_ui_cases.py` skip 条件**

```python
from config import CASES_DIR, LLM_API_KEY, RUN_MODE, GENERATED_DIR

def _skip_reason() -> str | None:
    if not CASES:
        return "no cases"
    if RUN_MODE == "generate" and not LLM_API_KEY:
        return "LLM_API_KEY not set"
    if RUN_MODE == "regress":
        # 允许 parametrize 后单个 case 缺文件时在 runner 内 fail
        return None
    if RUN_MODE not in {"generate", "regress"}:
        return f"bad RUN_MODE={RUN_MODE}"
    return None

reason = _skip_reason()
skip = pytest.mark.skipif(reason is not None, reason=reason or "")
```

- [ ] **步骤 5：单元测试通过**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_code_executor.py tests/test_script_assembler.py tests/test_planner.py tests/test_runner_modes.py -v
```

预期：PASS（`test_actions_schema.py` 可仍绿，与主路径无关）

---

### 任务 6：文档与手工验收

**文件：**
- 修改：`ui-aitest/README.md`
- 可选：用户本地 `.env` 增加 `RUN_MODE=generate`（勿提交密钥）

- [ ] **步骤 1：更新 README**

说明：

```text
RUN_MODE=generate  # LLM 闭环生成 + 写 generated/<id>.py
RUN_MODE=regress   # 无 LLM 重放 generated/

pytest tests/test_ui_cases.py -v
```

目录结构增加 `generated/`、`ui/code_executor.py`、`ui/script_assembler.py`。

- [ ] **步骤 2：generate 手工跑**

确保 `.env` 有 Key，`RUN_MODE=generate`，然后：

```powershell
cd e:\0420\ui-aitest
.\.venv\Scripts\python.exe -m pytest tests/test_ui_cases.py -v -s
```

预期：

- 控制台与 `logs/ui-test.log` 可见每步 prompt / DOM / code / 执行信息
- 出现 `generated/login_demo.py`
- 用例通过

- [ ] **步骤 3：regress 手工跑**

`.env` 设 `RUN_MODE=regress`，再跑同一命令；预期无 LLM 调用且通过。

- [ ] **步骤 4：Commit（若用户要求）**

---

## 规格覆盖自检

| 规格需求 | 任务 |
|---|---|
| generate 逐步 DOM→代码→exec | 任务 4–5 |
| 2s 等待 | 任务 1–2、5（executor + 拼装） |
| 日志四类信息 | 任务 5 |
| `generated/<case_id>.py` 覆盖写 | 任务 3、5 |
| regress 无 LLM | 任务 5 |
| 失败带错重试 CODE_RETRY | 任务 5 |
| 失败不覆盖旧脚本 | 任务 5（仅成功路径调用 write） |
| RUN_MODE 环境变量 | 任务 1 |
| 代码白名单安全 | 任务 2 |
| README / .env.example | 任务 1、6 |

## 类型/命名一致性

- 规划函数名：`plan_step_code` → 返回 `str`
- 执行：`execute_playwright_code(page, code, wait_ms=...)` → 返回清洗后 code
- 写盘：`write_generated_script(...)` → `Path`
- 模式常量：`RUN_MODE` ∈ `{generate, regress}`
- 生成函数名：`test_<sanitized_case_id>`

---

## 执行交接

计划已保存到 `docs/superpowers/plans/2026-08-06-ui-aitest-codegen-pipeline.md`。

**两种执行方式：**

1. **子代理驱动（推荐）** — 每任务新子代理 + 任务间审查  
2. **内联执行** — 当前会话用 executing-plans 批量执行并设检查点  

选哪种方式？

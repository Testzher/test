# Web 一键执行功能用例（对接 ui-aitest）实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 在功能用例生成器 Web 页支持：生成后可填 BASE_URL → 一键将本次全部用例经 LLM 改写为 ui-aitest Markdown → 子进程执行 pytest → 展示摘要并打开 HTML 报告。

**架构：** 生成时落盘内部 Markdown 并返回 `run_id`；执行时后台线程跑流水线（解析 → LLM 改写 → 写入 `ui-aitest/cases/_generated/<job_id>/` → 子进程 pytest）；Web 轮询 job 状态。ui-aitest 仅增加 `CASES_DIR` 环境变量覆盖。

**技术栈：** Python、FastAPI、pytest、Playwright（ui-aitest）、现有 `LLMAdapter`、ThreadPoolExecutor / 后台线程

**规格：** `docs/superpowers/specs/2026-08-08-auto-execute-ui-cases-design.md`

---

## 文件结构

| 文件 | 职责 |
|------|------|
| `src/execution/__init__.py` | 包导出 |
| `src/execution/functional_case_parse.py` | 从功能用例 Markdown 解析出结构化用例列表 |
| `src/execution/case_to_ui_md.py` | LLM 改写为 ui-aitest md + 写文件 |
| `src/execution/job_store.py` | 内存 job 状态机 |
| `src/execution/ui_aitest_runner.py` | 构造环境变量并子进程调用 pytest |
| `src/execution/pipeline.py` | 编排：改写 → 执行 → 更新 job |
| `src/execution/run_registry.py` | `run_id` 目录：保存/读取本次功能用例 Markdown |
| `src/utils/artifact_layout.py` | 增加 `functional_cases_runs_dir` |
| `src/api/main.py` | 生成响应带 `X-Run-Id`；执行/轮询/报告路由 |
| `static/web/index.html` | BASE_URL、执行按钮、轮询、报告链接 |
| `config/settings.yaml`、`config/settings.example.yaml` | `ui_aitest` 配置段 |
| `.env.example` | `UI_AITEST_ROOT` |
| `tests/test_functional_case_parse.py` | 解析单测 |
| `tests/test_case_to_ui_md.py` | 改写组装/文件名/mock LLM 单测 |
| `tests/test_job_store.py` | job 状态单测 |
| `tests/test_ui_aitest_runner.py` | 子进程参数构造单测（mock Popen） |
| `tests/test_run_registry.py` | run 落盘单测 |
| `e:\0420\ui-aitest\config.py` | `CASES_DIR` 支持环境变量 |
| `e:\0420\ui-aitest\tests\test_config_cases_dir.py` | CASES_DIR 覆盖单测 |
| `e:\0420\ui-aitest\README.md` | 补充 CASES_DIR / 联调说明 |
| `README.md`（生成器） | 补充 Web 执行说明 |

---

### 任务 1：ui-aitest 支持 `CASES_DIR` 环境变量

**文件：**
- 修改：`e:\0420\ui-aitest\config.py`
- 创建：`e:\0420\ui-aitest\tests\test_config_cases_dir.py`
- 修改：`e:\0420\ui-aitest\README.md`

- [ ] **步骤 1：编写失败的测试**

```python
# e:\0420\ui-aitest\tests\test_config_cases_dir.py
from __future__ import annotations

import importlib
import os
from pathlib import Path


def test_cases_dir_env_override(tmp_path, monkeypatch):
    custom = tmp_path / "only_me"
    custom.mkdir()
    monkeypatch.setenv("CASES_DIR", str(custom))
    import config as cfg
    importlib.reload(cfg)
    assert Path(cfg.CASES_DIR).resolve() == custom.resolve()
    monkeypatch.delenv("CASES_DIR", raising=False)
    importlib.reload(cfg)
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd /d e:\0420\ui-aitest && python -m pytest tests/test_config_cases_dir.py -v`  
预期：FAIL（`CASES_DIR` 仍为固定 `cases`）

- [ ] **步骤 3：编写最少实现**

在 `config.py` 将：

```python
CASES_DIR = ROOT_DIR / "cases"
```

改为：

```python
_cases_env = os.getenv("CASES_DIR", "").strip()
CASES_DIR = Path(_cases_env) if _cases_env else (ROOT_DIR / "cases")
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_config_cases_dir.py -v`  
预期：PASS

- [ ] **步骤 5：README 补充**

在 `ui-aitest/README.md` 配置表增加：`CASES_DIR`（可选，绝对路径；用于只跑生成目录）。说明联调时由生成器子进程注入。

- [ ] **步骤 6：Commit**（仅当用户要求时）

```bash
git add config.py tests/test_config_cases_dir.py README.md
git commit -m "feat: allow CASES_DIR env override for generated case isolation"
```

---

### 任务 2：run 产物登记（生成后可执行）

**文件：**
- 修改：`src/utils/artifact_layout.py`
- 创建：`src/execution/__init__.py`
- 创建：`src/execution/run_registry.py`
- 测试：`tests/test_run_registry.py`

- [ ] **步骤 1：编写失败的测试**

```python
# tests/test_run_registry.py
from pathlib import Path
from src.execution.run_registry import save_run, load_run_markdown, runs_dir


def test_save_and_load_run(tmp_path, monkeypatch):
    monkeypatch.setenv("FUNCTIONAL_CASES_ROOT_FOR_TEST", str(tmp_path))
    # 若实现用 project_root 参数则直接传入 tmp_path
    run_id = save_run(
        project_root=tmp_path,
        markdown="# x\n##### 用例ID：登录_01\n##### 操作步骤：\n1. 打开\n##### 预期结果：\n1. 成功\n",
        xmind_path=str(tmp_path / "a.xmind"),
        source_name="注册模块需求.md",
    )
    assert run_id
    md_path = load_run_markdown(tmp_path, run_id)
    assert md_path.is_file()
    assert "登录_01" in md_path.read_text(encoding="utf-8")
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd "e:\0420\functional-case-generator copy" && python -m pytest tests/test_run_registry.py -v`  
预期：FAIL（模块不存在）

- [ ] **步骤 3：实现 `artifact_layout` + `run_registry`**

`artifact_layout.py` 新增：

```python
def functional_cases_runs_dir(project_root: Path, settings=None) -> Path:
    sub = (_fc_cfg(settings).get("runs_subdir") or "runs")
    return functional_cases_root(project_root, settings) / str(sub).strip()
```

`run_registry.py` 实现要点：

```python
@dataclass
class RunMeta:
    run_id: str
    markdown_path: str
    xmind_path: str
    source_name: str
    created_at: str

def save_run(project_root: Path, markdown: str, xmind_path: str, source_name: str = "") -> str:
    # run_id = YYYYMMDD_HHMMSS_<8hex>
    # 目录：runs/<run_id>/functional_cases.md + meta.json
    ...

def load_run_markdown(project_root: Path, run_id: str) -> Path:
    # 校验 run_id 仅含 [A-Za-z0-9_-]，防路径穿越
    ...
```

- [ ] **步骤 4：pytest 通过**

运行：`python -m pytest tests/test_run_registry.py -v`  
预期：PASS

- [ ] **步骤 5：Commit**（仅当用户要求时）

```bash
git add src/utils/artifact_layout.py src/execution tests/test_run_registry.py
git commit -m "feat: persist generated functional markdown under run_id"
```

---

### 任务 3：解析功能用例 Markdown

**文件：**
- 创建：`src/execution/functional_case_parse.py`
- 测试：`tests/test_functional_case_parse.py`

- [ ] **步骤 1：编写失败的测试**

```python
# tests/test_functional_case_parse.py
from src.execution.functional_case_parse import parse_functional_cases

SAMPLE = """
## 3.1 注册
### 手机号
#### 正向
##### 用例ID：注册_合法手机号_01
##### 优先级：P0
##### 功能点：3.1 注册
##### 归类节点：手机号
##### 测试点：正向
##### 用例依赖：无
##### 操作步骤：
1. 打开注册页
2. 输入手机号 13800138000
##### 预期结果：
1. 提示注册成功
2. 跳转首页
"""

def test_parse_one_case():
    cases = parse_functional_cases(SAMPLE)
    assert len(cases) == 1
    c = cases[0]
    assert c.case_id == "注册_合法手机号_01"
    assert c.priority == "P0"
    assert c.steps == ["打开注册页", "输入手机号 13800138000"]
    assert c.expected == ["提示注册成功", "跳转首页"]
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_functional_case_parse.py -v`  
预期：FAIL

- [ ] **步骤 3：实现解析器**

```python
@dataclass
class FunctionalCase:
    case_id: str
    title: str          # 默认 = case_id
    priority: str
    feature: str
    preconditions: str  # 用例依赖或前置条件
    steps: list[str]
    expected: list[str]

def parse_functional_cases(md: str) -> list[FunctionalCase]:
    # 按「##### 用例ID」或「##### 用例编号」切块
    # 块内匹配 ##### 优先级/功能点/操作步骤/预期结果
    # 步骤与预期：剥掉「1.」「-」前缀
    ...
```

- [ ] **步骤 4：pytest 通过**

运行：`python -m pytest tests/test_functional_case_parse.py -v`  
预期：PASS

---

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

### 任务 5：job_store + ui_aitest_runner

**文件：**
- 创建：`src/execution/job_store.py`
- 创建：`src/execution/ui_aitest_runner.py`
- 测试：`tests/test_job_store.py`、`tests/test_ui_aitest_runner.py`

- [ ] **步骤 1：job_store 失败测试 + 实现**

```python
# tests/test_job_store.py
from src.execution.job_store import JobStore

def test_job_lifecycle():
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://example.com")
    assert store.get(jid)["status"] == "pending"
    store.update(jid, status="rewriting")
    assert store.get(jid)["status"] == "rewriting"
    store.update(jid, status="done", execution={"passed": 1, "failed": 0, "exit_code": 0})
    assert store.get(jid)["execution"]["passed"] == 1
```

`JobStore`：进程内 `dict` + `threading.Lock`；字段对齐规格 JSON（`status/message/rewrite/execution/report_url`）。

- [ ] **步骤 2：runner 失败测试 + 实现**

```python
# tests/test_ui_aitest_runner.py
from pathlib import Path
from src.execution.ui_aitest_runner import build_pytest_command, build_subprocess_env

def test_build_pytest_command(tmp_path):
    root = tmp_path
    cases = tmp_path / "cases" / "_generated" / "j1"
    report = tmp_path / "reports" / "j1" / "report.html"
    cmd = build_pytest_command(
        ui_aitest_root=root,
        python_exe="python",
        report_html=report,
    )
    assert cmd[0] == "python"
    assert "tests/test_ui_cases.py" in cmd or str(root / "tests" / "test_ui_cases.py") in " ".join(cmd)
    assert any("--html" in x or x.endswith("report.html") for x in cmd)

def test_build_subprocess_env_sets_cases_dir(tmp_path):
    env = build_subprocess_env(
        base_url="http://x.test",
        cases_dir=tmp_path / "c",
        base_env={"PATH": "x"},
    )
    assert env["BASE_URL"] == "http://x.test"
    assert env["CASES_DIR"] == str(tmp_path / "c")
    assert env["RUN_MODE"] == "generate"
```

`run_pytest(...)`：

- 校验 `ui_aitest_root` 存在且含 `tests/test_ui_cases.py`
- `mkdir` 报告目录
- `subprocess.run(cmd, cwd=ui_aitest_root, env=env, timeout=timeout_sec, capture_output=True, text=True)`
- 返回 `{exit_code, stdout_tail, stderr_tail, report_path}`
- 超时抛错由 pipeline 标 `failed`

默认超时从 settings：`ui_aitest.timeout_sec`（默认 `3600`）。

- [ ] **步骤 3：pytest 通过**

运行：`python -m pytest tests/test_job_store.py tests/test_ui_aitest_runner.py -v`  
预期：PASS

---

### 任务 6：执行流水线 pipeline

**文件：**
- 创建：`src/execution/pipeline.py`
- 测试：`tests/test_pipeline.py`

- [ ] **步骤 1：编写失败的测试（全 mock）**

```python
# tests/test_pipeline.py
from pathlib import Path
from src.execution.job_store import JobStore
from src.execution.pipeline import run_execution_job

def test_pipeline_happy_path(tmp_path, monkeypatch):
    runs = tmp_path / "runs" / "r1"
    runs.mkdir(parents=True)
    (runs / "functional_cases.md").write_text(
        "##### 用例ID：A_01\n##### 优先级：P0\n##### 功能点：F\n"
        "##### 用例依赖：无\n##### 操作步骤：\n1. 点\n##### 预期结果：\n1. 好\n",
        encoding="utf-8",
    )
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://demo.local")
    ui_root = tmp_path / "ui-aitest"
    (ui_root / "tests").mkdir(parents=True)
    (ui_root / "tests" / "test_ui_cases.py").write_text("# stub\n", encoding="utf-8")

    def fake_chat(prompt, system_prompt=None):
        return (
            "# A\nid: A_01\nbase_url: ${BASE_URL}\n\n"
            "## 场景说明\ns\n\n## 步骤\n1. 点\n2. 断言：好\n"
        )

    def fake_run_pytest(**kwargs):
        report = kwargs["report_html"]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("<html>ok</html>", encoding="utf-8")
        return {"exit_code": 0, "stdout_tail": "", "stderr_tail": "", "report_path": str(report)}

    run_execution_job(
        store=store,
        job_id=jid,
        project_root=tmp_path,
        ui_aitest_root=ui_root,
        chat_fn=fake_chat,
        run_pytest_fn=fake_run_pytest,
        runs_root=tmp_path / "runs",
    )
    job = store.get(jid)
    assert job["status"] == "done"
    assert job["rewrite"]["ok"] == 1
    assert job["execution"]["exit_code"] == 0
    assert job["report_url"].endswith("/execute-reports/" + jid + "/report.html")
```

- [ ] **步骤 2：实现 `run_execution_job`**

顺序：

1. `status=rewriting`
2. 读 `runs/<run_id>/functional_cases.md`；不存在 → `failed`
3. `parse_functional_cases`；空 → `failed`
4. `rewrite_all_cases` → `ui_root/cases/_generated/<job_id>/`
5. 若 `ok==0` → `failed`，return
6. 解析最终 BASE_URL：入参非空优先；否则读 `ui_root/.env` 中 `BASE_URL`；仍空 → `failed`
7. `status=running`；`run_pytest`（`CASES_DIR`=生成目录，`--html=reports/<job_id>/report.html --self-contained-html`）
8. 解析 passed/failed：优先从 stdout 匹配 pytest summary（如 `X passed` / `Y failed`）；解析不到则 `passed=None` 但 `exit_code` 仍写入
9. `status=done`（即使 exit_code≠0）；`report_url=/execute-reports/{job_id}/report.html`

- [ ] **步骤 3：pytest 通过**

运行：`python -m pytest tests/test_pipeline.py -v`  
预期：PASS

---

### 任务 7：API 接入（生成带 run_id + 执行/轮询/报告）

**文件：**
- 修改：`src/api/main.py`
- 修改：`config/settings.yaml`、`config/settings.example.yaml`
- 修改：`.env.example`

- [ ] **步骤 1：配置段**

在 `settings.yaml` 增加：

```yaml
ui_aitest:
  root: ""   # 可用环境变量 UI_AITEST_ROOT 覆盖；例：E:/0420/ui-aitest
  python_exe: "python"
  timeout_sec: 3600
```

`.env.example` 增加：

```bash
# 一键执行：ui-aitest 仓库根目录（Web 执行用例需要）
# UI_AITEST_ROOT=E:/0420/ui-aitest
```

读取优先级：`os.getenv("UI_AITEST_ROOT")` > `settings.ui_aitest.root`。

- [ ] **步骤 2：生成接口落盘并返回 `X-Run-Id`**

在 `generate_test_cases_api` 成功拿到 `result` 后：

```python
md_body = result.get("test_cases") or ""
run_id = save_run(
    project_root=PROJECT_ROOT,
    markdown=md_body,
    xmind_path=str(out_path),
    source_name=file.filename or "",
)
# Response headers 增加：
# "X-Run-Id": run_id
# "Access-Control-Expose-Headers": "X-Run-Id, Content-Disposition"
```

保持 XMind 二进制 body 不变。

- [ ] **步骤 3：执行相关路由**

```python
# 模块级单例
_JOB_STORE = JobStore()

@app.post("/execute-test-cases/")
async def execute_test_cases(run_id: str = Form(...), base_url: str = Form("")):
    # 校验 run 存在、UI_AITEST_ROOT 有效
    # job_id = store.create(...)
    # background thread: run_execution_job(...)
    # return {"job_id": job_id}

@app.get("/execute-test-cases/{job_id}")
async def get_execute_job(job_id: str):
    job = _JOB_STORE.get(job_id)
    if not job:
        raise HTTPException(404, detail="任务不存在")
    return job

@app.get("/execute-reports/{job_id}/report.html")
async def get_report(job_id: str):
    # 安全校验 job_id 字符集
    # 文件：UI_AITEST_ROOT/reports/<job_id>/report.html
    # FileResponse
```

注意：CORS 已放行；须 `Access-Control-Expose-Headers` 以便前端读 `X-Run-Id`。

- [ ] **步骤 4：手动冒烟（无需浏览器）**

```bash
python -c "from src.api.main import app; print('ok', app.title)"
```

预期：无 ImportError。

---

### 任务 8：Web 页「执行用例」

**文件：**
- 修改：`static/web/index.html`

- [ ] **步骤 1：UI 区块**

在生成表单下方增加（生成成功后启用）：

- 输入：`id="base-url-input"`，placeholder 如「被测地址，可留空则用 ui-aitest/.env」
- 按钮：`id="execute-btn"`，默认 `disabled`
- 状态：`id="exec-status"`
- 链接：`id="report-link"`（默认隐藏）

- [ ] **步骤 2：生成成功后保存 run_id**

```javascript
let lastRunId = null;
// 在 generate fetch 成功后：
lastRunId = response.headers.get("X-Run-Id");
if (lastRunId) {
  executeBtn.disabled = false;
  setExecStatus("已生成，可填写 BASE_URL 后执行用例。run_id=" + lastRunId);
} else {
  setExecStatus("未返回 run_id，请重启服务后再生成。", "error");
}
```

- [ ] **步骤 3：执行与轮询**

```javascript
executeBtn.addEventListener("click", async function () {
  if (!lastRunId) return;
  executeBtn.disabled = true;
  const fd = new FormData();
  fd.append("run_id", lastRunId);
  fd.append("base_url", (baseUrlInput.value || "").trim());
  const start = await fetch("/execute-test-cases/", { method: "POST", body: fd });
  // 解析 job_id
  // 每 2s GET /execute-test-cases/{job_id}
  // rewriting/running 更新文案
  // done/failed：展示 rewrite/execution 摘要；若 report_url 则显示「打开报告」target=_blank
  // finally：executeBtn.disabled = false（failed/done 后允许重试）
});
```

- [ ] **步骤 4：本地打开页签检查**

运行：`python -m src.app --api --port 8000`  
浏览器打开 `http://127.0.0.1:8000/`  
确认：生成区与执行区可见；未生成时执行按钮禁用。

---

### 任务 9：文档与端到端核对

**文件：**
- 修改：`README.md`（生成器）
- 修改：规格状态（可选）`docs/superpowers/specs/2026-08-08-auto-execute-ui-cases-design.md` → 状态改为「已批准并已有实现计划」

- [ ] **步骤 1：README 增加「Web 一键执行」小节**

内容要点：

1. 配置 `UI_AITEST_ROOT` 指向 `ui-aitest`
2. ui-aitest 需已安装依赖、`playwright install`、自身 `.env` 含 LLM 与可选默认 `BASE_URL`
3. Web：生成 →（可选填 BASE_URL）→ 执行 → 打开报告
4. 说明：改写用生成器 LLM；Playwright codegen 用 ui-aitest LLM

- [ ] **步骤 2：跑生成器相关单测**

```bash
cd "e:\0420\functional-case-generator copy"
python -m pytest tests/test_run_registry.py tests/test_functional_case_parse.py tests/test_case_to_ui_md.py tests/test_job_store.py tests/test_ui_aitest_runner.py tests/test_pipeline.py -v
```

预期：全部 PASS

- [ ] **步骤 3：跑 ui-aitest 配置单测**

```bash
cd /d e:\0420\ui-aitest
python -m pytest tests/test_config_cases_dir.py -v
```

预期：PASS

- [ ] **步骤 4：手工 E2E（有 Key + 站点时）**

1. 两端 `.env` 配好 Key；生成器设 `UI_AITEST_ROOT`
2. 上传 `newbee/注册模块需求.md` 生成
3. 填商场前台 URL，点执行
4. 等待 done，打开报告

---

## 规格覆盖自检

| 规格章节 | 对应任务 |
|----------|----------|
| Web 一键执行 | 任务 8 |
| 全部用例 | 任务 6（parse 全部 + rewrite_all） |
| BASE_URL 页面优先 / .env 回退 | 任务 6 步骤 2.6 |
| LLM 二次改写 | 任务 4 |
| 子进程 pytest + CASES_DIR 隔离 | 任务 1、5、6 |
| job 轮询 API | 任务 7 |
| 报告按 job 分目录 | 任务 5/6 `--html=reports/<job_id>/report.html` |
| 不破坏只生成 XMind | 任务 7 仍返回 XMind body |
| 错误处理表 | 任务 6/7 |
| 非目标（勾选/CI/规则回退） | 不实现 |

## 类型/命名一致性

- `run_id`：生成登记 ID  
- `job_id`：单次执行任务 ID  
- 报告 URL 固定：`/execute-reports/{job_id}/report.html`  
- 用例目录：`{UI_AITEST_ROOT}/cases/_generated/{job_id}/`  
- 状态枚举：`pending|rewriting|running|done|failed`

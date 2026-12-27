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


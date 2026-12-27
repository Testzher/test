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


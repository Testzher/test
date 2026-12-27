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


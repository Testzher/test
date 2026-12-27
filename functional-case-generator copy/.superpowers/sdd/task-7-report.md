# 任务 7 报告：API 接入（run_id + 执行/轮询/报告）

**已完成** — 冒烟通过：`ok 功能测试用例生成器`

```powershell
cd "e:\0420\functional-case-generator copy"
python -c "from src.api.main import app; print('ok', app.title)"
```

| 项 | 说明 |
|----|------|
| `config/settings.yaml` + `settings.example.yaml` | 追加 `ui_aitest`（root / python_exe / timeout_sec） |
| `.env.example` | 追加 `UI_AITEST_ROOT` 注释示例 |
| `generate-test-cases` | 成功后 `save_run`；响应头 `X-Run-Id` + `Access-Control-Expose-Headers` |
| `POST /execute-test-cases/` | Form: `run_id`/`base_url`；校验 run + UI root；后台线程 `run_execution_job` |
| `GET /execute-test-cases/{job_id}` | 轮询 job；非法 job_id → 400；不存在 → 404 |
| `GET /execute-reports/{job_id}/report.html` | job_id 字符集校验 + `reports/` 下 FileResponse |

配置优先级：`os.getenv("UI_AITEST_ROOT")` > `settings.ui_aitest.root`。无 git commit。

---

## Important 修复（审查 follow-up）

**冒烟**：`ok 功能测试用例生成器`

| 项 | 修复 |
|----|------|
| `_resolve_ui_aitest_root` | env/settings 均为空串时返回 `None`，`_require_ui_aitest_root` 直接 400，不再 `Path("")`→cwd |
| `generate-test-cases` | `save_run` 包 `try/except`；失败打日志仍返回 XMind；无 `run_id` 时不设 `X-Run-Id` |

改动文件：`src/api/main.py`。无 git commit。

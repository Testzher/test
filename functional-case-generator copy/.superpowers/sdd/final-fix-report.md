# Final Review Important 项修复

1. **失败 job 报告死链**：`JobStore.create` 的 `report_url` 改为空串；pipeline 各无报告 `failed` 路径显式 `report_url=""`；仅 `running`/`done` 写入真实 URL。Web 仅在 `status===done` 且 `report_url` 非空时显示「打开报告」。
2. **改写最小 schema**：新增 `validate_ui_case_markdown`（须含 `# ` 标题、`id:`、`## 步骤`）；`rewrite_one_case` 解析后校验，失败计入 `failed` 且不写盘。
3. **README**：Web 一键执行前置注明 `ui_aitest.python_exe`/默认 `python` 须能导入 ui-aitest 依赖，建议指向其 venv。

**验证**：`tests/test_job_store|pipeline|case_to_ui_md|ui_aitest_runner` 共 24 passed；`from src.api.main import app` → ok。
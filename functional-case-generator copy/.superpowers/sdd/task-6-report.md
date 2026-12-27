# 任务 6 报告：执行流水线 pipeline

**已完成** — 5 passed in 0.58s（happy path + 4 边界 mock）。

```powershell
cd "e:\0420\functional-case-generator copy"
python -m pytest tests/test_pipeline.py -v
```

| 用例 | 断言 |
|------|------|
| `test_pipeline_happy_path` | 改写→pytest→`done`，`exit_code=0` |
| `test_pipeline_rewrite_all_failed` | `chat_fn` 全抛错→`failed`，`run_pytest_fn` 未调用 |
| `test_pipeline_missing_markdown` | 缺 `functional_cases.md`→`failed` |
| `test_pipeline_base_url_from_dotenv` | job `base_url=""`，`.env` 补全→`done`，`env["BASE_URL"]` |
| `test_pipeline_pytest_nonzero_still_done` | `exit_code=1` 仍 `done`，解析 passed/failed |

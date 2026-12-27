# 任务 4 报告：LLM 改写为 ui-aitest Markdown

## 状态

**已完成** — TDD 红→绿，4 项测试全部通过。

## 测试

1. **红**：`ModuleNotFoundError: No module named 'src.execution.case_to_ui_md'`
2. **绿**：`4 passed in 0.64s`

```powershell
cd "e:\0420\functional-case-generator copy"
python -m pytest tests/test_case_to_ui_md.py -v
```

## 疑虑

1. `rewrite_one_case` / `rewrite_all_cases` 未单测，仅通过辅助函数间接覆盖；后续 pipeline 集成时可补 mock chat_fn 用例。
2. LLM 输出格式无 schema 校验，畸形 Markdown 可能写入文件；任务 6 pipeline 可再加后验检查。
3. 按约束跳过 git commit。

## 补充（Important #1）

- 新增 `test_rewrite_all_cases_partial_success`：mock `chat_fn` 首条返回合法 ui md、次条抛 `RuntimeError`。
- 断言 `total=2, ok=1, failed=1`，`errors` 含失败 case_id，成功文件 `登录_01.md` 落盘。
- 断言 `chat_fn` 被调 2 次，prompt 含步骤文本（`点击登录` / `填写手机号`），`system==REWRITE_SYSTEM_PROMPT`。
- 验证：`python -m pytest tests/test_case_to_ui_md.py -v` → **5 passed**。

## 路径

| 文件 | 说明 |
|------|------|
| `src/execution/case_to_ui_md.py` | 改写模块 |
| `tests/test_case_to_ui_md.py` | 单测（mock 友好，不调真实 API） |
| `.superpowers/sdd/task-4-diff.txt` | 变更清单 |
| `.superpowers/sdd/task-4-report.md` | 本报告 |

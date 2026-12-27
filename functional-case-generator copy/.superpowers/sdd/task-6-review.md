# 任务 6 审查报告：执行流水线 pipeline

**审查时间：** 2026-08-08  
**审查方式：** 只读；对照简报、实现报告、diff 清单及实际源码；独立运行 pytest

---

## 结论摘要

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合（简报步骤 1–3 全部满足） |
| **任务质量** | **通过**（核心编排与全局约束已落实；边界分支与 pytest 非 0 路径缺单测） |

`run_execution_job` 状态机与简报顺序一致；`parse_functional_cases` + `rewrite_all_cases` 覆盖全部用例；`ok==0` 提前 `failed` 不跑 pytest；`exit_code≠0` 仍 `done`；`report_url` 格式正确。主要缺口是仅 happy path 单测，失败分支与 `.env` 回退仅靠代码审查。

---

## 规格合规性检查

### 简报要求对照

| 要求 | 状态 | 核实依据 |
|------|------|----------|
| 新建 `src/execution/pipeline.py` | ✅ | 155 行；`run_execution_job` |
| 新建 `tests/test_pipeline.py` | ✅ | 与简报步骤 1 模板一致 |
| 1. `status=rewriting` | ✅ | ```74:74:src/execution/pipeline.py``` |
| 2. 读 `functional_cases.md`；不存在 → `failed` | ✅ | ```78:81:src/execution/pipeline.py``` |
| 3. `parse_functional_cases`；空 → `failed` | ✅ | ```89:92:src/execution/pipeline.py``` |
| 4. `rewrite_all_cases` → `cases/_generated/<job_id>/` | ✅ | ```94:103:src/execution/pipeline.py``` |
| 5. `ok==0` → `failed`，return | ✅ | ```104:106:src/execution/pipeline.py``` |
| 6. BASE_URL：入参优先 → `ui_root/.env` → 空 `failed` | ✅ | ```33:36```、```108:111:src/execution/pipeline.py``` |
| 7. `status=running`；pytest + `CASES_DIR` + `--html` | ✅ | ```115:129:src/execution/pipeline.py```；委托 `run_pytest` |
| 8. stdout 解析 `X passed` / `Y failed`；无则 `None` | ✅ | ```39:45```、```139:150:src/execution/pipeline.py``` |
| 9. `status=done`（即使 `exit_code≠0`） | ✅ | ```141:151:src/execution/pipeline.py``` 无 exit_code 分支 |
| 10. `report_url=/execute-reports/{job_id}/report.html` | ✅ | ```114:114:src/execution/pipeline.py``` |
| 可注入 `chat_fn` / `run_pytest_fn` / `runs_root` | ✅ | ```63:66```、```71:71:src/execution/pipeline.py``` |
| pytest 异常 → `failed` | ✅ | ```130:137:src/execution/pipeline.py``` |
| TDD：1 passed | ✅ | 审查者 **1 passed in 0.53s** |
| 仅改动简报列出的 2 个文件 | ✅ | diff 清单与实际一致 |
| 无 git / 不 commit | ✅ | 符合全局约束 |

### 全局约束对照

| 约束 | 状态 | 说明 |
|------|------|------|
| 全部用例进入流水线 | ✅ | `parse` 全量 + `rewrite_all_cases` 逐条遍历 |
| BASE_URL 页面优先 / `.env` 回退 | ✅ | `_resolve_base_url` 先 `job.base_url` 再读 `.env` |
| `ok==0` 不跑 pytest | ✅ | 改写统计写入后 early return |
| pytest 非 0 仍 `done` | ✅ | 无条件 `status="done"` |
| `report_url` 格式 | ✅ | 固定 `/execute-reports/{job_id}/report.html` |
| 无 git | ✅ | 未 commit |

---

## 独立验证

```text
python -m pytest tests/test_pipeline.py -v
→ 1 passed in 0.53s

测试项：
- test_pipeline_happy_path PASSED
```

---

## 发现与建议

### Important（建议 task 7/9 前补测）

1. **边界分支无单测** — `ok==0`、缺 md、空用例、BASE_URL 空、`.env` 回退、`exit_code≠0` 仍 `done`、pytest 异常 → `failed` 均仅靠代码审查，无回归保护。建议各补 1 条 mock 用例（与 happy path 同模式）。
2. **pytest 计数仅解析 stdout** — `_parse_pytest_counts` 未合并 `stderr_tail`；部分环境下 summary 可能在 stderr，导致 `passed`/`failed` 为 `None`（`exit_code` 仍正确）。低优先级，集成时可观察。

### 仅供参考

3. **`monkeypatch` 未使用** — ```7:7:tests/test_pipeline.py``` 参数可删或用于隔离 env。
4. **部分改写失败仍跑 pytest** — `ok>0 && failed>0` 继续执行，与 task 4「单条失败继续」一致；简报仅要求 `ok==0` 终止，行为合理。
5. **早期 `failed` 时 `report_url` 保留 create 默认值** — 与 task 5 一致，UI 可始终展示链接占位。

---

## 审查结论

**任务质量：通过** — 实现可直接供 task 7 Web API 集成；建议在 API 接线前补 3–5 条边界 mock 测试，降低 refactor 回归风险。

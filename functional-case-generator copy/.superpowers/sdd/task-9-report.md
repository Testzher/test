# 任务 9 报告：文档与端到端核对

**已完成** — README「Web 一键执行」已写；规格状态已更新；单测全部 PASS；手工 E2E 标记 SKIPPED（见下）。

## 文档变更

| 文件 | 说明 |
|------|------|
| `README.md` | 新增「Web 一键执行」：`UI_AITEST_ROOT`、两边 LLM 分工、BASE_URL、Web 流程 |
| `docs/superpowers/specs/2026-08-08-auto-execute-ui-cases-design.md` | 状态 →「已批准并已有实现计划（已落地）」 |

Diff：`.superpowers/sdd/task-9-diff.txt`

## pytest：生成器相关单测

```powershell
cd "e:\0420\functional-case-generator copy"
python -m pytest tests/test_run_registry.py tests/test_functional_case_parse.py tests/test_case_to_ui_md.py tests/test_job_store.py tests/test_ui_aitest_runner.py tests/test_pipeline.py -v
```

**结果：19 passed in 1.10s（exit 0）**

| 文件 | 结果 |
|------|------|
| `tests/test_run_registry.py` | 1 passed |
| `tests/test_functional_case_parse.py` | 1 passed |
| `tests/test_case_to_ui_md.py` | 5 passed |
| `tests/test_job_store.py` | 3 passed |
| `tests/test_ui_aitest_runner.py` | 4 passed |
| `tests/test_pipeline.py` | 5 passed |

## pytest：ui-aitest 配置单测

```powershell
cd /d e:\0420\ui-aitest
python -m pytest tests/test_config_cases_dir.py -v
```

**结果：1 passed in 0.11s（exit 0）** — `test_cases_dir_env_override` PASSED

## 手工 E2E

**SKIPPED** — 未伪造通过。原因：

1. 生成器 `.env` **未配置** `UI_AITEST_ROOT`（`.env.example` 有注释示例；实际 `.env` 无此项），Web 执行会因路径校验失败。
2. 本会话未启动生成器服务，也未验证 ui-aitest `BASE_URL`（`http://localhost:4173/`）站点可达。
3. 完整链路需：两端 Key 已配好 → 设 `UI_AITEST_ROOT` → 上传 `newbee/注册模块需求.md` → 填 BASE_URL → 执行 → 打开报告；待环境齐备后手工补跑。

## 规格覆盖自检（文档侧）

| 要点 | 状态 |
|------|------|
| README 写清 UI_AITEST_ROOT / 两边 LLM / BASE_URL / 流程 | ✅ |
| 规格状态落地标注 | ✅ |
| 单测证据 | ✅ |
| 手工 E2E | SKIPPED（见上） |

无 git。

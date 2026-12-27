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

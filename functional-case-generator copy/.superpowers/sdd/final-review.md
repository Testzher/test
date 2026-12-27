# Final Review：Web 一键执行对接 ui-aitest（任务 1–9）

- **日期**：2026-08-08
- **模式**：只读审查（无 git）
- **对照**：规格 `docs/superpowers/specs/2026-08-08-auto-execute-ui-cases-design.md`、计划 `docs/superpowers/plans/2026-08-08-auto-execute-ui-cases.md`、进度账本 `.superpowers/sdd/progress.md`
- **范围**：生成器 `src/execution/*`、`src/api/main.py`（execute / X-Run-Id）、`static/web/index.html`、README；ui-aitest `config.py` / README / `CASES_DIR` 单测

---

## 1. 结论摘要

| 项 | 结论 |
|----|------|
| 计划对齐 | **高**：任务 1–9 主路径均已落地，非目标未膨胀 |
| 架构边界 | **符合规格**：编排在生成器，执行在 ui-aitest 子进程；`CASES_DIR` 隔离 |
| Critical | **无** |
| Important（合并前建议修） | 见 §5：失败 job 仍带 `report_url` 导致死链；`python_exe` 联调风险；改写缺最小 schema 校验 |
| 可交付试用 | **可以**（本地单机试用）；须配齐两端 LLM、`UI_AITEST_ROOT`、建议显式配置 ui-aitest 解释器；账本记 E2E 未跑 |

**总体判定：可交付本地试用；合并前建议消化 2–3 条 Important，无阻塞级 Critical。**

---

## 2. 计划 / 规格对齐

### 2.1 规格覆盖

| 规格要求 | 落地情况 |
|----------|----------|
| Web：BASE_URL → 一键执行 → 轮询 → 报告 | ✅ `index.html` + `/execute-test-cases*` + `/execute-reports/...` |
| 全部用例改写后执行 | ✅ `parse_functional_cases` + `rewrite_all_cases` |
| BASE_URL 页面优先 / `.env` 回退 | ✅ `pipeline._resolve_base_url` |
| LLM 二次改写（生成器 Key） | ✅ `case_to_ui_md` + `create_llm_adapter_for_code_generation` |
| 子进程 pytest + `CASES_DIR` | ✅ `ui_aitest_runner` + ui-aitest `config.py` |
| 报告按 job 分目录 | ✅ `reports/<job_id>/report.html` + `--self-contained-html` |
| pytest 非 0 → `done` | ✅ `test_pipeline_pytest_nonzero_still_done` |
| 全改写失败 / BASE_URL 空 → `failed` | ✅ pipeline |
| 不破坏只下载 XMind | ✅ `save_run` 失败非阻塞；body 仍为 XMind |
| 非目标（勾选/CI/规则回退等） | ✅ 未实现（YAGNI 良好） |

### 2.2 计划文件结构偏差（非阻塞）

| 计划项 | 实际 | 影响 |
|--------|------|------|
| `src/execution/__init__.py` | **缺失** | 作为 namespace 包仍可 `import`；建议补空文件以符合惯例 |
| 计划复选框仍为 `- [ ]` | 账本标 complete | 文档不同步，不挡功能 |
| 手工 E2E | 账本 SKIPPED | 试用前需人工补一次 |

### 2.3 配置与文档

- 生成器：`settings.yaml` / `settings.example.yaml` 有 `ui_aitest`；`.env.example` 有 `UI_AITEST_ROOT`；README「Web 一键执行」节完整（分工、流程、前置）。
- ui-aitest：README 配置表含 `CASES_DIR` 与联调说明。
- 规格状态已标「已落地」。

---

## 3. 架构与边界

**优点**

1. 模块切分清晰：`run_registry` → parse → rewrite → `job_store` → `pipeline` → `ui_aitest_runner`，与计划一致。
2. 进程边界正确：列表 argv + `cwd=UI_AITEST_ROOT`，不 shell 拼接；注入 `CASES_DIR` / `BASE_URL` / `RUN_MODE=generate`。
3. `discover_cases` 在注入的 job 子目录上 `rglob`，可避免误跑手写样例。
4. 生成与执行解耦：`run_id` 落盘 Markdown，`job_id` 异步执行；前端读 `X-Run-Id`（已 `Access-Control-Expose-Headers`）。

**可接受的第一版限制（规格内）**

- Job 状态仅内存（`JobStore`）：重启/多 worker 丢失；`uvicorn` 默认单进程且 `API_RELOAD` 默认关，试用可接受。
- 无线程池限流：多点「执行」会并行起多条长任务；YAGNI，试用需知悉。

---

## 4. 路径安全与错误处理

### 4.1 路径安全 — 良好

- `run_id` / `job_id`：`^[A-Za-z0-9_-]+$`。
- 报告：`resolve()` + `relative_to(reports_root)` 防穿越。
- 用例写出：`cases/_generated/<job_id>/`，job_id 由服务端生成。

### 4.2 错误处理 — 大体符合规格表

| 场景 | 行为 | 评价 |
|------|------|------|
| 无产物 | API 404 中文提示 | ✅ |
| `UI_AITEST_ROOT` 无效/空 | API 400（含空配置分支） | ✅ |
| 改写全失败 | `failed`，不跑 pytest | ✅ |
| pytest 非 0 | `done` + exit_code | ✅ |
| 超时 | `TimeoutExpired` → pipeline `failed` | ✅ |
| BASE_URL 皆空 | `failed` 提示填写 | ✅ |
| `save_run` 异常 | 仍返回 XMind，无 `X-Run-Id` | ✅ 不破坏主流程 |

### 4.3 错误处理缺口（Important）

**失败 job 仍默认带 `report_url`，前端凡 `failed` 且有 `report_url` 即展示「打开报告」。**

- `JobStore.create` 即写入 `report_url=/execute-reports/{job_id}/report.html`。
- 改写全失败 / BASE_URL 空 / 缺 Markdown 等**从未进入 running** 的路径不会清掉该字段。
- Web：`status === "failed"` 时 `if (job.report_url) showReportLink(...)` → 用户点开 **404**。
- 超时或 running 后失败保留链接是合理的；早期失败不应展示。

**建议（任选其一，合并前修）：**

1. 早期 `failed` 时 `report_url=""`；或仅在进入 `running` / 报告文件存在时设置；
2. 前端仅在报告可达或 `execution.exit_code != null` 时展示链接。

---

## 5. Deferred Minors 分诊

来自进度账本的 deferred items，按「合并前是否必须」分诊：

| 来源 | 事项 | 分诊 | 说明 |
|------|------|------|------|
| T1 | empty `CASES_DIR` 单测 | **可延后** | 现有 `.strip()` 行为正确 |
| T1 | 测试未用 `import os` | **可延后** | 卫生问题 |
| T2 | `meta.json` / 非法 `run_id` 单测 | **可延后** | 校验逻辑已在 `run_registry`；补测更好 |
| T2 | `_fc_cfg` YAML 路径 | **可延后** | 预存问题，非本特性引入 |
| T3 | xmind_exporter dedup | **可延后** | 非本特性范围 |
| T4 | 改写 schema 校验 | **合并前建议修（Important）** | 空/残缺 LLM 输出仍计 `ok` 并启动长耗时 pytest；至少校验含 `#` / `id:` / `## 步骤` |
| T4 | id vs filename | **可延后** | 文件名用功能用例 ID；ui-aitest 读正文 `id`，一般可工作 |
| T8 | 重新生成中未禁用执行按钮 | **可延后（Minor）** | 可能对旧 `run_id` 再执行；试用可接受 |
| T8 | failed 时报告链接 | **合并前必须修（Important）** | 意图应对「有报告的失败」；现状是早期失败也出链 → 见 §4.3 |
| T9 | 手工 E2E SKIPPED | **试用前人工必做（非代码门禁）** | 有 Key + 站点时走通一次；不阻塞合代码，阻塞「宣称 E2E 已验证」 |

**额外 Important（账本未列，审查新增）**

| 事项 | 分诊 | 说明 |
|------|------|------|
| `ui_aitest.python_exe` 默认 `"python"` | **试用前配置 / README 补一句** | API 传入 settings 的 `python`，未必是 ui-aitest `.venv`；缺依赖时失败难排查。README 应写明指向 `ui-aitest/.venv/Scripts/python.exe`（或等价） |
| 摘要把 `passed/failed=null` 显示成 `0` | **可延后** | `formatJobSummary` 误导；非功能阻断 |

---

## 6. 测试充分性

**已有（与计划一致，质量尚可）**

- 生成器：`test_run_registry`、`test_functional_case_parse`、`test_case_to_ui_md`（含部分失败）、`test_job_store`（含 deepcopy）、`test_ui_aitest_runner`（含 mock subprocess）、`test_pipeline`（happy / 改写全失败 / 缺 md / dotenv BASE_URL / 非 0 仍 done）。
- ui-aitest：`test_config_cases_dir`。
- 账本：相关单测曾记 PASS。

**缺口**

- 无 API 层（FastAPI TestClient）对 execute / report / 非法 id 的自动化。
- 无「早期 failed 不应展示报告」的前后端契约测试。
- 无真实 E2E（规格允许手动；账本未完成）。

对第一版 **单元覆盖主状态机足够**；集成依赖人工。

---

## 7. 生产就绪与 YAGNI

**YAGNI：优秀** — 未做勾选过滤、消息队列、规则回退、CI 正式入口。

**生产 / 试用就绪边界**

| 维度 | 状态 |
|------|------|
| 本地单人试用 | ✅ 合适 |
| 多进程 / 多 worker 部署 | ❌ Job 内存态不适用（需文档约束单进程） |
| 长任务可观测 | ⚠️ 轮询 + message；stdout 仅 tail 在 runner 返回值，未进 job JSON |
| 鉴权 | 无（本地工具可接受） |
| 密钥 | 生成器/ui-aitest 分 Key；README 已说明 |

---

## 8. 抽样文件要点

### 生成器

- `pipeline.py`：状态机顺序正确；异常与超时归 `failed`；计数从 stdout 正则解析。
- `ui_aitest_runner.py`：校验入口文件、timeout 默认 3600、`--html` + self-contained。
- `main.py`：`_require_ui_aitest_root`、后台 daemon 线程、报告 `FileResponse`。
- `index.html`：生成后启按钮、2s 轮询、阶段文案；**failed 报告链逻辑需收紧**。
- 缺 `execution/__init__.py`（Minor）。

### ui-aitest

- `CASES_DIR` 环境覆盖正确；`load_dotenv` 默认不覆盖已注入环境变量 → 子进程注入有效。

---

## 9. 必须 / 建议修复清单

### 合并前必须（Important）

1. **修正「无报告仍展示打开报告」**（§4.3）：后端清空/延迟设置 `report_url`，或前端按执行结果展示。
2. **（强烈建议同批）改写结果最小校验**：缺关键结构记 `rewrite.failed`，避免空文件进 pytest。

### 试用前配置（非代码也可）

3. README / 试用说明：`ui_aitest.python_exe` 指向 ui-aitest 虚拟环境解释器。
4. 人工 E2E 一次（生成 → 执行 → 打开报告），更新账本。

### 可延后

5. 补 `src/execution/__init__.py`；非法 `run_id` / empty `CASES_DIR` 单测；生成中禁用执行按钮；计划复选框与账本同步。

---

## 10. 优点（精选）

1. 端到端设计与实现高度同构，边界干净，未过度设计。
2. 错误表与状态语义（尤其 pytest 非 0 → `done`）实现准确且有单测。
3. 路径校验与 `CASES_DIR` 隔离到位，安全面可控。
4. `save_run` 非阻塞保护「只生成 XMind」主路径。
5. README 联调说明（双 LLM、BASE_URL、报告 URL）对试用友好。

---

## 11. 交付建议

- **可交付本地试用**：是（修完 §9.1 报告死链后更稳妥；不修也可试用，但失败场景易困惑）。
- **可宣称「E2E 已验证」**：否（账本 SKIPPED，需补跑）。
- **可合入主干（相对本特性）**：无 Critical；建议带上 Important #1（及可选 #2）再合。

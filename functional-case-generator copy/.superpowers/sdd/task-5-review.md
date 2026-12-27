# 任务 5 审查报告：job_store + ui_aitest_runner

**审查时间：** 2026-08-08  
**审查方式：** 只读；对照简报、实现报告、diff 清单及实际源码；独立运行 pytest

---

## 结论摘要

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合（简报步骤 1–3 全部满足） |
| **任务质量** | **通过**（核心接口与全局约束已落实；`get()` 浅拷贝、超时/default_timeout 缺单测为 Important 级建议） |

实现与简报 TDD 模板一致，6 项 pytest 可复现通过；`JobStore` 字段对齐规格 JSON；`ui_aitest_runner` 正确注入 `BASE_URL`/`CASES_DIR`/`RUN_MODE=generate`，`--html` 按 job 路径参数化，subprocess 带可配 timeout。主要缺口是 `get()` 返回嵌套 dict 引用可被外部篡改，以及若干边界行为仅靠代码审查、无回归测试。

---

## 规格合规性检查

### 简报要求对照

| 要求 | 状态 | 核实依据 |
|------|------|----------|
| 新建 `src/execution/job_store.py` | ✅ | 58 行；`JobStore` + Lock |
| 新建 `src/execution/ui_aitest_runner.py` | ✅ | 96 行 |
| 新建 `tests/test_job_store.py` | ✅ | 与简报步骤 1 模板一致 |
| 新建 `tests/test_ui_aitest_runner.py` | ✅ | 与简报步骤 2 模板一致 + 2 项 run_pytest 测试 |
| `JobStore`：dict + `threading.Lock` | ✅ | ```21:23:src/execution/job_store.py``` |
| `create(run_id, base_url)` → job_id；status=pending | ✅ | ```25:40:src/execution/job_store.py``` |
| 字段：status/message/rewrite/execution/report_url | ✅ | ```28:36:src/execution/job_store.py``` |
| `get` / `update`；rewrite/execution dict 合并 | ✅ | ```49:58:src/execution/job_store.py``` |
| `build_pytest_command`：pytest + `--html` + `--self-contained-html` | ✅ | ```26:36:src/execution/ui_aitest_runner.py``` |
| `build_subprocess_env`：BASE_URL、CASES_DIR、RUN_MODE=generate | ✅ | ```39:48:src/execution/ui_aitest_runner.py``` |
| `run_pytest`：校验 root 与 `tests/test_ui_cases.py` | ✅ | ```64:69:src/execution/ui_aitest_runner.py``` |
| mkdir 报告目录 | ✅ | ```71:72:src/execution/ui_aitest_runner.py``` |
| `subprocess.run(..., timeout=..., capture_output=True, text=True)` | ✅ | ```81:88:src/execution/ui_aitest_runner.py``` |
| 返回 `{exit_code, stdout_tail, stderr_tail, report_path}` | ✅ | ```90:95:src/execution/ui_aitest_runner.py``` |
| 默认超时 `ui_aitest.timeout_sec`，fallback 3600 | ✅ | ```15:17:src/execution/ui_aitest_runner.py``` |
| 超时抛错由 pipeline 处理（不在 runner 内吞） | ✅ | 未 catch `TimeoutExpired`，符合简报 |
| TDD：6 passed | ✅ | 审查者 **6 passed in 0.17s** |
| 仅改动简报列出的 4 个文件 | ✅ | diff 清单与实际一致 |
| 无 git / 不 commit | ✅ | 符合全局约束 |

### 全局约束对照

| 约束 | 状态 | 说明 |
|------|------|------|
| 状态枚举 `pending\|rewriting\|running\|done\|failed` | ✅ 字符串 | 无 `Enum` / 校验；测试覆盖 pending→rewriting→done；pipeline 负责 running/failed |
| `CASES_DIR` / `BASE_URL` / `RUN_MODE=generate` | ✅ | `build_subprocess_env` 注入；单测断言 |
| `--html` 按 job | ✅ | `report_html` 由调用方传入（task 6 为 `reports/<job_id>/report.html`） |
| 超时可配置 | ✅ | 参数 + settings；默认 3600 |
| 报告 URL `/execute-reports/{job_id}/report.html` | ✅ | create 时写入；单测断言 |
| 无 git | ✅ | 未 commit |

### 与设计规格 JSON 对照

对照 `docs/superpowers/specs/2026-08-08-auto-execute-ui-cases-design.md` §5.2：

| 字段 | 规格 | 实现 | 结论 |
|------|------|------|------|
| job_id / run_id / base_url | ✅ | ✅ | 一致 |
| status | 五态字符串 | 初始 pending，update 任意字符串 | 一致（无校验） |
| message | 可选说明 | 初始 `""` | 一致 |
| rewrite | `{total, ok, failed}` | `_default_rewrite()` | 一致 |
| execution | `{passed, failed, exit_code}` | `_default_execution()`；exit_code 初始 null→None | 一致 |
| report_url | 固定路径模板 | create 时生成 | 一致 |

---

## 独立验证

```text
pytest tests/test_job_store.py tests/test_ui_aitest_runner.py -v
→ 6 passed in 0.17s

测试项：
- test_job_lifecycle PASSED
- test_create_initial_fields PASSED
- test_build_pytest_command PASSED
- test_build_subprocess_env_sets_cases_dir PASSED
- test_run_pytest_validates_root PASSED
- test_run_pytest_invokes_subprocess PASSED
```

---

## 任务质量评估

### 做得好的地方

1. **职责分离清晰**：`build_pytest_command` / `build_subprocess_env` 可单测；`run_pytest` 负责 IO 与 subprocess，便于 pipeline 注入 mock。
2. **rewrite/execution 增量更新**：`update` 对嵌套 dict 做 merge，符合轮询 API 逐步写摘要的场景。
3. **stdout/stderr 截尾**：`_TAIL_CHARS=4000` 避免 job 内存膨胀，适合 Web 展示。
4. **路径校验前置**：缺少 `test_ui_cases.py` 时快速 `FileNotFoundError`，避免空跑 pytest。
5. **改动最小**：2 源文件 + 2 测试文件，无超范围依赖；与 task 4 模块风格一致。

### 测试覆盖缺口

| 行为 | 简报是否要求测 | 实际 | 风险 |
|------|----------------|------|------|
| job 生命周期 / 初始字段 | ✅ | ✅ | 低 |
| pytest 命令构造 | ✅ | ✅ | 低 |
| env 三变量 | ✅ | ✅ | 低 |
| root 校验 | 扩展 | ✅ | 低 |
| subprocess 调用（mock） | 扩展 | ✅ | 低 |
| `default_timeout_sec()` 读 settings | 隐含 | ❌ | 低 — fallback 3600 未断言 |
| `TimeoutExpired` 向上抛出 | 简报约定 | ❌ | 低 — pipeline 集成前建议补 1 条 |
| 缺失 job_id → KeyError | 未要求 | ❌ | 低 |
| 并发 / Lock | 未要求 | ❌ | 中 — 见 Important #1 |

---

## 问题分级

### Critical（必须修复）

无。

### Important（建议修复，非任务 5 简报阻塞）

1. **`JobStore.get()` 浅拷贝导致嵌套 dict 可外部篡改**  
   `return dict(job)` 仅复制顶层键，`rewrite` / `execution` 仍为内部引用。调用方若 `store.get(jid)["rewrite"]["ok"] = 1` 会绕过 Lock 修改共享状态，与「线程安全」文档不符。建议改为深拷贝嵌套 dict，或返回只读视图。  
   参考：```42:47:src/execution/job_store.py```

2. **`test_run_pytest_invokes_subprocess` 未断言 env / cmd / capture_output**  
   mock 仅检查 `cwd`、`timeout`、返回值；未验证传入的 `env` 含 CASES_DIR、cmd 含 `--html` 与 report 路径、`capture_output=True`/`text=True`。任务 6 pipeline 集成前可补断言，防止 refactor 回归。

3. **`default_timeout_sec` 无单测**  
   当前 `config/settings.yaml` 尚无 `ui_aitest` 段（属 task 7）；实现已正确 fallback 3600，但缺少「传入 mock settings」的回归保护。

### Minor（可选改进）

1. **`build_pytest_command` 的 `ui_aitest_root` 参数未使用** — 保留或为将来绝对路径测试入口预留；可删或加 `_` 前缀消 lint 警告。
2. **status 无 Enum / 校验** — 规格为五态字符串；task 5 简报未要求；task 6 pipeline 可集中校验。
3. **`get()` 未测 KeyError** — 实现已有；补测成本低。
4. **无 `__all__` 导出** — 与同目录 `case_to_ui_md.py` 风格略异；非阻塞。

---

## 文件级核对

### `src/execution/job_store.py`

| 项 | 结论 |
|----|------|
| 线程锁 | create/get/update 均在 `with self._lock` 内 |
| job_id 生成 | 时间戳 + token_hex(4)，碰撞概率可忽略 |
| 默认 rewrite/execution | 与规格 JSON 一致 |
| report_url | `/execute-reports/{job_id}/report.html` |
| update merge | rewrite/execution 支持 partial dict |

### `src/execution/ui_aitest_runner.py`

| 项 | 结论 |
|----|------|
| pytest 入口 | `tests/test_ui_cases.py`（相对 cwd） |
| HTML 报告 | `--html` + `--self-contained-html` |
| 环境变量 | BASE_URL、CASES_DIR、RUN_MODE=generate |
| subprocess | cwd=root，timeout 可配，stdout/stderr 截尾 |
| 超时策略 | 不捕获，交由 pipeline 标 failed |

### `tests/test_job_store.py` / `tests/test_ui_aitest_runner.py`

| 项 | 结论 |
|----|------|
| 与简报模板 | 一致 |
| 隔离性 | tmp_path + mock subprocess，无真实 pytest |
| 边界/并发 | 未覆盖 |

---

## 与实现报告一致性

| 报告声称 | 核实 |
|----------|------|
| TDD 红→绿 | ✅ |
| 6 passed in 0.20s | ✅ 审查者 0.17s |
| 状态机 pending→…→done/failed | ✅ 代码支持；测试仅覆盖 pending/rewriting/done |
| 跳过 git commit | ✅ |

---

## 最终判定

- **规格合规性：✅** — 简报步骤 1–3、全局约束（五态字符串、env 三变量、按 job 的 `--html`、超时、report_url、无 git）均已落实；pytest 绿。
- **任务质量：通过** — 实现可直接供 task 6 pipeline 消费；Important 级 `get()` 浅拷贝建议在 pipeline 集成前或 task 6 一并修复，不构成任务 5 返工理由。

**审查者建议：** 任务 5 可标记完成；task 6 前优先修复 `JobStore.get()` 深拷贝，并补 `default_timeout_sec` / subprocess  kwargs 断言各 1 条。

# 任务 7 审查报告：API 接入（run_id + 执行/轮询/报告）

**审查时间：** 2026-08-08  
**审查方式：** 只读；对照简报、实现报告、diff 清单及 `main.py` / 配置实际源码；无 git

---

## 结论摘要

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合（步骤 1–4 与重点核对项均到位） |
| **任务质量** | **通过**（可继续后续 Web 联调；有 2 项 Important 建议修） |

生成接口仍返回 XMind 二进制 body，并附带 `X-Run-Id` / `Access-Control-Expose-Headers`；三条执行路由、后台线程、`UI_AITEST_ROOT` 优先级与 job/run 字符集校验均已落实；配置段与 `.env.example` 齐全。无 Critical。

---

## 规格合规性检查

### 简报要求对照

| 要求 | 状态 | 核实依据 |
|------|------|----------|
| `settings.yaml` / `settings.example.yaml` 增加 `ui_aitest` | ✅ | root / python_exe / timeout_sec |
| `.env.example` 增加 `UI_AITEST_ROOT` 注释 | ✅ | 含中文说明与示例路径 |
| 优先级：`os.getenv("UI_AITEST_ROOT")` > `settings.ui_aitest.root` | ✅ | ```51:58:src/api/main.py``` |
| 生成成功后 `save_run` | ✅ | ```239:245:src/api/main.py``` |
| 响应头 `X-Run-Id` + `Access-Control-Expose-Headers` | ✅ | ```260:261:src/api/main.py``` |
| XMind 二进制 body 不变 | ✅ | `Response(content=file_data, media_type=...xmind...)` |
| `_JOB_STORE = JobStore()` 模块单例 | ✅ | ```47:47:src/api/main.py``` |
| `POST /execute-test-cases/` Form `run_id`/`base_url` | ✅ | ```286:326:src/api/main.py``` |
| 校验 run 存在 + UI root；后台线程 `run_execution_job`；返回 `{job_id}` | ✅ | ```297:326``` |
| `GET /execute-test-cases/{job_id}` 轮询；不存在 404 | ✅ | KeyError → 404（与 JobStore 契约一致） |
| `GET /execute-reports/{job_id}/report.html` + job_id 校验 + FileResponse | ✅ | ```348:359```；另有 `relative_to(reports_root)` |
| 冒烟 `from src.api.main import app` | ✅ | 报告：`ok 功能测试用例生成器` |
| 无 git / 不 commit | ✅ | 符合全局约束 |

### 重点核对（审查委托项）

| 项 | 状态 | 说明 |
|----|------|------|
| X-Run-Id / Expose-Headers | ✅ | 写在成功响应 headers；前端可跨域读取 |
| execute 三条路由 | ✅ | POST 启动 / GET 轮询 / GET 报告 |
| UI_AITEST_ROOT 优先级 | ✅ | env 非空优先，否则 settings |
| job_id / run_id 路径安全 | ✅ | `^[A-Za-z0-9_-]+$`；报告路径 `resolve` + `relative_to` |
| 后台线程启动 pipeline | ✅ | `threading.Thread(..., daemon=True)` 调 `run_execution_job` |
| settings / .env.example ui_aitest | ✅ | 三字段 + 环境变量示例 |

### 全局约束对照

| 约束 | 状态 | 说明 |
|------|------|------|
| 不破坏只返回 XMind | ✅ | 成功路径仍为 XMind bytes，非 JSON 替代 body |
| Web 服务用 API | ✅ | 执行/轮询/报告均走 FastAPI 路由 |
| 无 git | ✅ | 未 commit |

---

## 发现与建议

### Critical（必须修复）

无。

### Important（应该修复）

1. **空 root 时 `Path("")` 退化为当前目录**
   - File: ```51:63:src/api/main.py```
   - 问题：未配置时 `_resolve_ui_aitest_root()` 返回 `Path("")` → `WindowsPath('.')`，`bool(Path(""))` 与 `is_dir()` 均为 True，首段校验形同虚设；仅靠后续 `tests/test_ui_cases.py` 存在性兜底。若进程 cwd 恰为 ui-aitest，会误接受。
   - 修复：无 env/settings 时直接判无效（例如 `if not env_root and not root: raise ...`），勿构造空 `Path("")`。

2. **`save_run` 失败会阻断 XMind 下载**
   - File: ```239:263:src/api/main.py```
   - 问题：生成与落盘 XMind 已成功，但 `save_run` 抛错会走外层 500，客户端拿不到 XMind（与「成功即返回 workbook」的可用性预期冲突）。
   - 修复：`try/except` 包裹 `save_run`；失败时打日志，仍返回 XMind（可省略或置空 `X-Run-Id`，或另加告警头）。

### Minor（锦上添花）

3. **未使用的 import** — `BackgroundTasks`（```15:15:src/api/main.py```）可删。
4. **轮询 404 文案** — 简报伪代码用 `if not job`；实现用 `KeyError`，行为正确，可保持。
5. **`timeout_sec` 未在 main 显式传入** — 由 `run_pytest` → `default_timeout_sec()` 读 settings，功能闭环，非缺口。
6. **本任务无路由级自动化测试** — 简报仅要求 import 冒烟，范围合规；联调前建议补 execute 三路由的轻量 TestClient 用例。

---

## 审查结论

**任务质量：通过** — 规格项齐备，可进入 Web 联调；建议先修空 `UI_AITEST_ROOT` 校验与 `save_run` 失败不挡 XMind 两条 Important，再推进后续任务。

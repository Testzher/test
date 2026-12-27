# ui-aitest 单步 Playwright 代码生成闭环 — 设计规格

| 项 | 内容 |
|---|---|
| 日期 | 2026-08-06 |
| 状态 | 待实现 |
| 路径 | `e:\0420\ui-aitest\` |
| 方案 | 单步 Playwright 代码 + 受限 exec + 脚本拼装（方案一） |
| 前置 | 一期 Action JSON 流水线见 `2026-08-06-ui-aitest-design.md` |

## 1. 目标与成功标准

将 `ui-aitest` 从「Markdown → 逐步 Action JSON → 解释执行」改为：

**解析用例 → 启动浏览器 → 每步抓取可交互 DOM → LLM 生成单步 Playwright 代码 → 立即执行 → 拼装最终脚本 → pytest 回归**

**成功标准：**

1. `RUN_MODE=generate` 能跑通 `cases/login_demo.md`；控制台与 `logs/ui-test.log` 打印每步：用户提示词、DOM、生成代码、执行信息；每步操作前等待 2 秒
2. 全绿后写入 `generated/<case_id>.py`（同 case 覆盖）
3. `RUN_MODE=regress` 不调 LLM，重放生成脚本并通过
4. 单步失败时带错误信息重试 LLM；用尽后失败截图，且**不覆盖**已有成功生成脚本

**明确不做：**

- Web 操作台 / 视觉模型 / YAML 用例
- 保留 Action JSON 作为 generate 主路径
- 并行会话池、规则引擎缓存

## 2. 已确认决策

| 决策点 | 选择 |
|---|---|
| 运行模式 | 双模式：`generate` + `regress` |
| 模式切换 | 环境变量 `RUN_MODE=generate\|regress`（`.env`） |
| 脚本落盘 | `generated/<case_id>.py`，同 case 覆盖 |
| 失败策略 | 同一步最多再让 LLM 重试 N 次（带上错误信息），仍失败则中止 |
| 等待 | 每步操作（exec）前固定 2 秒；拼装脚本同步写入同等等待 |
| LLM 产出 | 单步 Playwright 代码（经 JSON 包装），非 Action 对象 |

## 3. 总体流水线

```text
Markdown 用例
  → case_parser 解析
  → 读 RUN_MODE
      ├─ generate:
      │    启动浏览器 → goto base_url
      │    for each step:
      │      sleep 2s
      │      抓取可交互 DOM
      │      组装 user prompt（场景 + 步骤 + DOM [+ 上次错误]）
      │      LLM → 单步 Playwright 代码
      │      日志打印：prompt / DOM / code
      │      白名单校验后 exec(page=...)
      │      日志打印执行结果；失败则带 error 重试至多 N 次
      │    全部成功 → 拼装写入 generated/<case_id>.py
      └─ regress:
           加载 generated/<case_id>.py 执行（无 LLM）
  → pytest-html + artifacts/logs
```

## 4. 模块职责与文件变更

| 模块 | 职责 |
|------|------|
| `ui/planner.py` | NL + DOM → 单步 Playwright 代码字符串（JSON：`{"code":"..."}`） |
| `ui/code_executor.py`（新） | AST/白名单校验 + 受限 `exec`；exec 前 `wait_for_timeout(2000)` |
| `ui/script_assembler.py`（新） | 各步成功代码 → 完整 pytest 函数 → `generated/<case_id>.py` |
| `ui/runner.py` | 按 `RUN_MODE` 编排 generate / regress；逐步详细日志 |
| `ui/actions.py` | 一期遗留；本规格实现后不再被 runner 调用，相关单测改为覆盖 `code_executor` |
| `ui/snapshot.py` | 可交互 DOM 快照（selector / text / placeholder / role 等） |
| `config.py` | `RUN_MODE`、`STEP_WAIT_MS=2000`、`CODE_RETRY` |
| `tests/test_ui_cases.py` | 统一入口：始终调用 runner；runner 内部按 `RUN_MODE` 分支 |
| `generated/` | 回归脚本目录（含 `.gitkeep`） |
| `.env.example` / `README.md` | 双模式说明 |

**日志约定（控制台 + `logs/ui-test.log`）：** 每步打印 user prompt、DOM、生成代码、exec 结果/异常、重试次数。结构化副本写入 `artifacts/<run_id>/steps.jsonl`。

## 5. LLM 输出、代码安全与拼装格式

### 5.1 LLM 输出

- 返回 JSON：`{"code": "page.get_by_...\\n..."}`
- `code` 仅为单步 Playwright 语句，可使用注入的 `page`（及必要时 `expect`）
- 禁止：`import`、文件/网络/子进程、访问非白名单全局对象
- 定位优先使用 DOM 快照中的 selector / role / placeholder / text

### 5.2 执行安全（`code_executor`）

1. 去掉 markdown 围栏后做 AST 扫描；仅允许 `page.` / `expect(` 及 locator 链上的常用方法（`click`/`fill`/`press`/`wait_for`/`get_by_*`/`locator`/`assert` 等）
2. `exec(code, {"__builtins__": {} 或极简, "page": page, "expect": expect}, {})`
3. 每次 `exec` 之前固定 `page.wait_for_timeout(STEP_WAIT_MS)`（默认 2000）
4. 失败：把 `error + 旧 code + 新 DOM` 回喂 LLM，最多 `CODE_RETRY` 次额外尝试（默认 `1`，即共 2 次尝试）；`LLM_RETRY` 仅用于 LLM HTTP/JSON 解析失败，与代码执行失败重试分开

### 5.3 拼装脚本形态

```python
# auto-generated — do not edit by hand unless for hotfix
def test_<case_id>(page):
    page.goto("<base_url>")
    page.wait_for_timeout(2000)
    # step 1: <nl>
    <code_1>
    page.wait_for_timeout(2000)
    # step 2: ...
    ...
```

`RUN_MODE=regress` 时仍由 `tests/test_ui_cases.py` 入口调用 `runner`：runner 加载 `generated/<case_id>.py` 并执行其中的 `test_<case_id>(page)`，不单独再收集一套 pytest 节点。

## 6. 错误处理与产物

### 6.1 错误处理

- 单步失败：截图到 `artifacts/<run_id>/`；记录 prompt、DOM、code、error、attempt
- 重试用尽：中止该用例；**不覆盖**已有成功的 `generated/<case_id>.py`（仅全绿才写入）
- `RUN_MODE=regress` 且缺少生成文件：直接 fail，提示先跑 generate
- `LLM_API_KEY` 缺失：generate skip/fail；regress 不依赖 Key

### 6.2 产物

| 路径 | 内容 |
|------|------|
| `logs/ui-test.log` | 逐步 prompt / DOM / code / 执行信息 |
| `artifacts/<run_id>/steps.jsonl` | 结构化逐步记录 |
| `generated/<case_id>.py` | 全绿后的回归脚本 |
| `reports/report.html` | pytest-html |

## 7. 配置

| 变量 | 含义 | 默认 |
|------|------|------|
| `RUN_MODE` | `generate` 或 `regress` | `generate` |
| `STEP_WAIT_MS` | 每步操作前等待毫秒 | `2000` |
| `CODE_RETRY` | 单步代码失败后额外 LLM 重试次数 | `1` |
| 其余 | 沿用现有 `LLM_*` / `BASE_URL` / `HEADLESS` / `BROWSER_CHANNEL` | — |

## 8. 验收清单

1. generate 跑通 `login_demo`，日志含四类逐步信息，且每步前有 2s 等待
2. 产出 `generated/login_demo.py`
3. 切换 `RUN_MODE=regress` 后无 LLM 重放通过
4. 人为制造单步失败时发生带错重试；最终失败有截图且不覆盖旧生成脚本

## 9. 与一期关系

一期 Action JSON 主路径退役；本规格为二期主路径。旧规格文档保留作历史参考，实现以本文为准。

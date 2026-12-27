# Web 一键执行功能用例（对接 ui-aitest）设计规格

日期：2026-08-08  
项目：functional-case-generator copy（编排）+ ui-aitest（执行）  
状态：已批准并已有实现计划（已落地）

## 1. 背景与目标

### 问题
功能用例生成器已能从 PRD 生成 XMind/内部 Markdown 用例，但缺少「生成后自动在真实页面上执行」的能力。同工作区已有 `ui-aitest`（自然语言 Markdown → LLM 生成 Playwright → pytest 执行 + HTML 报告），格式与入口尚未打通。

### 目标
1. 在生成器 **Web 页** 支持：生成完成后可填被测地址 → 一键执行本次生成的 **全部** 用例。
2. 执行引擎复用 **ui-aitest**（子进程 pytest），不在生成器内重写 Playwright runner。
3. 功能用例经 **LLM 二次改写** 为 ui-aitest 可解析的 Markdown 后再跑。
4. Web 可看到执行进度/摘要，并可打开 HTML 报告。

### 非目标（第一版）
- 用例勾选、仅 P0 过滤
- 独立对外 CI API 文档 / 正式 CLI 执行入口
- 规则转换回退、失败自动二次改写重试
- 视觉回归、多浏览器矩阵
- 将 ui-aitest 打包为可 pip 安装库

## 2. 决策摘要

| 项 | 选择 |
|----|------|
| 集成方式 | 生成器导出/触发 + ui-aitest 执行 + Web 看报告 |
| 入口 | 仅 Web（第一版） |
| 执行范围 | 本次生成的全部用例 |
| BASE_URL | 页面可填；不填则回退 ui-aitest `.env` |
| 格式转换 | LLM 二次改写为可执行 Markdown |
| 编排形态 | 同步流水线 + 轻量 job 状态轮询（不上消息队列） |
| 进程边界 | 子进程调用 ui-aitest pytest，不紧耦合 import runner |

## 3. 整体流程

```
上传/生成 XMind（现有）
  → 服务端保留本次内部 Markdown，绑定 run_id
  → 用户可选填 BASE_URL → 点「执行用例」
  → 创建 job_id，状态 rewriting
  → LLM 将功能用例改写为 ui-aitest md
  → 写入 UI_AITEST_ROOT/cases/_generated/<job_id>/
  → 状态 running：子进程 pytest（环境变量注入 BASE_URL、CASES_DIR 等）
  → done/failed：Web 展示摘要 + 报告链接
```

## 4. 架构与模块

### 4.1 生成器侧（新增/扩展）

| 模块 | 职责 |
|------|------|
| `case_to_ui_md` | 解析功能用例 Markdown → LLM 改写 → 写出 ui-aitest 格式 md 文件 |
| `ui_aitest_runner` | 校验路径、设置环境变量、子进程 pytest、收集退出码与报告路径 |
| 内存/文件 job 存储 | 保存 `job_id` 状态机（pending/rewriting/running/done/failed）与摘要 |
| `api` | `POST /execute-test-cases/`、`GET /execute-test-cases/{job_id}`；报告静态/代理访问 |
| Web (`static/web`) | BASE_URL 输入、「执行用例」、进度轮询、结果摘要、报告链接 |

生成完成后必须能定位「本次内部 Markdown」产物（落盘缓存或与 `run_id` 绑定的路径），供执行阶段读取。现有「只下载 XMind」流程保持不变。

### 4.2 ui-aitest 侧（最小改动）

| 改动 | 说明 |
|------|------|
| `CASES_DIR` 可配置 | 支持环境变量覆盖（例如指向 `cases/_generated/<job_id>`），避免 `rglob` 扫到 `cases/` 下手写样例 |
| 报告目录 | 支持按 job 分目录（如 `reports/<job_id>/report.html`），避免互相覆盖；或执行前备份/覆盖策略二选一，**默认按 job 分目录** |
| 其它 | 解析格式、runner、LLM generate 模式保持不变 |

### 4.3 配置

| 配置项 | 位置 | 说明 |
|--------|------|------|
| `UI_AITEST_ROOT` | 生成器 `.env` / `settings.yaml` | ui-aitest 仓库根路径 |
| `LLM_*` | 两边现有配置 | 改写与 Playwright codegen 均可复用；生成器改写用生成器侧 Key |
| `BASE_URL` | 页面优先，否则 ui-aitest `.env` | 注入子进程环境 |
| `RUN_MODE` | 子进程默认 `generate` | 第一版每次走 LLM 生成 Playwright 代码 |

## 5. 接口（服务 Web）

### 5.1 `POST /execute-test-cases/`

- **入参**：本次生成标识（`run_id` 或可解析的产物路径）、可选 `base_url`
- **行为**：校验产物与 `UI_AITEST_ROOT` → 创建 `job_id` → 后台线程跑流水线 → 立即返回 `{ job_id }`
- **错误**：无产物、路径无效、BASE_URL 最终为空 → 4xx + 明确中文错误信息

### 5.2 `GET /execute-test-cases/{job_id}`

返回：

```json
{
  "job_id": "...",
  "status": "pending|rewriting|running|done|failed",
  "message": "可选说明",
  "rewrite": { "total": 0, "ok": 0, "failed": 0 },
  "execution": { "passed": 0, "failed": 0, "exit_code": null },
  "report_url": "/execute-reports/{job_id}/report.html"
}
```

约定：

- pytest 非 0 但已跑完 → `status=done`，`execution.failed > 0`，报告仍可打开
- 超时、环境缺失、全部改写失败 → `status=failed`

### 5.3 报告访问

生成器提供静态映射或文件代理，使浏览器能打开对应 `reports/<job_id>/report.html`（及同目录资源若需要）。

## 6. LLM 改写约定

### 6.1 输入
功能用例字段（至少）：用例 ID/标题、功能点或场景、前置/依赖（若有）、操作步骤、预期结果。

### 6.2 输出（每条一文件，符合 ui-aitest `case_parser`）

```markdown
# <用例标题>
id: <稳定 id，建议沿用功能用例 ID 的文件名安全形式>
base_url: ${BASE_URL}

## 场景说明
<简短背景>

## 步骤
1. <可操作的自然语言步骤>
2. ...
3. 断言：<由预期结果改写的可见结果描述>
```

### 6.3 规则
- 步骤必须是页面可操作描述（点击/输入/选择等），禁止 Playwright API 语法
- 预期结果改写为以 `断言：` 开头的步骤
- 一条功能用例对应一个 md 文件
- 单条改写失败：记入 `rewrite.failed`，继续其余条；若 `rewrite.ok == 0` 则 job=`failed`，不启动 pytest

## 7. 执行与隔离

1. 写出目录：`{UI_AITEST_ROOT}/cases/_generated/{job_id}/*.md`
2. 子进程工作目录：`UI_AITEST_ROOT`
3. 环境变量至少包含：`CASES_DIR=<上述目录>`、`BASE_URL=<页面或回退值>`、`RUN_MODE=generate`；其余继承 ui-aitest `.env`（由该项目 `load_dotenv` 加载）
4. 命令：`python -m pytest tests/test_ui_cases.py -v -s`（使用 ui-aitest 所用解释器；路径可配置，默认 `python`）
5. 超时：可配置，默认建议 30–60 分钟量级（按用例数可后续调）；超时 → job=`failed`，保留已有日志/半成品报告

## 8. Web UX（第一版）

- 生成成功后展示：BASE_URL 输入框、「执行用例」按钮
- 点击后禁用按钮，轮询 job 状态，展示阶段文案（改写中/执行中）
- 结束后展示：改写成功/失败数、执行通过/失败数；提供「打开报告」链接
- 不新增独立复杂操作台；保持现有上传生成主流程

## 9. 错误处理

| 场景 | 处理 |
|------|------|
| 未找到本次生成产物 | 失败，提示先生成 |
| `UI_AITEST_ROOT` 无效 | 执行前校验，明确报错 |
| LLM 改写部分失败 | 继续其余；全失败则不跑 pytest |
| pytest 非 0 | `done` + 失败计数 + 可打开报告 |
| 超时 | `failed`，保留已有产物 |
| BASE_URL 空且 .env 无 | 失败并提示填写 |

## 10. 测试与成功标准

### 测试（实现阶段）
- 单元：功能用例片段 → 改写 prompt 入参组装；job 状态迁移；CASES_DIR 注入参数构造
- 集成（可选/手动）：用已有注册/登录类小文档走通 Web 生成 → 执行 → 打开报告（需真实 BASE_URL 与 Key）

### 成功标准
1. Web：生成后可填 URL → 一键执行 → 见进度与摘要 → 能打开 HTML 报告
2. 本次生成的全部用例进入改写与执行流水线
3. 不误跑 `ui-aitest/cases` 下手写样例（通过 `CASES_DIR` 指向 job 子目录保证）
4. 现有「只生成 XMind」流程不被破坏

## 11. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 功能步骤与真实控件文案不一致导致执行失败 | LLM 改写提高可操作性；报告与 artifacts 便于人工修正 md 后重跑 |
| 全量用例耗时长 | Web 轮询 + 明确阶段；后续可加勾选/P0 |
| 两套 LLM Key/模型不一致 | 文档说明：改写用生成器配置，Playwright codegen 用 ui-aitest 配置 |
| Windows 子进程/路径 | 使用绝对路径与列表形式 argv，避免 shell 拼接 |

## 12. 实现落点（供计划引用，非本规格展开任务）

- 生成器：`src/api/main.py`、`static/web/index.html`、新建 `src/execution/`（或同等目录）
- ui-aitest：`config.py`（及必要时 `pytest.ini` / 报告路径）、README 补充 `CASES_DIR` 环境变量
- 文档：两边 README 各增一小节说明联调方式

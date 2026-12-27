# ui-aitest

自然语言 Markdown 用例 → 逐步 LLM 规划 Playwright 代码 → 白名单执行 → 成功后写入 `generated/` → pytest HTML 报告。

## 目录结构

```text
ui-aitest/
├── cases/                      # Markdown 用例
├── demo/login.html             # 本地演示登录页
├── generated/                  # generate 成功后覆盖写入的可重放脚本
├── ui/                         # 解析 / 规划 / 执行
│   ├── code_executor.py        # Playwright 代码白名单执行
│   ├── script_assembler.py     # 拼装 generated/<case_id>.py
│   ├── planner.py              # LLM 逐步规划
│   └── runner.py               # generate / regress 编排
├── utils/                      # 日志与产物
├── tests/                      # 单元测试 + UI 用例入口
├── reports/                    # pytest-html
├── artifacts/                  # 失败截图与 steps.jsonl
├── logs/                       # ui-test.log
├── config.py
├── conftest.py
└── .env.example
```

## 环境

- Python 3.10+
- 安装：

```powershell
cd e:\0420\ui-aitest
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
# 官方 CDN 很慢时用国内镜像（约 190MB，需几分钟）：
$env:PLAYWRIGHT_DOWNLOAD_HOST = "https://npmmirror.com/mirrors/playwright"
playwright install chromium
```

若不想下载浏览器：本机已装 Google Chrome 时，在 `.env` 设 `BROWSER_CHANNEL=chrome` 即可跳过 `playwright install`。

复制 `.env.example` 为 `.env`，填写：

- `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`（generate 模式需要；勿把 Key 提交到仓库）
- `BASE_URL`（可空，默认打开 `demo/login.html`）
- `HEADLESS=true|false`
- `BROWSER_CHANNEL=` 或 `chrome`
- `RUN_MODE=generate|regress`（见下）
- `STEP_WAIT_MS=2000`（每步执行前等待）
- `CODE_RETRY=1`（代码执行失败带错重试次数）
- `CASES_DIR=`（可选，绝对路径；用于只跑生成目录，避免误扫 `cases/` 下手写样例。联调时由功能用例生成器子进程注入，例如 `cases/_generated/<job_id>/`）

## 运行模式

| `RUN_MODE` | 行为 |
|---|---|
| `generate` | 每步：DOM → LLM 生成 **sync** Playwright 代码 → 规范化（剥 `await`）+ 白名单校验 → exec；非法名字/`re`/残留 await 会拒绝并按 `CODE_RETRY` 重试；全部成功后覆盖写 `generated/<case_id>.py` |
| `regress` | **不调用 LLM**，直接加载并执行已有 `generated/<case_id>.py` |

失败时不会覆盖旧的 `generated/` 脚本；执行失败可按 `CODE_RETRY` 带错重试。

## 编写用例

见 `cases/login_demo.md`：一级标题为名称；文首可写 `id` / `base_url`；`## 场景说明` 给人看；`## 步骤` 有序列表为执行依据。步骤用自然语言即可（如「省份选择浙江省」「在登录页密码框输入 123456」）。

`base_url` 支持 `${BASE_URL}` 以及嵌入路由，例如 `${BASE_URL}#/login?type=register`（执行前展开为绝对 URL）。注册类用例建议直接以此为入口，第一步确认「注册」Tab；或从首页写「点击「免费注册」」。不要只写「打开注册页面」。注册成功请断言稳定后果（已切登录 Tab / 手机号回填），不要单独等短时 Toast。

引擎侧稳定性（方案 B）：快照只收可见控件；执行前自动为 `get_by_placeholder` 补 `exact=True`；下拉由 planner 规则要求「打开 + 点选项」。无需在用例里写 Playwright。

日志与产物：`logs/ui-test.log`（含 prompt/生成代码）；失败步骤截图与 `steps.jsonl` 在 `artifacts/`。pytest-html 在 `-s` 下可能显示 `No log output captured`，以上述目录为准。

## 运行

```powershell
# 单元测试（不需要 LLM / 浏览器）
pytest tests/test_case_parser.py tests/test_actions_schema.py tests/test_planner.py `
  tests/test_code_executor.py tests/test_script_assembler.py tests/test_runner_modes.py -v

# UI 闭环（generate：需 LLM_API_KEY；regress：需已有 generated/）
# .env 中设 RUN_MODE=generate 或 regress
pytest tests/test_ui_cases.py -v -s
```

日志：`logs/ui-test.log`（含 prompt / DOM 摘要 / 生成代码 / 执行结果）；报告：`reports/report.html`；失败截图：`artifacts/`。

## 范围

支持逐步 LLM 代码生成、白名单执行、`generated/` 落盘与 regress 重放。不做 Web 操作台、视觉模型、YAML 用例。规格见 `docs/superpowers/specs/2026-08-06-ui-aitest-codegen-pipeline-design.md`。

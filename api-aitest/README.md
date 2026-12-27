# api-aitest

基于 **pytest + requests + pytest-html** 的 Python API 接口自动化测试脚手架，对齐仓库内 `.cursor/rules/api-testing.mdc` 规范。已对接新蜂商城真实接口约定（Header `token` + MD5 登录），并提供 `/api/v1/search` 商品搜索全场景用例，以及「注册→支付」端到端业务链路 `tests/test_order_flow.py`。

## 目录结构

```
api-aitest/
├── conftest.py          # pytest fixtures
├── config.py            # 测试配置（Base URL、路径、账号等）
├── pytest.ini           # pytest 与 HTML 报告配置
├── requirements.txt     # 依赖
├── server/              # Flow / 用例生成 / 执行 API + Web 操作页（三页签）
│   ├── app.py           # FastAPI：generate-flow / generate-testcases / execute-tests
│   └── static/index.html
├── tools/               # 场景化 Flow 校验 / 渲染 / 代码生成 / 文档解析 / 执行
│   ├── flow_schema.json
│   ├── api_doc_parser.py
│   ├── chain_doc_parser.py
│   ├── generate_flow.py
│   ├── generate_testcases.py  # Flow → 正/反/边界用例
│   ├── execute_tests.py      # 隔离执行 + HTML 报告
│   ├── validate_flow.py
│   ├── render_flow_md.py
│   ├── codegen_pytest.py
│   └── cli.py
├── utils/
│   ├── api_client.py
│   ├── assertions.py
│   ├── flow_runner.py   # 按 Flow YAML 执行场景链路
│   ├── logger.py
│   └── pytest_capture_plugin.py  # 失败时落盘请求/响应├── tests/               # 手工维护用例（生成器不会覆盖）
├── generated/           # 场景化生成产物
│   ├── flows/           # P0、F1～F6 YAML + MD
│   ├── data/fallbacks.json
│   └── tests/           # 生成的 pytest 薄封装
├── data/test_data.json
├── reports/
└── logs/
```

## 环境要求

- **Python 3.10+**（建议）
- 创建虚拟环境并安装依赖：

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 运行测试

在项目根目录 `api-aitest/` 下执行：

```powershell
pytest
```

- HTML 报告：`reports/report.html`
- 日志：`logs/api-test.log`

仅跑搜索 / 下单手工用例：

```powershell
pytest tests/test_search.py
pytest tests/test_order_flow.py -v
```

仅跑场景化生成用例（P0、F1～F6）：

```powershell
pytest generated/tests -v
# 若同时存在 test_flow_*.py 与 test_flow_all_mall.py，收集时自动忽略 all_mall，避免场景重复
```

## 场景化 Flow / Case 生成

依据 `docs/newbee/api.md` 与 `docs/newbee/mall-api-flow-full.md`，通过 Cursor Skill `generate-api-scenarios` + 本目录脚本：

1. 先写 **Flow YAML**（场景说明、步骤编号、依赖、断言、兜底）
2. 再渲染 **Markdown**、生成 **pytest**

```powershell
cd api-aitest
python -m tools.cli validate
python -m tools.cli render
python -m tools.cli codegen
python -m tools.cli all
```

公共兜底：`generated/data/fallbacks.json`（如下单取不到地址时使用兜底收货地址）。

**合集（批量入口）：** `generated/flows/all-mall-flows.yaml` 合并了 P0、F1～F6。存在合集时，`validate` / `render` / `codegen` 默认只处理该文件。

```powershell
python -m tools.cli merge     # 把单场景 yaml 合并为 all-mall-flows.yaml
python -m tools.cli all       # 校验合集 → 渲染 MD → 生成 pytest（含批量 test_flow_all_mall.py）
pytest generated/tests/test_flow_all_mall.py -v   # 一次跑完全部场景
```

设计规格：`docs/superpowers/specs/2026-08-05-api-scenario-generator-design.md`

## Flow / 用例生成 / 执行 API / Web 界面

同一 Web 页（三页签）提供：

1. **生成 Flow**：`POST /api/generate-flow` — 接口文档 + 链路文档 → YAML Flow  
2. **生成用例**：`POST /api/generate-testcases` — 已有 Flow → 正向 / 反向 / 边界 pytest  
3. **执行测试**：`POST /api/execute-tests` — 上传或选择用例 → 隔离执行 → HTML 报告

### 启动

```powershell
cd api-aitest
.venv\Scripts\activate
pip install -r requirements.txt
python -m server
```

- Web 操作页：http://127.0.0.1:8765/（页签：生成 Flow / 生成用例 / 执行测试）
- 健康检查：http://127.0.0.1:8765/api/health
- OpenAPI 文档：http://127.0.0.1:8765/docs

### 接口：生成 Flow

`POST /api/generate-flow`

| 入参 | 必填 | 说明 |
|------|------|------|
| `api_doc` | 是 | **上传文件**：接口文档（OpenAPI / Postman / YAML / JSON / MD） |
| `chain_doc` | 是 | **上传文件**：链路/流程文档 |
| `prompt` | 否 | 额外生成提示词（form 字段） |
| `project_name` | 否 | 项目名，用于命名输出文件 |
| `version` | 否 | 版本号 |

请求类型：`multipart/form-data`。

出参：`flow_file_path`、`flow_file_name`、`download_url`、`project_name`、`version`、`created_at`（及 `scenario_ids` / `warnings`）。

下载：`GET /api/download-flow/{flow_file_name}`。Flow 默认写入 `generated/flows/`。

```powershell
curl -X POST http://127.0.0.1:8765/api/generate-flow `
  -F "api_doc=@E:\0420\docs\newbee\api.md" `
  -F "chain_doc=@E:\0420\docs\newbee\mall-api-flow-full.md" `
  -F "project_name=newbee-mall" `
  -F "version=1.0.0"
```

### 接口：生成测试用例

`POST /api/generate-testcases`

| 入参 | 必填 | 说明 |
|------|------|------|
| `flow_file` | 二选一 | Flow 路径（如 `P0-register-login.yaml` 或 `generated/flows/...`） |
| `flow_upload` | 二选一 | 直接上传 Flow YAML/JSON |
| `prompt` | 否 | 额外生成指令（特殊场景、数据要求） |
| `project_name` | 否 | 项目名称（回传） |
| `version` | 否 | 版本号（回传） |

出参：`test_cases_path`、`test_cases_count`、`project_name`、`version`（及 `happy_count` / `negative_count` / `boundary_count` / `generated_files`）。

- 正向：复用 `tools.codegen_pytest` → `generated/tests/test_flow_*.py`  
- 反向 / 边界：按 Flow 步骤字段生成 → `test_flow_*_variants.py` + `generated/data/cases_*.json`  
- 列表：`GET /api/list-flows`；下载：`GET /api/download-testcase/{filename}`

```powershell
curl -X POST http://127.0.0.1:8765/api/generate-testcases `
  -F "flow_file=P0-register-login.yaml" `
  -F "project_name=newbee-mall" `
  -F "version=1.0.0"
```

CLI 等价：

```powershell
python -m tools.generate_testcases generated/flows/P0-register-login.yaml --project-name newbee-mall
```

### 接口：执行测试

`POST /api/execute-tests`

| 入参 | 必填 | 说明 |
|------|------|------|
| `test_case_file` | 二选一 | 上传用例（`.py` / `.zip`） |
| `test_case_path` | 二选一 | 项目内路径，如 `generated/tests/test_flow_p0.py` |
| `test_data` | 否 | 额外测试数据文件（json/yaml） |
| `test_data_json` | 否 | 额外测试数据 JSON 字符串 |
| `parallel` | 否 | 是否并行，默认 `false`（需 `pytest-xdist`） |
| `environment` | 否 | `dev` / `staging` / `prod`，默认 `dev` |
| `base_url` | 否 | 覆盖环境默认 Base URL |
| `timeout` | 否 | 整次执行超时秒数，默认 `600` |
| `framework` | 否 | 强制 `pytest` / `unittest`（默认自动检测） |

出参：`report_path`、`report_url`、`summary`（total/passed/failed/skipped/error/duration_seconds）、`execution_time`，以及 `run_id` / `log_url` / `artifacts_dir`。

- 每次执行写入独立目录：`reports/runs/<run_id>/`（报告、日志、junit、失败请求附件）
- 失败时落盘 `*_exchange.json`（请求/响应）；API 测试无浏览器截图，附说明占位文件
- 报告访问：`GET /api/reports/{run_id}/report.html`；用例列表：`GET /api/list-tests`

```powershell
curl -X POST http://127.0.0.1:8765/api/execute-tests `
  -F "test_case_path=generated/tests/test_flow_p0.py" `
  -F "environment=dev" `
  -F "parallel=false" `
  -F "timeout=120"
```

## 新蜂认证与搜索用例

1. 修改 `config.py`：`BASE_URL`、`USERNAME` / `PASSWORD`（客户端自动 MD5 并以 Header `token` 鉴权）
2. `TestSearch` 覆盖正常 / 参数 / 权限 / 业务场景；期望码见 `data/test_data.json`

## 规范说明

对齐 `.cursor/rules/api-testing.mdc`：`test_模块名.py` / `Test模块名` / `test_场景描述`。

**Fixtures：** `api_client` / `auth_client` / `user_credentials` / `test_data`

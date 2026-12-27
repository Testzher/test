# api-aitest 接口自动化测试脚手架 — 设计规格

| 项 | 内容 |
|---|---|
| 日期 | 2026-08-04 |
| 状态 | 已实现 |
| 路径 | `e:\0420\api-aitest\` |
| 方案 | 规范对齐脚手架（方案 1） |

## 1. 目标与成功标准

构建可复用的 Python API 自动化测试脚手架，对齐 `.cursor/rules/api-testing.mdc`，满足：

1. 完整项目结构
2. 封装 API 客户端，支持 Bearer Token 登录认证
3. 使用 pytest fixtures 管理测试数据
4. 支持生成 HTML 测试报告（pytest-html）
5. 支持参数化测试
6. 包含日志记录

**成功标准：**

- 安装依赖后可执行 `pytest`，产出 HTML 报告与日志文件
- 首版用例以 skip 占位，不依赖真实外部服务即可跑通流程
- 接真实业务时，主要修改 `config`、去掉 skip、补齐接口路径与断言期望值

**明确不在首版范围：**

- 对接真实业务 API 或公共示例服务
- 内置 mock 服务 / `responses` 假响应
- `test_order.py` 及其他业务模块
- CI 流水线、Allure、数据库校验

## 2. 约束与决策

| 决策点 | 选择 |
|---|---|
| 定位 | 通用脚手架，后续再接业务 |
| 认证 | Bearer Token（`Authorization: Bearer <token>`） |
| 示例接口 | 仅客户端 + 用例骨架，默认 skip |
| 首版测试模块 | 仅 `tests/test_user.py` |
| 测试栈 | pytest + requests + pytest-html |
| 日志 | 标准库 `logging`（控制台 + 文件） |
| 配置 | `config.py` 占位值（可后续扩展环境变量） |

## 3. 项目结构

```
api-aitest/
├── conftest.py
├── config.py
├── pytest.ini
├── requirements.txt
├── README.md
├── utils/
│   ├── api_client.py
│   ├── assertions.py
│   └── logger.py
├── tests/
│   └── test_user.py
├── data/
│   └── test_data.json
├── reports/          # HTML 报告输出；产物不入库
└── logs/             # 运行日志；产物不入库
```

**职责边界：**

- `config`：配置，不发请求
- `ApiClient`：HTTP 与认证
- `assertions`：断言辅助，不发请求
- `logger`：日志初始化与脱敏约定
- `conftest`：组装 fixtures
- `tests`：场景编排，不直接拼底层 URL / Header

## 4. 组件设计

### 4.1 `config.py`

提供：

- `BASE_URL`（占位，如 `https://api.example.com`）
- `TIMEOUT`
- `LOGIN_PATH`（占位，如 `/api/login`）
- `USER_INFO_PATH`（占位，如 `/api/user/info`）
- 测试账号 `USERNAME` / `PASSWORD`（占位）
- `TOKEN_JSON_PATH`：登录响应中 token 的字段路径（默认 `"token"`；若业务为 `data.token` 则改为 `"data.token"`）
- 报告与日志路径常量

### 4.2 `utils/api_client.py`

- 基于 `requests.Session`
- `login(username, password)`：请求登录接口；按 `config.TOKEN_JSON_PATH`（默认顶层字段 `token`）解析 token，设置 `Authorization: Bearer <token>`
- `get` / `post` / `put` / `delete`：统一入口，自动带认证头，记录方法、URL、状态码、耗时
- 支持未登录请求（权限类用例）
- 超时、连接错误转为可读异常并写日志
- Token / 密码在日志中脱敏（例如只保留前后各 2 位或固定掩码）

### 4.3 `utils/assertions.py`

提供至少：

- 断言 HTTP 状态码
- 断言响应 JSON 结构（关键字段存在）
- 断言关键字段值
- 断言错误信息（文案或错误码字段）

### 4.4 `utils/logger.py`

- 初始化根/模块 logger
- 控制台 + `logs/api-test.log`
- 日志级别默认 INFO，可在 `config` 调整

### 4.5 `conftest.py`

- `api_client`：未登录客户端
- `auth_client`：基于 `api_client` 的登录客户端（真实登录逻辑保留；因用例 skip，首版可不被实际调用到网络）
- `user_credentials`：从配置或 `test_data.json` 取账号
- `test_data`：加载 `data/test_data.json`

### 4.6 `tests/test_user.py`

- 类名：`TestUser`
- 方法命名：`test_场景描述`
- 使用 `@pytest.mark.parametrize`，数据来自 JSON
- 覆盖意图（骨架，默认 skip）：
  - 正常：正确参数登录 / 获取用户信息
  - 参数验证：缺失参数、错误密码等
  - 权限：未登录访问需认证接口
  - 业务状态：可放 1 个占位场景（如用户状态异常），标明待业务确认
- 类或方法级 `@pytest.mark.skip(reason="待接入真实接口")`

### 4.7 报告与运行

- `pytest.ini`：`addopts` 含 `--html=reports/report.html --self-contained-html`
- `requirements.txt`：`pytest`、`requests`、`pytest-html`
- README 说明：安装、运行、如何改 `config`、如何去掉 skip

## 5. 数据流（接入真实接口后）

1. Fixture 创建 `ApiClient`
2. 需登录用例通过 `login` 或 `auth_client` 注入 Bearer Token
3. 业务请求走统一封装
4. `assertions` 校验状态码、结构、字段、错误信息
5. 日志写入控制台与文件；HTML 报告写入 `reports/`

## 6. 错误处理

| 场景 | 行为 |
|---|---|
| 超时 / 连接失败 | Client 记录日志并抛出带上下文的异常 |
| HTTP 业务失败 | 不断言层吞掉；由 assertions / 用例断言 |
| 断言失败 | 使用 pytest 失败信息；可选附带响应摘要 |
| 敏感字段 | 日志脱敏，禁止明文打印密码与完整 token |

## 7. 测试策略（脚手架本身）

首版不强制单独的单元测试工程；以「可运行的 skip 骨架 + README 验收步骤」为准：

1. `pip install -r requirements.txt`
2. `pytest` 可执行，用例显示 skipped
3. 生成 `reports/report.html` 与 `logs/api-test.log`

## 8. 后续扩展（非首版）

- 去掉 skip，对接真实 Base URL
- 增加 `test_order.py` 等模块
- 配置改为环境变量 / `.env`
- 可选 mock 开关或 CI 集成

## 9. 实现顺序建议

1. 目录与 `requirements.txt` / `pytest.ini` / `config.py`
2. `logger` → `api_client` → `assertions`
3. `data/test_data.json` + `conftest.py`
4. `test_user.py`（参数化 + skip）
5. `README.md` 与本地跑通验证

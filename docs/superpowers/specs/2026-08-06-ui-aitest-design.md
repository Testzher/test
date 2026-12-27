# ui-aitest 自然语言 UI 自动化 — 设计规格

| 项 | 内容 |
|---|---|
| 日期 | 2026-08-06 |
| 状态 | 已实现（一期） |
| 路径 | `e:\0420\ui-aitest\` |
| 方案 | 逐步 LLM 规划 + Playwright 执行（方案一） |

## 1. 目标与成功标准

构建通用 Web UI 自动化项目：用户用 **Markdown** 编写自然语言测试用例，框架通过 **大模型 API** 将每步意图转为结构化动作，再用 **Playwright** 驱动浏览器执行，并由 **pytest** 批量收集与报告。

**成功标准（一期可验收）：**

1. 能编写 Markdown 用例并被 pytest 从 `cases/**/*.md` 收集
2. 配置好 LLM 后，登录类步骤（填写、点击）+ 断言类步骤能在示例页跑通
3. 失败时产出截图；运行产出 pytest-html 报告与步骤日志

**明确不在一期范围：**

- Web 操作台 / FastAPI 服务（对比 `api-aitest` 的 `server/`）
- 视觉模型（纯截图点选）
- 多浏览器矩阵、移动端、iframe / 复杂 Shadow DOM 专项
- 用例自动生成、录制回放
- YAML 用例格式
- 并行多浏览器会话池、规则引擎加速缓存

## 2. 约束与决策

| 决策点 | 选择 |
|---|---|
| 测试对象 | 通用 Web（任意 `base_url`），不绑死单一业务系统 |
| NL 理解 | 大模型 API（OpenAI 兼容：`LLM_BASE_URL` + `LLM_API_KEY` + `LLM_MODEL`） |
| 执行入口 | Markdown 用例文件 + pytest 批量执行 |
| 用例格式 | 混合：场景说明（自然语言）+ 有序步骤列表；**执行以步骤为准** |
| 浏览器 | Playwright（Python） |
| 规划策略 | **逐步**：每步「NL + 当前页面精简快照」→ LLM → 动作 JSON → 执行 |
| MVP 能力 | 登录类操作 + 断言 + 失败截图 + 步骤日志 + HTML 报告 |
| 语言 / 栈 | Python 3.10+、pytest、pytest-html、playwright、httpx/openai 兼容客户端 |

## 3. 架构

```text
用例 Markdown
    → pytest 收集并驱动
        → BrowserSession（Playwright 打开 base_url）
            → 对每个 step：
                1. 采集页面快照（精简 a11y / 关键 DOM）
                2. LLM Planner：自然语言步骤 → 结构化动作 JSON
                3. Action Executor：校验 schema 后执行 fill/click/assert 等
                4. 记录日志；失败则截图并失败该用例
    → pytest-html + artifacts（截图 / 步骤日志）
```

**原则：**

- **规划与执行分离**：LLM 只产出动作，不直接操作浏览器；Playwright 只执行已校验的动作。
- **逐步闭环**：每步重新采集页面，适应跳转与动态渲染。
- **配置外置**：`base_url`、模型、浏览器选项来自 `config` / `.env`，不硬编码进框架逻辑。

## 4. 项目结构

```text
ui-aitest/
├── README.md
├── requirements.txt
├── pytest.ini
├── .env.example
├── config.py
├── conftest.py
├── cases/
│   └── login_demo.md
├── demo/
│   └── login.html              # 可选本地静态登录页，便于无 Key 外的演示依赖可控
├── ui/
│   ├── snapshot.py             # 页面精简快照
│   ├── planner.py              # NL + 快照 → 动作 JSON
│   ├── actions.py              # schema 校验 + Playwright 执行
│   ├── runner.py               # 单用例逐步编排
│   ├── case_parser.py          # Markdown 用例解析
│   └── llm_client.py           # OpenAI 兼容 HTTP 客户端
├── utils/
│   ├── logger.py
│   └── report_artifacts.py
├── tests/
│   ├── test_ui_cases.py        # 扫描 cases/，参数化跑 runner
│   └── test_case_parser.py     # 解析器单元测试
├── reports/
├── artifacts/
└── logs/
```

**职责边界：**

| 模块 | 做什么 | 不做什么 |
|------|--------|----------|
| `case_parser` | Markdown → 结构化用例对象 | 不调浏览器 / LLM |
| `planner` | NL + 快照 → 动作 JSON | 不操作浏览器 |
| `actions` | 校验并执行动作 | 不调 LLM |
| `runner` | 编排单用例生命周期 | 不写 pytest 报告插件细节 |
| `test_ui_cases` | 发现用例、驱动 runner、暴露失败 | 不含业务选择器硬编码 |

## 5. 用例格式（Markdown）

示例 `cases/login_demo.md`：

```markdown
# 后台登录

id: login_demo
base_url: ${BASE_URL}

## 场景说明

打开登录页，使用 admin/123456 登录，并确认进入后台首页。

## 步骤

1. 在用户名输入框输入 admin
2. 在密码输入框输入 123456
3. 点击登录按钮
4. 断言：页面应出现欢迎文案或进入仪表盘
```

**约定：**

- 一级标题 = 用例名称
- 文首可选元数据行：`id`、`base_url`（`${BASE_URL}` 由 `config` 解析）
- `## 场景说明`：给人阅读；可作 LLM 场景上下文；**不直接当作步骤执行**
- `## 步骤`：有序列表为执行依据；每项一句自然语言
- 一期解析器只识别上述结构；扫描路径为 `cases/**/*.md`

## 6. 动作模型

LLM 输出必须符合固定 JSON schema。一期支持的 `type`：

| type | 含义 | 关键字段 |
|------|------|----------|
| `goto` | 打开路径或 URL | `url` |
| `fill` | 填写输入框 | `target`、`value`、可选 `selector` |
| `click` | 点击 | `target`、可选 `selector` |
| `assert_text` | 页面可见文本包含 | `text` |
| `assert_url` | URL 等于或包含 | `url` 或 `contains` |
| `wait` | 显式等待（慎用） | `ms` 或 `text` |

**元素定位策略：**

1. 优先使用模型给出的 `selector`（若可定位到唯一元素）
2. 否则按 `target` 在快照中启发式匹配（role / name / placeholder / label / 可见文本）
3. 仍失败则该步失败并截图，不静默跳过

**单步规划输入：** 当前步骤 NL + 精简页面快照 +（可选）场景说明摘要。  
**单步规划输出：** 单个动作对象（一期默认一步一动作；若模型返回数组则只取第一个并记警告日志）。

## 7. 数据流、错误处理与报告

### 7.1 单步数据流

```text
step NL + snapshot (+ description 可选)
  → LLM → Action JSON
  → schema 校验
  → Playwright 执行
  → 成功：写步骤日志，进入下一步
  → 失败：截图 + 记录动作/快照摘要 → 用例失败
```

### 7.2 错误处理

| 情况 | 行为 |
|------|------|
| LLM 返回非法 JSON / 缺字段 | 重试 1 次；仍失败则该步失败 |
| 选择器找不到 / 超时 | 失败并截图 |
| 断言不通过 | 失败并截图，记录期望与实际 |
| LLM API 不可用 | 用例 error，提示检查 `.env` / 网络 |
| 动作后页面未稳定 | 短等待后进入下一步快照；不做无界重试 |

### 7.3 报告与产物

- HTML：`reports/report.html`（pytest-html）
- 失败截图与逐步 `steps.jsonl`：`artifacts/<run_id>/`
- 日志：`logs/` + 控制台

### 7.4 配置

`.env` / `.env.example` 至少包含：

- `LLM_BASE_URL`
- `LLM_API_KEY`
- `LLM_MODEL`
- `BASE_URL`
- `HEADLESS`（默认 `true`；本地调试可 `false`）

由 `config.py` 统一读取。

## 8. 测试策略

| 层级 | 内容 |
|------|------|
| 单元 | Markdown 解析；动作 schema 校验；启发式匹配（假快照） |
| 集成 | 无 `LLM_API_KEY` 时相关用例 skip；有 Key 时跑 `cases/login_demo.md` |
| 演示依赖 | 提供 `demo/login.html`，可用本地静态服务或 `file://` / Playwright 打开本地路径，避免强依赖外部站点可用性 |

## 9. 与 api-aitest 的关系

- 并列项目，共享「pytest + HTML 报告 + 配置外置」习惯
- 一期 **不** 复制 `server/` Web 台；UI 侧入口以 Markdown + pytest 为主
- 命名与产物目录风格对齐（`reports/`、`logs/`、`artifacts/`），便于同一工作区协作

## 10. 验收清单

- [ ] `pip install -r requirements.txt` 且 `playwright install` 后可运行
- [ ] `pytest tests/test_case_parser.py` 通过
- [ ] 配置 LLM 与 `BASE_URL`（或 demo 页）后，`pytest tests/test_ui_cases.py -v` 能执行登录 + 断言示例
- [ ] 故意失败步骤可在 `artifacts/` 看到截图，`reports/report.html` 可打开

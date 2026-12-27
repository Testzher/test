# `/api/v1/search` 商品搜索接口自动化用例 — 设计规格

| 项 | 内容 |
|---|---|
| 日期 | 2026-08-05 |
| 状态 | 待实现 |
| 路径 | `e:\0420\api-aitest\` |
| 接口文档 | `docs/newbee/api.md`（OpenAPI） |
| 方案 | 扩展现有脚手架（方案 1） |

## 1. 目标与成功标准

在 `api-aitest` 中为新蜂商城 **`GET /api/v1/search`** 编写可对接真实环境的自动化用例，覆盖规范四类场景，并按实际探测结果固化断言。

**成功标准：**

1. 正常场景：有效登录态 + 合法参数 → `resultCode=2000`，响应含分页结构与商品字段
2. 参数验证：缺失/错误类型/边界值 → 期望值以探测结果写入 `data/test_data.json`
3. 权限验证：未登录、无效 token、过期/登出后 token → 期望业务错误码（文档参考 `4100`/`4102`，以探测为准）
4. 业务逻辑：无匹配结果、分类过滤、排序、不存在分类等状态均有对应用例
5. 在 `api-aitest/` 下执行 `pytest tests/test_search.py` 可请求真实服务并产出 HTML 报告

**明确不在本次范围：**

- 重写全部 `test_user.py` 业务语义（仅做客户端变更所需的最小兼容）
- 新建独立 Search 客户端或 mock 服务
- 造数（管理员/锁定用户），除非环境已有且探测确认「无权限」行为
- CI / Allure / 数据库直连校验

## 2. 约束与已确认决策

| 决策点 | 选择 |
|---|---|
| 认证模型 | **按需登录**：未登录 / 无效 / 过期 token 应失败（用户选 B） |
| 落地方式 | **对接真实环境可立即跑通**（用户选 A） |
| 缺失参数期望 | **以实际接口响应为准**：先探测再固化（用户选 C） |
| 实现方案 | **扩展现有脚手架**（用户选方案 1） |
| 认证 Header | 新蜂约定：Header 字段名 `token`（32 位字符串），**不再**使用 `Authorization: Bearer` |
| 登录请求体 | `loginName` + `passwordMd5`（原始密码 MD5 小写 32 位） |
| 业务成功码 | `resultCode == 2000`（HTTP 多为 200，以业务码为准） |
| 断言优先级 | HTTP 状态码 + `resultCode` + 关键结构/字段 + `message`（失败场景） |

## 3. 接口契约（来自文档）

- **方法/路径**：`GET /api/v1/search`
- **Query（文档均标可选）**：
  - `keyword`：搜索关键字（string）
  - `goodsCategoryId`：三级分类 id（int64）
  - `firstCategoryId`：一级分类 id（int64）
  - `orderBy`：排序（string；商品列表文档示例含 `price` / `price_desc` / `new`）
  - `pageNumber`：页码（int32）
- **Header**：`token`（本次按**必填有效**处理）
- **成功响应**：`Result«PageResult«List«NewBeeMallSearchGoodsVO»»»`
  - 顶层：`resultCode`、`message`、`data`
  - `data`：`list`、`currPage`、`pageSize`、`totalCount`、`totalPage`
  - 列表项：`goodsId`、`goodsName`、`goodsIntro`、`goodsCoverImg`、`sellingPrice`

## 4. 架构与改动边界

```
api-aitest/
├── config.py                 # 增 SEARCH_PATH；修正登录/TOKEN 路径与账号约定
├── utils/
│   ├── api_client.py         # MD5 登录；Header token；可选 search 辅助方法
│   └── assertions.py         # 增 assert_result_code（及必要时 message 键兼容）
├── data/
│   └── test_data.json        # 增 search_* 用例数据（探测后固化期望）
├── tests/
│   └── test_search.py        # 新增 TestSearch（本次主交付）
└── conftest.py               # 必要时增 expired_token / 无鉴客户端 fixture
```

**职责：**

- `tests/test_search.py`：场景编排，不直接拼 URL/鉴权细节
- `ApiClient`：HTTP、登录取 token、挂载 `token` Header
- `assertions`：统一断言，不发请求
- `test_data.json`：参数化输入与探测后的期望码/文案

## 5. 客户端适配设计

### 5.1 登录

- `POST` `LOGIN_PATH`（默认 `/api/v1/user/login`）
- Body：`{"loginName": <USERNAME>, "passwordMd5": <md5(PASSWORD)>}`
- 成功时从 `TOKEN_JSON_PATH`（默认 `data`）取出 token，写入 `self.session.headers["token"]`
- 移除或停止写入 `Authorization: Bearer ...`（与新蜂文档一致）

### 5.2 登出（用于「Token 过期/失效」）

- 调用 `POST /api/v1/user/logout`（带当前 token）使服务端失效该 token
- 客户端可保留旧 token 字符串再请求 search，用于「过期/失效」用例
- 若登出后行为与「无效 token」一致，用例仍分开命名，断言可相同（以探测为准）

### 5.3 配置项（`config.py`）

| 配置 | 用途 |
|---|---|
| `BASE_URL` | 默认 `http://localhost:28019` |
| `LOGIN_PATH` | `/api/v1/user/login` |
| `LOGOUT_PATH` | `/api/v1/user/logout`（新增） |
| `SEARCH_PATH` | `/api/v1/search`（新增） |
| `TOKEN_JSON_PATH` | `data` |
| `USERNAME` / `PASSWORD` | 真实可登录测试账号（明文密码，客户端内 MD5） |

## 6. 断言设计

在现有断言上增加：

- `assert_result_code(response, expected: int)`：校验 `resultCode`
- `assert_error_message`：默认消息键改为兼容新蜂 `message`（可保留参数覆盖旧 `msg`）

成功搜索额外校验：

- 顶层键：`resultCode`、`message`、`data`
- `data` 分页键：`list`、`currPage`、`pageSize`、`totalCount`、`totalPage`
- 若 `list` 非空：抽查首条含 `goodsId`、`goodsName`、`sellingPrice` 等

## 7. 用例设计（`TestSearch`）

文件：`tests/test_search.py`，类名：`TestSearch`，方法名：`test_<场景>`。  
**不默认 skip**；服务不可达时失败并暴露错误，不静默跳过。

### 7.1 正常场景

| 方法/用例 id | 前置 | 请求要点 | 期望（默认，可被探测覆盖） |
|---|---|---|---|
| `test_search_with_valid_keyword` | 已登录 | `keyword` 为环境中可命中的词 | `resultCode=2000`，结构完整；有结果时字段齐全 |
| `test_search_with_keyword_and_category` | 已登录 | keyword + 有效分类 id（探测/数据文件提供） | `2000` |
| `test_search_with_order_by` | 已登录 | keyword + `orderBy`（如 `price`/`new`） | `2000`；列表可比较排序趋势（有数据时） |

### 7.2 参数验证

| 场景 | 请求要点 | 期望策略 |
|---|---|---|
| 缺失 keyword（仅 token / 空 query） | 不传 `keyword` | **探测固化** `expected_result_code` |
| 错误类型 | `pageNumber=abc`、`goodsCategoryId=not_int` | 探测固化（可能 4000/5001 或框架转换失败） |
| 边界值 | `pageNumber=0`、`1`、极大值；超长 `keyword`；空字符串 keyword | 探测固化 |

参数用例优先用 `@pytest.mark.parametrize` + `test_data.json` 中 `search_param_cases`。

### 7.3 权限验证

| 场景 | 做法 | 期望策略 |
|---|---|---|
| 未登录 | 无 `token` Header 调 search | 探测固化（文档参考 `4100`） |
| 无效 token | `token=invalid_token_xxx` 或非 32 位乱码 | 探测固化（参考 `4100`） |
| Token 过期/失效 | 登录 → logout → 用旧 token 调 search | 探测固化（参考 `4100`/`4102`） |
| 无权限 | **仅当探测确认**存在可复现手段时纳入；否则不硬造，规格中标注为可选扩展 | 参考 `4003` |

说明：用户要求覆盖「无权限」时，实现计划中优先用探测确认是否可用「管理员 token 访问前台」或「锁定用户 token」复现；若环境无法复现，在 README/数据 note 中说明，不伪造假通过。

### 7.4 业务逻辑

| 场景 | 请求要点 | 期望策略 |
|---|---|---|
| 无匹配关键字 | keyword 为极不可能命中的串 | `2000` 且 `list` 为空 / `totalCount=0`（以探测为准） |
| 分类过滤 | 仅 `goodsCategoryId` 或 keyword+分类 | `2000`；有数据时结果与分类相关 |
| 不存在的分类 id | 极大/不存在 id | 探测固化（空列表或业务错误） |
| 分页 | `pageNumber=1` 与更大页 | `2000`；`currPage` 与请求一致（若服务端支持） |

## 8. 探测流程（实现必做）

在编写/固化 `test_data.json` 期望前，对 `BASE_URL` 执行探测：

1. 健康/可达性：登录是否 `2000`
2. 带有效 token 的 search（有/无 keyword、边界、非法类型）
3. 无 token / 坏 token / logout 后 token
4. 将各场景实际 `resultCode`、`message`、关键结构写入 `data/test_data.json`

若服务不可达：停止固化，实现阶段明确失败原因（连接错误），不改为默认 skip。

## 9. 测试数据约定（`search` 相关键）

`data/test_data.json` 新增（结构示意）：

```json
{
  "search_happy": {
    "keyword": "<探测命中词>",
    "expected_result_code": 2000
  },
  "search_param_cases": [
    {
      "case_id": "missing_keyword",
      "params": {},
      "expected_result_code": null,
      "note": "探测后填写"
    }
  ],
  "search_auth_cases": [
    {
      "case_id": "no_token",
      "expected_result_code": null
    }
  ],
  "search_business_cases": [
    {
      "case_id": "no_match",
      "keyword": "__no_such_goods_xyz__",
      "expected_result_code": 2000,
      "expect_empty_list": true
    }
  ]
}
```

`null` 期望在探测完成后必须替换为具体整数，规格自检不允许残留「待定」用于最终交付态。

## 10. 错误处理与稳定性

- 请求超时沿用 `TIMEOUT`
- 断言失败信息包含 `resultCode`、截断后的 body，便于排障
- 日志：记录 method/url/status；token 脱敏
- 不依赖执行顺序：每个用例自备登录态或明确无登录态

## 11. 验收清单

- [ ] `ApiClient` 使用 `token` Header + MD5 登录，可成功登录
- [ ] `tests/test_search.py` 覆盖正常 / 参数 / 权限 / 业务四类
- [ ] `test_data.json` 中 search 期望均已探测固化（无 null）
- [ ] `pytest tests/test_search.py` 对真实服务执行并生成报告
- [ ] README 补充搜索用例与 NewBee 认证说明

## 12. 规格自检记录

| 检查项 | 结果 |
|---|---|
| 占位符 | 探测前允许 `null`；交付前必须消除（见 §8/§9） |
| 内部一致性 | 认证模型 B + 客户端 A + 探测 C + 方案 1 一致 |
| 范围 | 单接口搜索 + 必要客户端适配，可单计划覆盖 |
| 模糊性 | 「无权限」标为探测可选；缺失参数以探测为准，已写明 |

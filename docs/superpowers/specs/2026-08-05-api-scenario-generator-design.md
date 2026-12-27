# 接口场景化 Flow / Case 生成能力 — 设计规格

> 日期：2026-08-05  
> 状态：已定稿（用户确认方案 1，并要求直接落地生成）

## 1. 目标

基于 `docs/newbee/api.md`（OpenAPI）与 `docs/newbee/mall-api-flow-full.md`（业务链路），提供可复用生成能力：

1. **先**生成接口场景化 Flow（YAML 权威源 + Markdown 人读副本）
2. **再**生成场景化 pytest case
3. Flow 至少包含：场景说明、带步骤编号的接口链路、参数依赖、逐步断言、依赖缺失时的兜底数据

首期覆盖前台场景：**P0、F1～F6**（不含后台 manage-api 作为独立场景；F5-C 依赖后台的步骤标记 `need_admin` / skip）。

## 2. 架构（方案 1）

```
api.md + mall-api-flow-full.md
        → Skill（语义编排，写 YAML）
        → tools.validate_flow（schema 校验）
        → tools.render_flow_md（YAML → MD）
        → tools.codegen_pytest（YAML → pytest 薄封装）
        → utils.flow_runner（运行时按 YAML 执行）
输出全部落在 api-aitest/generated/，不覆盖 tests/ 手工用例
```

原则：

- YAML = 权威源；MD = 人读；pytest = 由 YAML 驱动
- Skill 负责语义；脚本负责正确性与落盘
- 现有 `tests/test_order_flow.py` 等仅作对照

## 3. 目录结构

```
.cursor/skills/generate-api-scenarios/SKILL.md

api-aitest/
├── tools/
│   ├── __init__.py
│   ├── flow_schema.json
│   ├── validate_flow.py
│   ├── render_flow_md.py
│   ├── codegen_pytest.py
│   └── cli.py                 # python -m tools.cli all|validate|render|codegen
├── utils/
│   └── flow_runner.py         # 运行时执行器
├── generated/
│   ├── flows/                 # *.yaml + 渲染出的 *.md
│   ├── data/fallbacks.json
│   └── tests/                 # 生成的 pytest
└── README.md                  # 补充生成能力说明
```

## 4. Flow YAML 契约

必填顶层字段：

| 字段 | 含义 |
|------|------|
| `scenario_id` | 如 P0 / F1 / F2… |
| `name` | 场景名称 |
| `description` | 场景说明 |
| `preconditions` | 前置条件列表 |
| `steps` | 带 `step` 编号的接口步骤（从 1 递增） |
| `dependencies` | 参数依赖总表 |

每步必填：`step`、`name`、`method`、`path`、`auth`、`assertions`（至少含 HTTP 状态与 `resultCode`）。

可选：`request`（query/path/body）、`extracts`、`fallback`、`skip_if`、`tags`。

参数来源：`static` / `dynamic` / `derived`（如 md5）/ `context`（上下文变量名）。

兜底：`fallback.strategy` = `use_data` | `create_then_retry`；`data_ref` 指向 `generated/data/fallbacks.json`。

校验失败不得 codegen。

## 5. Markdown 渲染要求

每个 Flow MD 必须按序包含：

1. 场景说明  
2. 场景化接口链路执行步骤（带步骤号）  
3. 接口间参数依赖表  
4. 每一步断言内容  
5. 兜底数据说明  
6. 每一步前的执行步骤编号（与 YAML `step` 一致）

## 6. Skill 职责

路径：`.cursor/skills/generate-api-scenarios/SKILL.md`

触发：用户要求「生成场景化用例 / 生成接口 flow / 根据链路生成测试」等。

固定顺序：读文档 → 写/更新 YAML → validate → render → codegen → 汇报。禁止跳过 Flow 直接写 pytest；禁止改写 `tests/` 手工文件；禁止发明文档中不存在的接口。

## 7. 脚本与运行时

| 命令 | 作用 |
|------|------|
| `python -m tools.cli validate` | 校验 `generated/flows/*.yaml` |
| `python -m tools.cli render` | 渲染 MD |
| `python -m tools.cli codegen` | 生成 `generated/tests/test_flow_*.py` |
| `python -m tools.cli all` | 上述三步 |

`flow_runner`：按步骤发请求、解析 extracts、执行断言、在依赖缺失时应用 fallback。

生成用例运行：

```powershell
pytest api-aitest/generated/tests -v
```

F5-C（确认收货需后台）默认 `pytest.mark.skip` 或 `need_admin`。

## 8. 兜底数据

`generated/data/fallbacks.json` 至少包含：

- `address`：完整收货地址字段（下单取不到地址时）
- `password` / `new_password`：注册与改密明文
- `goods_count`、`pay_type`、`keyword` 等静态业务默认值

## 9. 验收标准

1. P0、F1～F6 均有对应 YAML + MD，且 MD 含约定 6 项内容  
2. `python -m tools.cli validate` 全部通过  
3. `codegen` 产出可发现的 pytest 文件  
4. Skill 文档存在且流程与本规格一致  
5. 不修改/覆盖 `api-aitest/tests/` 下现有手工用例  

## 10. 非目标（首期不做）

- 从 OpenAPI 全自动推断业务链路（链路以 `mall-api-flow-full.md` 为准）  
- 后台 manage-api 独立场景全量生成  
- 替换现有手工 `test_order_flow.py` / `test_search.py`

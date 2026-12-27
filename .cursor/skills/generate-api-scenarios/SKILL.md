---
name: generate-api-scenarios
description: 基于 OpenAPI 与业务调用链路生成接口场景化 Flow（YAML+MD）与 pytest 用例。在用户要求生成场景化用例、接口 flow、场景链路测试，或提到 mall-api-flow / 场景化 case 时使用。
---

# 生成接口场景化 Flow 与 Case

## 目标

基于 API 文档与业务调用链路，**先**生成场景化 Flow，**再**生成 pytest 场景用例。

## 输入

- `docs/newbee/api.md`（OpenAPI）
- `docs/newbee/mall-api-flow-full.md`（P0、F1～F6）
- 契约：`api-aitest/tools/flow_schema.json`
- 设计规格：`docs/superpowers/specs/2026-08-05-api-scenario-generator-design.md`

## 输出（禁止覆盖手工用例）

- **批量权威源（推荐）**：`api-aitest/generated/flows/all-mall-flows.yaml`（P0、F1～F6 合集）
- `api-aitest/generated/flows/<scenario_id>-*.yaml`（可选单场景拆分，可用 `python -m tools.cli merge` 合并）
- `api-aitest/generated/flows/*.md`
- `api-aitest/generated/tests/test_flow_*.py`（含 `test_flow_all_mall.py` 参数化批量）
- `api-aitest/generated/data/fallbacks.json`

不得修改 `api-aitest/tests/` 下现有手工文件。

## 强制流程（不可跳过）

1. **读输入文档与 schema**
2. **写/更新 Flow**（优先维护合集 `all-mall-flows.yaml`，或维护单场景后再 `merge`）
3. **校验**：在 `api-aitest/` 下执行  
   `python -m tools.cli validate`
4. **渲染 MD**：  
   `python -m tools.cli render`
5. **生成 pytest**：  
   `python -m tools.cli codegen`
6. **汇报**：场景列表、路径、校验结果、需人工确认的兜底项

校验失败必须先修 YAML，再重新 validate，禁止带着失败结果 codegen。

## Flow 必含内容

每个场景 YAML / 渲染 MD 至少包括：

1. 场景说明（`description`）
2. 场景化接口链路执行步骤（`steps`，带步骤号）
3. 接口间参数依赖以及依赖关系（`dependencies`）
4. 每一步接口 case 断言内容（`assertions`）
5. 依赖数据缺失时的兜底（`fallback` + `fallbacks.json`）
6. 每一个接口前的执行步骤编号（`step: 1, 2, 3…`）

## 规则

- 路径、方法、字段名与 OpenAPI 对齐；步骤顺序以 `mall-api-flow-full.md` 为准
- 不发明文档中不存在的接口
- 动态参数必须能追溯到 producer step 或 fallback
- F5-C（确认收货依赖后台）标记 `need_admin`，生成用例默认 skip
- 首期范围：P0、F1～F6（前台）

## 一键命令

```powershell
cd api-aitest
python -m tools.cli all
```

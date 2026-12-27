# 场景化 Flow 共享账号设计

> 日期：2026-08-05  
> 状态：已确认

## 1. 目标

- 每个测试 session 内**只注册一次**用户账号。
- F1～F6（及单跑任一场景）复用该账号的 `loginName` / `token` / 密码，便于后台按同一手机号核对地址与订单。
- F4「删除地址」步骤**默认不执行**，保留地址数据便于核对。

## 2. 行为约定（方案 A）

1. P0：负责注册 + 登录，产出共享凭证。
2. F1～F6：声明 `includes: [P0]`，YAML 中**不再**包含注册/登录步骤。
3. 单跑 `test_flow_fN`：若上下文尚无 `token`，runner **自动先执行 P0**，再执行本场景。
4. 批量 `test_flow_all_mall`：按 P0→F1→…→F6 顺序，**共享同一 `FlowContext`**；已具备 `token` 时不再重复注册。
5. P0 再次被显式执行且 ctx 已有 `token`+`loginName`：整场景视为已完成（幂等跳过）。
6. F4 删除地址步骤：`skip_if: manual`（或等价标签），runner 跳过不发请求。
7. 注册时日志打印 `register user=<loginName>`。
8. 不修改 `api-aitest/tests/` 手工用例。

## 3. 实现要点

| 组件 | 变更 |
|------|------|
| `utils/flow_runner.py` | 共享 ctx、`includes` 解析、P0 幂等、`skip_if: manual`、注册日志、登出/改密同步 ctx |
| `generated/flows/F1～F6*.yaml` | `includes: [P0]`；去掉注册登录；步骤重编号；依赖表指向 P0 |
| `generated/flows/F4-*.yaml` | 删除地址步骤加 `skip_if: manual` |
| `tools/codegen_pytest.py` + `generated/tests` | 批量/单场景注入共享 ctx |
| `python -m tools.cli merge/all` | 更新合集与 MD/pytest |

## 4. 验收

- 同一次 `pytest generated/tests/test_flow_all_mall.py` 仅出现一次 register（同一 loginName）。
- 该账号下可见地址（F4 未删）及 F1/F5 相关订单。
- `python -m tools.cli validate` 通过。

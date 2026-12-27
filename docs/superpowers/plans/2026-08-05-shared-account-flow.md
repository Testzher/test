# 共享账号 Flow 实现计划

> **面向 AI 代理的工作者：** 逐任务实现；步骤用复选框跟踪。

**目标：** 注册只执行一次，F1～F6 复用同一账号；F4 删除地址默认跳过。

**架构：** `FlowContext` 会话级共享；runner 解析 `includes: [P0]`；无 token 时先跑 P0；codegen 注入共享 ctx。

**技术栈：** pytest、PyYAML、现有 `flow_runner` / `tools.cli`

---

### 任务 1：flow_runner 单测 + 实现

**文件：**
- 创建：`api-aitest/tests/unit/test_flow_runner.py`
- 修改：`api-aitest/utils/flow_runner.py`

- [ ] 失败单测：includes 无 token 时调用 P0；有 token 不重复注册；`skip_if: manual` 不请求
- [ ] 实现共享 ctx / includes / P0 幂等 / skip manual / 注册日志
- [ ] 单测通过

### 任务 2：更新 F1～F6 YAML + F4 skip + merge

**文件：** `generated/flows/F*-*.yaml`、`P0` 描述微调、`all-mall-flows.yaml`

- [ ] F1～F6 加 `includes: [P0]`，去掉注册登录，重编号
- [ ] F4 删除地址 `skip_if: manual`
- [ ] `python -m tools.cli merge`

### 任务 3：codegen 共享 ctx + 重新生成

**文件：** `tools/codegen_pytest.py`、`generated/tests/*`

- [ ] 模板使用 `get_shared_flow_context()`
- [ ] `python -m tools.cli all`
- [ ] 跑 `test_flow_all_mall` 验证仅一次注册、同 loginName

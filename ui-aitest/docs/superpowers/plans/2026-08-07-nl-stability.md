# 自然语言稳定性（方案 B）实现计划

> **面向 AI 代理的工作者：** 逐任务实现；步骤用复选框跟踪。

**目标：** 可见快照 + placeholder exact 规范化 + Prompt 辅助，保证自然语言用例更高成功率。

**规格：** `docs/superpowers/specs/2026-08-07-nl-stability-design.md`

## 文件

| 文件 | 职责 |
|------|------|
| `ui/code_executor.py` | `normalize` 时为 `get_by_placeholder` 补 `exact=True` |
| `ui/snapshot.py` | 只采集可见节点 |
| `ui/planner.py` | Prompt 补充 exact / 可见优先 |
| `tests/test_code_executor.py` | 规范化单测 |
| `tests/test_snapshot.py` | 快照脚本含可见过滤 |
| `README.md` | 简述方案 B 行为 |

## 任务

- [x] Task 1：失败测试 `normalize` 自动 exact
- [x] Task 2：实现 AST 规范化并通过测试
- [x] Task 3：失败测试 snapshot 可见过滤
- [x] Task 4：实现 snapshot 过滤并通过测试
- [x] Task 5：更新 SYSTEM_PROMPT + README
- [x] Task 6：跑相关单元测试全绿

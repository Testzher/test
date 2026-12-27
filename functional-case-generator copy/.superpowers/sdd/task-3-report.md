# 任务 3 报告：解析功能用例 Markdown

## 状态

**已完成** — TDD 红→绿，测试通过。

## 实现摘要

| 文件 | 变更 |
|------|------|
| `src/execution/functional_case_parse.py` | 新建 `FunctionalCase`、`parse_functional_cases` |
| `tests/test_functional_case_parse.py` | 新建单用例解析测试 |

### FunctionalCase 字段

| 字段 | 说明 |
|------|------|
| `case_id` | 来自 `##### 用例ID` / `##### 用例编号` |
| `title` | 默认等于 `case_id` |
| `priority` | `##### 优先级` |
| `feature` | `##### 功能点` |
| `preconditions` | `##### 用例依赖` 或 `##### 前置条件` |
| `steps` | `##### 操作步骤` 多行，剥编号前缀 |
| `expected` | `##### 预期结果` 多行，剥编号前缀 |

### 解析规则

1. 按 `##### 用例ID` / `##### 用例编号` 切块（与 `xmind_exporter._split_case_chunks` 一致）。
2. 块内匹配 `##### 优先级/功能点/用例依赖/前置条件/操作步骤/预期结果`。
3. 步骤与预期行剥掉 `1.`、`2.`、`-`、`*`、`•` 等前缀。
4. 忽略 `归类节点`、`测试点` 等非目标字段。

## 测试

### TDD 流程

1. **步骤 1–2（红）**：仅创建 `tests/test_functional_case_parse.py`，运行 pytest  
   - 结果：`ModuleNotFoundError: No module named 'src.execution.functional_case_parse'` ✅

2. **步骤 3–4（绿）**：实现 `functional_case_parse.py`，再次运行 pytest  
   - 结果：**1 passed in 0.06s**

### 命令

```powershell
cd "e:\0420\functional-case-generator copy"
python -m pytest tests/test_functional_case_parse.py -v
```

## 疑虑 / 后续建议

1. **与 xmind_exporter 重复**：`_split_case_chunks` / `_parse_case_block` 逻辑与 `src/utils/xmind_exporter.py` 相近，后续可抽取共享模块避免漂移。
2. **边界用例未测**：简报仅覆盖单用例正向样本；多用例、`用例编号` 别名、空文档、仅 `-` 列表等可后续补测。
3. **Commit**：按全局约束跳过 git commit。

## 变更清单

见同目录 `task-3-diff.txt`。

---

## 审查修复（Important）

**问题**：未识别的 `#####` 行（如「归类节点」「测试点」）会被拼进标量字段 `feature`/`priority`/`preconditions`，或污染 `steps`/`expected`。

**修复**：
1. 新增 `_UNKNOWN_HEADING_RE`；块内遇到非已知字段的 `#####` 行时 `flush_field()` 并忽略该行。
2. 标量字段与多行区块（操作步骤/预期结果）均在未知标题处结束收集。
3. 测试增加 `feature == "3.1 注册"` 及 steps/expected 不含「归类节点」「测试点」断言。

**变更文件**：
- `src/execution/functional_case_parse.py`
- `tests/test_functional_case_parse.py`

### 测试输出

```
tests/test_functional_case_parse.py::test_parse_one_case PASSED          [100%]
============================== 1 passed in 0.08s ==============================
```

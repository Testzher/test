# 任务 3 审查报告：解析功能用例 Markdown

**审查时间：** 2026-08-08  
**审查方式：** 只读；对照简报、实现报告、diff 清单及实际源码；独立运行 pytest 与边界行为脚本

---

## 结论摘要

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合（简报步骤 1–4 核心要求已满足） |
| **任务质量** | **通过**（存在 Important 级解析缺陷，不阻塞简报验收用例） |

实现与简报 TDD 模板一致，pytest 可复现通过；`FunctionalCase` 字段齐全、按用例 ID 切块、步骤/预期剥前缀均正确。主要问题是未识别的 `#####` 标题会污染前置标量字段（典型 SAMPLE 顺序下 `feature` 已受影响），与报告「忽略归类节点/测试点」声称不完全一致。

---

## 规格合规性检查

### 简报要求对照

| 要求 | 状态 | 核实依据 |
|------|------|----------|
| 新建 `src/execution/functional_case_parse.py` | ✅ | 文件存在，168 行 |
| 新建 `tests/test_functional_case_parse.py` | ✅ | 与简报步骤 1 模板一致 |
| `FunctionalCase` 七字段 | ✅ | ```20:28:e:\0420\functional-case-generator copy\src\execution\functional_case_parse.py``` |
| `title` 默认等于 `case_id` | ✅ | ```128:131:e:\0420\functional-case-generator copy\src\execution\functional_case_parse.py```；手工验证 `title == case_id` |
| `preconditions` 取自「用例依赖」或「前置条件」 | ✅ | `_PRECONDITION_FIELDS`；手工验证「无」「已登录」均可解析 |
| 按 `##### 用例ID` / `##### 用例编号` 切块 | ✅ | `_split_case_chunks` 与 `xmind_exporter._split_case_chunks` 逻辑一致 |
| 块内匹配优先级/功能点/操作步骤/预期结果等 | ✅ | `_FIELD_RE` + `_parse_case_block` |
| 步骤与预期剥 `1.`、`-` 等前缀 | ✅ | `_LINE_PREFIX_RE`；测试断言 + 手工验证 `-`/`*` 列表 |
| TDD：先 FAIL 再 PASS | ✅ | 报告记录 RED；审查者运行 **1 passed in 0.06s** |
| 仅改动简报列出的 2 个文件 | ✅ | diff 清单与实际一致 |
| 无 git / 不 commit | ✅ | 符合全局约束 |
| YAGNI | ✅ | 未抽取共享模块、未加 env/IO 等超范围能力 |

### 全局约束对照

| 约束 | 状态 | 说明 |
|------|------|------|
| FunctionalCase 字段齐全 | ✅ | 七字段均已定义并赋值 |
| 按用例 ID 切块 | ✅ | 多用例手工验证返回 2 块 |
| 步骤剥前缀 | ✅ | 编号与 bullet 前缀均剥离 |
| 无 git | ✅ | 未 commit |
| YAGNI | ✅ | 最小实现，与 xmind 重复逻辑留待后续 |

### 与实现报告声称的一致性

| 声称 | 核实结果 |
|------|----------|
| TDD 红→绿 | ✅ 一致 |
| 与 `xmind_exporter._split_case_chunks` 一致 | ✅ `_CASE_ID_RE` 与切块循环相同 |
| 忽略 `归类节点`、`测试点` | ⚠️ **不完全成立** — 见 Important #1 |
| 边界用例未测 | ✅ 报告自述；审查者确认仅用例 happy path |
| xmind 重复可后续抽取 | ✅ 合理 YAGNI 取舍 |

---

## 独立验证

```text
pytest tests/test_functional_case_parse.py -v
→ test_parse_one_case PASSED (1 passed in 0.06s)

手工验证：
- 多用例切块：2 cases ['A_01', 'B_02'] ✅
- 用例编号别名：编号_01 ✅
- 空文档 → [] ✅
- 无 case_id → [] ✅
- title == case_id ✅
- preconditions「无」✅
- `-`/`*` 步骤/预期前缀剥离 ✅
```

### 发现的解析缺陷（手工）

典型 SAMPLE 字段顺序下（功能点 → 归类节点 → 测试点 → 用例依赖）：

```python
c = parse_functional_cases(SAMPLE)[0]
# c.feature == '3.1 注册 ##### 归类节点：手机号 ##### 测试点：正向'  # 非 '3.1 注册'
```

原因：未匹配 `_FIELD_RE` 的 `#####` 行在标量字段续行分支被 append 到 `current_lines`（```117:121:e:\0420\functional-case-generator copy\src\execution\functional_case_parse.py```），flush 时与 `功能点` 内联合并。

---

## 任务质量评估

### 做得好的地方

1. **结构与 xmind 对齐**：正则、切块、字段枚举与现有导出器一致，降低格式漂移风险。
2. **前缀剥离完备**：支持 `1.`、`2.`、`-`、`*`、`•` 及 `1)` 等变体（```17:17:e:\0420\functional-case-generator copy\src\execution\functional_case_parse.py```）。
3. **空输入健壮**：`None`/空串返回 `[]`，无 case_id 块返回 `None` 并过滤。
4. **类型与文档**：`FunctionalCase | None`、模块 docstring 清晰。
5. **改动最小**：仅 2 个新文件，符合 YAGNI。

### 测试覆盖缺口（非阻塞）

简报模板仅断言 `case_id`、`priority`、`steps`、`expected`；未断言 `title`、`feature`、`preconditions`。因此上述 `feature` 污染未能在 CI 中暴露。

---

## 问题分级

### Critical（必须修复）

无。

### Important（建议修复，非任务 3 简报阻塞）

1. **未识别 `#####` 标题污染标量字段**  
   当 `归类节点`、`测试点` 等非目标字段出现在已打开标量字段（如 `功能点`）之后、下一 recognized 字段 之前时，整行被当作续行写入。SAMPLE 典型顺序下 `feature` 已含多余内容，与报告规则 4 及任务 4 `build_rewrite_prompt(case)` 对 `feature` 的依赖相冲突。  
   **建议：** 对匹配 `^#{4,6}\s+` 但不属于 `_CASE_ID_RE` / `_FIELD_RE` 的行直接 `continue` 跳过。

2. **多行字段区间内未知标题可进入 steps/expected**  
   若非常规顺序将 `##### 归类节点` 插在操作步骤行中间，会作为一步写入（审查者验证：`['step1', '##### 归类节点：手机号']`）。  
   **建议：** 与 #1 同一修复（跳过未知 `#####` 行）。

### Minor（可选改进）

1. **测试未覆盖 `title` / `feature` / `preconditions`** — 补断言可提高对 SAMPLE 全字段的回归信号。  
2. **未测 `用例编号`、多用例、空文档、bullet 列表** — 报告已列；实现经手工验证可用。  
3. **与 `xmind_exporter` 逻辑重复** — 后续抽取共享解析模块（报告已建议）。  
4. **`xmind_exporter._split_case_chunks` 有无 case_id 时的 body 回退** — 本模块无此分支；YAGNI 下可接受，若下游需解析无 ID 块再补。

---

## 文件级核对

### `src/execution/functional_case_parse.py`

| 项 | 结论 |
|----|------|
| `FunctionalCase` | 七字段与简报一致 |
| `_split_case_chunks` | 与 xmind_exporter 同构 |
| `_parse_case_block` | 字段解析完整；未知标题处理有缺陷 |
| `_strip_line_prefix` / `_parse_list_lines` | 符合「剥前缀」要求 |
| `parse_functional_cases` | 入口简洁，空文档安全 |

### `tests/test_functional_case_parse.py`

| 项 | 结论 |
|----|------|
| SAMPLE | 与简报一致 |
| 断言范围 | 覆盖简报模板四项；未覆盖 feature 等 |
| 隔离性 | 纯函数测试，无 IO |

---

## 最终判定

- **规格合规性：✅** — 简报步骤 1–4、全局约束（字段齐全、按 ID 切块、剥前缀、YAGNI、无 git）均已落实；pytest 绿。
- **任务质量：通过** — 核心解析路径正确且可测；Important 级「未知标题污染字段」应在任务 4 集成前或紧随其后修复，以免 LLM prompt 携带脏 `feature`；不构成任务 3 简报返工理由（简报测试未断言 `feature`）。

**审查者建议：** 任务 3 可标记完成；优先在任务 4 前修复 Important #1（一行级 `continue` 逻辑），并补 `feature`/`preconditions` 断言。

---

## 复审（修复后）

**复审时间：** 2026-08-08  
**对照：** 简报、`task-3-report.md` 审查修复节、修复后源码与测试

### 修复核实

| 项 | 初审查问题 | 修复后状态 |
|----|-----------|-----------|
| 未知 `#####` 污染标量字段（`feature` 等） | `feature` 含「归类节点/测试点」续行 | ✅ 已修复 — ```116:118:e:\0420\functional-case-generator copy\src\execution\functional_case_parse.py``` 遇 `_UNKNOWN_HEADING_RE` 时 `flush_field()` 后 `continue` |
| 未知 `#####` 污染 `steps`/`expected` | 步骤中间插入时整行进列表 | ✅ 已修复 — 同上逻辑；步骤区间内未知标题被跳过 |
| 测试覆盖 `feature` 与污染断言 | 未断言 | ✅ 已补 — ```28:33:e:\0420\functional-case-generator copy\tests\test_functional_case_parse.py``` |

### 独立验证

```text
pytest tests/test_functional_case_parse.py -v → 1 passed in 0.10s

手工脚本（SAMPLE / 步骤中间插入未知标题 / 多用例）：
- feature == "3.1 注册"，preconditions == "无" ✅
- steps/expected 不含「归类节点」「测试点」 ✅
- 步骤中间 ##### 归类节点 → steps == ["step1"]，不含 ##### ✅
- 多用例切块 A_01 / B_02 ✅
```

### 规格与质量（复审结论）

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合 — 简报步骤 1–4、七字段、切块、剥前缀、TDD 绿均满足 |
| **任务质量** | **通过** — 初审查 Important #1/#2 已关闭；实现与报告「忽略归类节点/测试点」一致 |

**遗留（Minor，非阻塞）：** 边界用例（空文档、`用例编号`、bullet 列表）仍仅手工可验；与 `xmind_exporter` 重复抽取留后续。

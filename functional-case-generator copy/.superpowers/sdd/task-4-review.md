# 任务 4 审查报告：LLM 改写 ui-aitest Markdown

**审查时间：** 2026-08-08  
**审查方式：** 只读；对照简报、实现报告、diff 清单及实际源码；独立运行 pytest

---

## 结论摘要

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合（简报步骤 1–4 全部满足） |
| **任务质量** | **通过**（核心辅助函数有测；编排层与全局约束「单条失败继续 / chat_fn 注入」缺单测） |

实现与简报 TDD 模板一致，4 项 pytest 可复现通过；`REWRITE_SYSTEM_PROMPT` 含 ui-aitest schema 与「断言：」规则；`rewrite_one_case` / `rewrite_all_cases` 接口与返回值形状正确。主要缺口是编排逻辑未用 mock `chat_fn` 验证，LLM 输出无后验 schema 校验（报告已自述，YAGNI 可接受）。

---

## 规格合规性检查

### 简报要求对照

| 要求 | 状态 | 核实依据 |
|------|------|----------|
| 新建 `src/execution/case_to_ui_md.py` | ✅ | 文件存在，147 行 |
| 新建 `tests/test_case_to_ui_md.py` | ✅ | 与简报步骤 1 模板一致 |
| `REWRITE_SYSTEM_PROMPT`：ui-aitest schema、自然语言步骤、预期→「断言：」、禁 Playwright | ✅ | ```11:32:src/execution/case_to_ui_md.py``` |
| `safe_case_filename` | ✅ | 测试 `注册/合法:手机号_01` → `注册_合法_手机号_01` |
| `build_rewrite_prompt(case)` 填入 FunctionalCase 字段 | ✅ | ```47:65:src/execution/case_to_ui_md.py``` |
| `parse_llm_ui_markdown` 去代码块包裹 | ✅ | ```68:73:src/execution/case_to_ui_md.py```；测试通过 |
| `write_ui_case_file` 写 `<safe_filename>.md` | ✅ | ```76:82:src/execution/case_to_ui_md.py``` |
| `rewrite_one_case(case, chat_fn)`：`chat_fn(prompt, system)` → parse | ✅ | ```94:102:src/execution/case_to_ui_md.py``` |
| `rewrite_all_cases` 返回 `{total, ok, failed, files, errors}` | ✅ | ```128:134:src/execution/case_to_ui_md.py``` |
| 单条失败继续 | ✅ 实现 | ```118:126:src/execution/case_to_ui_md.py``` try/except 逐条处理 |
| `chat_fn` 默认 `LLMAdapter`，可注入 | ✅ | `_default_chat_fn` + `Optional[ChatFn]` 参数 |
| TDD：先 FAIL 再 PASS | ✅ | 报告记录 RED；审查者运行 **4 passed in 0.50s** |
| 测试不依赖真实 LLM | ✅ | 仅测辅助函数，未调用 `rewrite_*` |
| 仅改动简报列出的 2 个文件 | ✅ | diff 清单与实际一致 |
| 无 git / 不 commit | ✅ | 符合全局约束 |
| YAGNI | ✅ | 无 schema 校验器、无多余抽象 |

### 全局约束对照

| 约束 | 状态 | 说明 |
|------|------|------|
| 输出 schema 含「断言：」 | ✅ | system prompt 规则 2；user prompt 亦提示 |
| 单条失败继续 | ✅ 代码 | ⚠️ **无单测** |
| 可注入 `chat_fn` | ✅ 代码 | ⚠️ **无单测** |
| 无真实 LLM | ✅ | 测试未触发 `_default_chat_fn` |
| 无 git | ✅ | 未 commit |
| YAGNI | ✅ | 最小实现 |

### 与 ui-aitest 样例格式对照

对照 `ui-aitest/cases/reg-login.md`、`order.md`：

| 字段 | 样例 | system prompt | 结论 |
|------|------|---------------|------|
| `# 标题` | ✅ | ✅ | 一致 |
| `id:` / `base_url:` | ✅ | ✅ | 一致 |
| `## 场景说明` / `## 步骤` | ✅ | ✅ | 一致 |
| 步骤内 `断言：` | ✅ | ✅ 规则 2 | 一致 |
| 自然语言操作 | ✅ | ✅ 规则 1 | 一致 |

---

## 独立验证

```text
pytest tests/test_case_to_ui_md.py -v
→ 4 passed in 0.50s

测试项：
- test_safe_filename PASSED
- test_build_rewrite_prompt_contains_steps PASSED
- test_write_ui_case_file PASSED
- test_parse_llm_ui_markdown_strips_fence PASSED
```

---

## 任务质量评估

### 做得好的地方

1. **Prompt 分层清晰**：system 定 schema 与禁令，user 填业务字段，职责分离合理。
2. **ChatFn 类型别名**：```38:38:src/execution/case_to_ui_md.py``` 便于 pipeline 与测试注入。
3. **批量容错**：`rewrite_all_cases` 捕获单条异常、累加 `errors`、不中断循环，符合简报。
4. **文件名安全化**：正则覆盖 `/ \ : * ? " < > |` 及空白，与测试用例一致。
5. **fence 解析实用**：支持 `markdown`/`md`/裸 ``` 前缀及尾部 fence，满足常见 LLM 输出。
6. **改动最小**：仅 2 个新文件，无超范围依赖。

### 测试覆盖缺口

| 函数 | 简报是否要求测 | 实际 | 风险 |
|------|----------------|------|------|
| `safe_case_filename` | ✅ | ✅ | 低 |
| `build_rewrite_prompt` | ✅ | ✅ | 低 |
| `write_ui_case_file` | ✅ | ✅ | 低 |
| `parse_llm_ui_markdown` | ✅ | ✅ | 低 |
| `rewrite_one_case` | 隐含 | ❌ | 中 — prompt/system 传参未断言 |
| `rewrite_all_cases` | 隐含 | ❌ | 中 — 「单条失败继续」、返回 dict 形状未断言 |

---

## 问题分级

### Critical（必须修复）

无。

### Important（建议修复，非任务 4 简报阻塞）

1. **`rewrite_one_case` / `rewrite_all_cases` 缺 mock 单测**  
   全局约束「单条失败继续」「可注入 chat_fn」仅由代码审查确认，无回归保护。任务 6 pipeline 集成前建议补 1–2 个用例：mock `chat_fn` 返回固定 md；mock 第二条抛异常时 `ok=1, failed=1, errors` 非空且第一条文件已写入。

2. **LLM 输出无 schema 后验校验**  
   畸形 Markdown（缺 `id:`、`## 步骤` 等）会直接 `write_ui_case_file`。报告已列为疑虑；任务 6 可在写文件前加轻量 regex 检查，或 pipeline 阶段拦截。

3. **文件名与正文 `id:` 可能不一致**  
   `write_ui_case_file` 用 `case.case_id` 命名，prompt 建议 LLM 输出 snake_case `id`。中文 case_id（如 `登录_01`）时可能出现 `登录_01.md` 内含 `id: login_01`。不影响简报验收，pipeline 消费时需约定以何者为准。

### Minor（可选改进）

1. **`test_build_rewrite_prompt_contains_steps` 中「断言：」断言偏弱** — 命中的是 prompt 说明语「请改写为步骤中的「断言：」」，非预期内容本身；可改为断言 `expected` 文本（如「出现首页」）仍在 prompt 中。
2. **`_UNSAFE_FILENAME_RE` 字符类中 `:` 重复** — 无功能影响。
3. **`parse_llm_ui_markdown` 未处理首尾空白 fence 以外的变体** — YAGNI 可接受。
4. **`_default_chat_fn` 在缺 LLM 配置时抛 `ValueError`** — 仅在实际调用时触发；pipeline 需保证 env，符合预期。

---

## 文件级核对

### `src/execution/case_to_ui_md.py`

| 项 | 结论 |
|----|------|
| `REWRITE_SYSTEM_PROMPT` | schema + 断言 + 禁 Playwright，符合简报 |
| `build_rewrite_prompt` | 七字段齐全，步骤/预期列表化 |
| `parse_llm_ui_markdown` | 去 fence，strip |
| `write_ui_case_file` | mkdir + utf-8 + 尾随换行 |
| `rewrite_one_case` | prompt → chat_fn → parse，正确 |
| `rewrite_all_cases` | 统计 dict、逐条 try/except |
| `_default_chat_fn` | 委托 `create_llm_adapter_for_code_generation` |
| `__all__` | 导出完整 |

### `tests/test_case_to_ui_md.py`

| 项 | 结论 |
|----|------|
| 与简报模板 | 四函数测试一致 |
| 隔离性 | 无 IO 除 tmp_path；无 LLM |
| 编排层 | 未覆盖 |

---

## 与实现报告一致性

| 报告声称 | 核实 |
|----------|------|
| TDD 红→绿 | ✅ |
| 4 passed | ✅ 审查者 0.50s |
| rewrite_* 未单测 | ✅ 一致 |
| 无 schema 校验 | ✅ 一致 |
| 跳过 git commit | ✅ |

---

## 最终判定

- **规格合规性：✅** — 简报步骤 1–4、全局约束（schema 含断言、chat_fn 可注入、无真实 LLM、YAGNI、无 git）均已落实；pytest 绿。
- **任务质量：通过** — 辅助函数实现与测试扎实；Important 级编排层单测缺口建议在任务 6 前补齐，不构成任务 4 返工理由（简报测试模板未要求 mock chat_fn）。

**审查者建议：** 任务 4 可标记完成；任务 6 pipeline 集成时优先补 `rewrite_all_cases` mock 失败继续用例，并按需加输出 schema 轻校验。

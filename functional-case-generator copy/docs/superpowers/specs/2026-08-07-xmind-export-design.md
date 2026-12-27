# 功能用例导出为 XMind 设计规格

日期：2026-08-07  
项目：functional-case-generator copy  
状态：待用户审查

## 1. 背景与目标

### 问题
- Web「生成并下载用例」得到的文件几乎为空（仅 `# 功能测试用例`）。
- 根因（以「注册模块需求」为例）：
  1. 无「产品需求详述」时，功能点回退抽到概述下的 `1.1 目标 / 1.2 相关用户角色 / 1.3 用户故事`，而非可测章节。
  2. LLM 全部 401 失败后，流水线仍写出近空 Markdown，并 JSON 成功返回，前端照常下载。
- 用户希望对外产物改为 **XMind**，且字段以子主题展开。

### 目标
1. 默认只生成并下载 `.xmind`（不再提供 Markdown 下载）。
2. 导图结构：用例标题为主题，字段为子主题。
3. 一并修复「生成为空仍当成功」与错误章节抽取。
4. LLM Key 本身不在本次修复范围；401 等错误需明确回传前端。

### 非目标
- 不把 LLM 提示词改为直接输出 JSON 树。
- 不引入第三方 XMind 写库（使用标准库写 Zen 格式）。
- 不提供 Markdown / XMind 双下载入口。

## 2. 决策摘要

| 项 | 选择 |
|----|------|
| 导出格式 | 仅 XMind Zen（zip + `content.json`） |
| 导图字段 | 方案 A：用例标题 → 字段子主题 |
| 生成中间态 | 内部仍用 Markdown；不落盘、不对外 |
| 空结果 | 用例数 = 0 或全部 LLM 失败 → 失败，不写空文件 |
| 实现路径 | MD 解析成树 → 自写 Zen writer |

## 3. 架构

```
上传 PRD
  → 解析 / 章节抽取（过滤非功能章节）
  → CaseGenerator 生成 Markdown（内部）
  → 合并 / 校验 / 质检
  → 门禁：用例数 ≥ 1，否则失败
  → Markdown → 导图树 → 写 .xmind
  → Web/API 返回二进制附件下载
```

### 组件

| 组件 | 职责 |
|------|------|
| `src/utils/xmind_exporter.py`（新建） | 解析功能用例 MD → 树；写出 Zen `.xmind` |
| `generate_test_cases`（`read_file.py`） | 末尾改为写 `.xmind`；默认不写 `.md`；空结果抛错 |
| 章节抽取逻辑 | 无核心章节时按 `##` 模块抽取；扩参考类过滤词 |
| `POST /generate-test-cases/` | 成功返回 `.xmind` 文件流；失败返回 JSON 错误 |
| `static/web/index.html` | blob 下载 `.xmind`；文案改为「生成并下载 XMind」 |

## 4. XMind 节点结构

```
中心主题：文档名或「功能测试用例」
└─ 模块（##）
   └─ 用例标题（###）
      ├─ 用例ID：…
      ├─ 优先级：…
      ├─ 功能点：…（若存在）
      ├─ 用例依赖：…（若存在）
      ├─ 前置条件：…
      ├─ 操作步骤
      │    ├─ 1. …
      │    └─ 2. …
      └─ 预期结果
           ├─ 1. …
           └─ 2. …
```

规则：
- 多行「操作步骤 / 预期结果」拆成子主题；单行字段保持单节点。
- 未知字段标题：保留为同级子主题，不丢弃。
- 文件格式：XMind Zen，可用当前 XMind / Zen 打开。

## 5. 空文件与章节修复

### 5.1 功能点抽取
- 仍优先从「产品需求详述」等 `core_section_indicators` 内抽取。
- **无核心章节时**：以二级标题 `## N. 标题` 作为功能模块候选。
- 将下列类型扩入 `reference_section_indicators`（或等价过滤），避免当作生成模块：
  - 目标、用户故事、相关用户角色、模块概述、进入方式、数据埋点、埋点。
- 过滤后若无可用模块 → 直接失败并提示「未识别到可测功能模块」。

### 5.2 失败门禁
在写文件 / 返回成功之前：
1. 若全部功能点 LLM 任务失败（含 401）→ 抛错，错误信息聚合原因。
2. 若最终正文中「用例ID」计数为 0 → 抛错：`生成结果为空，未产生任何用例`。
3. 禁止写出仅含根标题的空 `.md` / `.xmind`。

### 5.3 API / Web 错误呈现
- HTTP 4xx/5xx + JSON `detail`。
- 前端展示错误文案，不触发下载。
- 401 时提示检查 `DASHSCOPE_API_KEY`（不自动改 Key）。

## 6. 接口与落盘约定

### API 成功
- `Content-Type`: `application/vnd.xmind.workbook`（或 `application/octet-stream`）
- `Content-Disposition`: `attachment; filename*=UTF-8''{name}_test_cases_{timestamp}.xmind`
- Body：`.xmind` 二进制

### API 失败
- JSON：`{"detail": "..."}`

### CLI / 本地
- 路径：`output/functional_cases/generated/{name}_test_cases_{timestamp}.xmind`
- 可选保留：同名前缀 `_quality_report.json`
- 默认不写 `.md`

### Web
- `fetch` → 校验 `response.ok` → `blob()` → 下载 `.xmind`
- 按钮文案：「生成并下载 XMind」

## 7. 数据流（成功路径）

1. 上传文件保存到 tmp，转 MD。
2. `generate_test_cases` 内部生成并合并 MD 字符串。
3. 统计用例 ID；不通过则抛错。
4. `markdown_to_xmind_bytes(md, root_title)` → bytes。
5. 写入版本化 `.xmind` 路径。
6. API 以附件返回该文件；Web 自动下载。

## 8. 错误处理矩阵

| 场景 | 行为 |
|------|------|
| 不支持的上传格式 | 400 |
| 文档内容为空 | 500/400，明确提示 |
| 无可测模块 | 400/500，明确提示 |
| LLM 401 / 全部失败 | 502/500，提示检查 API Key |
| 生成后用例数为 0 | 500，禁止下载 |
| XMind 写出异常 | 500 |

## 9. 测试计划

1. 单元：MD 样例 → 导图树节点层级与字段映射正确。
2. 单元：写出的 zip 含 `content.json`，且可被 `xmindparser.xmind_to_dict` 读回。
3. 单元/集成：用例数为 0 时不写文件并抛错。
4. 章节：无「产品需求详述」的模块 PRD（如注册需求）抽到「注册流程 / 表单校验」等，而非「目标 / 用户故事」。
5. Web：成功时下载非空 `.xmind`；失败时无下载、有错误文案。

## 10. README 更新要点

- 产物由 Markdown 改为 XMind。
- Web 按钮与 curl 示例改为下载 `.xmind`。
- 数据流图更新。
- 说明空结果会失败而非空文件。

## 11. 实现边界

- 最小改动：新增 exporter；改生成落盘、API 响应、Web 下载、章节过滤配置；不重构整个生成器。
- 内部 MD 仅作中间态，便于复用现有 merge / validation。

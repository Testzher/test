# 按测试点归类用例层级 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 生成 MD/XMind 按「章节→字段或测试点→用例」归类，步骤分行编号，用例 ID 全局连续，并按 PRD 测点尽量全覆盖。

**架构：** 先从 PRD 构建测点清单，Prompt 按清单输出多级标题树；合并后规范化步骤与序号；XMind 解析 `##`/`###`/`####`/`#####`；裁剪改为清单外删除。

**技术栈：** Python、pytest、现有 Markdown→XMind Zen 导出

---

## 文件结构

| 文件 | 职责 |
|------|------|
| `src/utils/test_point_planner.py` | 从 PRD 模块正文抽取字段/场景测点清单并渲染为 Prompt 块 |
| `src/utils/case_format_normalize.py` | 步骤分行编号、全局用例 ID `_01` 重编号 |
| `src/utils/xmind_exporter.py` | 支持多级标题树 |
| `src/prompts/prompt_builder.py` | 注入清单与层级/步骤/序号规则 |
| `src/utils/case_merge.py` | 合并时保留/重建标题树，减少「未归类」 |
| `config/settings.yaml` | 测点模式下降级硬裁剪 |
| `src/utils/read_file.py` | 流水线接入清单与规范化 |
| `tests/test_test_point_planner.py` | 清单抽取测试 |
| `tests/test_case_format_normalize.py` | 步骤/序号测试 |
| `tests/test_xmind_exporter.py` | 多级层级测试 |

---

### 任务 1：测点清单抽取

**文件：**
- 创建：`src/utils/test_point_planner.py`
- 测试：`tests/test_test_point_planner.py`

- [x] **步骤 1：编写失败测试**（注册校验表 → 手机号含正向/长度/格式等）
- [x] **步骤 2：实现 `build_test_point_plan` / `render_test_point_plan`**
- [x] **步骤 3：pytest 通过**

### 任务 2：步骤与用例序号规范化

**文件：**
- 创建：`src/utils/case_format_normalize.py`
- 测试：`tests/test_case_format_normalize.py`

- [x] **步骤 1：失败测试**（粘连步骤拆行；`_23`/`_09` → 全局 `_01`…）
- [x] **步骤 2：实现 `normalize_case_steps` / `renumber_case_ids_global`**
- [x] **步骤 3：pytest 通过**

### 任务 3：XMind 多级标题

**文件：**
- 修改：`src/utils/xmind_exporter.py`
- 测试：`tests/test_xmind_exporter.py`

- [x] **步骤 1：失败测试**（`##`→`###`→`####`→用例）
- [x] **步骤 2：改 `markdown_to_topic_tree`**
- [x] **步骤 3：pytest 通过**

### 任务 4：Prompt 与配置

**文件：**
- 修改：`src/prompts/prompt_builder.py`
- 修改：`config/settings.yaml`、`config/settings.example.yaml`

- [x] **步骤 1：注入测点清单与层级/步骤规则**
- [x] **步骤 2：测点模式下降级 `trim_excess` / 提高上限**

### 任务 5：流水线接入与合并

**文件：**
- 修改：`src/utils/read_file.py`（生成后调用规范化）
- 修改：`src/utils/case_merge.py`（按 `###`/`####` 保留结构）
- 修改：`README.md`（简短说明新层级）

- [x] **步骤 1：生成路径接入 plan + normalize**
- [x] **步骤 2：合并保留层级标题**
- [x] **步骤 3：相关单测通过**

---

## 自检

- 规格覆盖：层级 / 动态测点 / 全覆盖 / MD=XMind / 步骤编号 / 用例序号 → 任务 1–5
- 无占位符步骤
- 命名一致：`build_test_point_plan`、`normalize_case_steps`、`renumber_case_ids_global`

# 任务 2 审查报告：run 产物登记（生成后可执行）

**审查时间：** 2026-08-08  
**审查方式：** 只读；对照简报、实现报告、diff 清单及实际文件；独立运行 `tests/test_run_registry.py` 与手工验证路径/格式

---

## 结论摘要

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合 |
| **任务质量** | **通过** |

实现与简报及全局约束一致，TDD 红→绿可复现，改动范围克制。无 Critical / Important 级阻塞问题；存在若干 Minor 级改进点，不影响任务 2 验收。

---

## 规格合规性检查

### 简报要求对照

| 要求 | 状态 | 核实依据 |
|------|------|----------|
| 修改 `artifact_layout.py`：新增 `functional_cases_runs_dir()` | ✅ | ```52:55:e:\0420\functional-case-generator copy\src\utils\artifact_layout.py``` 与简报步骤 3 一致 |
| 新建 `src/execution/__init__.py` | ✅ | 空包文件存在 |
| 新建 `run_registry.py`：`RunMeta`、`save_run`、`load_run_markdown`、`runs_dir` | ✅ | ```19:83:e:\0420\functional-case-generator copy\src\execution\run_registry.py``` |
| 目录：`runs/<run_id>/functional_cases.md` + `meta.json` | ✅ | 手工验证产物均存在；文件名常量 `_MARKDOWN_FILENAME` / `_META_FILENAME` |
| `run_id` 格式 `YYYYMMDD_HHMMSS_<8hex>` | ✅ | `_make_run_id` 使用 `strftime` + `secrets.token_hex(4)`；独立验证匹配 `^\d{8}_\d{6}_[0-9a-f]{8}$` |
| `load_run_markdown` 校验 `run_id` 仅 `[A-Za-z0-9_-]`，防路径穿越 | ✅ | `_validate_run_id` + `_RUN_ID_PATTERN`；独立验证 `../x`、`a/b`、空串均抛 `ValueError` |
| 新建 `tests/test_run_registry.py` | ✅ | 与简报步骤 1 模板一致 |
| TDD：先 FAIL（模块不存在）再 PASS | ✅ | 报告有 RED 记录；审查者独立运行 PASS |
| 仅改动简报列出的 4 个文件 | ✅ | diff 清单与实际文件范围一致 |
| 无 git / 不 commit | ✅ | 符合全局约束 |
| YAGNI | ✅ | 未引入 env 钩子、MinIO 上传、load_run 读 meta 等超范围能力 |

### 全局约束对照

| 约束 | 状态 | 说明 |
|------|------|------|
| `runs/<run_id>/functional_cases.md` + `meta.json` | ✅ | 默认根为 `output/functional_cases/runs/` |
| `run_id` 防路径穿越（`[A-Za-z0-9_-]`） | ✅ | 仅 `load_run_markdown` 对外接受 `run_id`；`save_run` 内部生成 ID |
| 无 git | ✅ | 未 commit |
| YAGNI | ✅ | 见上 |

### 与实现报告声称的一致性

| 声称 | 核实结果 |
|------|----------|
| `functional_cases_runs_dir()` 已新增 | ✅ 一致 |
| `RunMeta` 五字段 + JSON 写入 | ✅ 独立验证 meta 含 `run_id/markdown_path/xmind_path/source_name/created_at` |
| 测试 1 passed | ✅ 审查者运行：`1 passed in 0.30s` |
| 测试用 `project_root=tmp_path` 隔离 | ✅ 产物写入 `tmp_path/output/functional_cases/runs/<run_id>/` |
| 未使用 `FUNCTIONAL_CASES_ROOT_FOR_TEST` | ✅ 实现未读该 env；测试保留 monkeypatch 但未生效 |
| `_fc_cfg` 与 YAML 结构疑虑 | ✅ 见下文「settings 核对」；属既有问题，本任务按简报沿用 `_fc_cfg` 模式 |

---

## settings 核对（`_fc_cfg` vs `settings.yaml`）

**结论：疑虑成立，但不构成任务 2 返工理由。**

| 项 | 说明 |
|----|------|
| YAML 实际路径 | `config/settings.yaml` 第 333–344 行：`artifact_layout.functional_cases.*` |
| `_fc_cfg` 读取路径 | ```18:19:e:\0420\functional-case-generator copy\src\utils\artifact_layout.py``` 取顶层 `functional_cases` |
| 传入 `load_settings()` 时 | `_fc_cfg` 得到 `{}`，全部走代码默认值 |
| 当前是否可用 | ✅ 默认值与 YAML 中 `output_root`/`generated_subdir`/… 一致；`runs_subdir` 缺省 `"runs"` 满足全局约束 |
| 显式 override | 传入 `settings={"functional_cases": {"runs_subdir": "my_runs"}}` 时生效（审查者验证） |
| 影响范围 | **全模块既有问题**（如 `test_case_extractor_router` 亦 `functional_cases_extraction_dir(project_root, load_settings())`），非任务 2 引入 |
| 任务 2 合规性 | 简报步骤 3 明确要求使用 `_fc_cfg(settings).get("runs_subdir")`，实现正确遵循简报 |

**建议（Minor）：** 后续统一 `_fc_cfg` 为 `artifact_layout.functional_cases`（可保留顶层 `functional_cases` 回退），并在 YAML 中可选添加 `runs_subdir: runs`；超出本任务 YAGNI 范围。

---

## 任务质量评估

### 做得好的地方

1. **实现清晰**：`run_registry.py` 职责单一，常量集中，与 `artifact_layout` 分层合理。
2. **安全基线到位**：正则校验 + Path 拼接，拒绝 `../`、斜杠等穿越片段。
3. **meta 设计合理**：`markdown_path` 存相对 `project_root` 路径，便于搬迁与审计。
4. **测试隔离正确**：`tmp_path` + `project_root` 参数，与现有 `artifact_layout` API 风格一致。
5. **报告诚实**：主动记录 `_fc_cfg` 疑虑与未使用 env 的取舍，便于后续任务决策。

### 独立验证

```text
pytest tests/test_run_registry.py -v
→ test_save_and_load_run PASSED (1 passed in 0.30s)

路径穿越：../x, a/b, a..b, '' → ValueError ✅
产物：functional_cases.md + meta.json 均存在 ✅
run_id 样例：20260808_100827_06ab4832 ✅
```

---

## 问题分级

### Critical（必须修复）

无。

### Important（建议修复，非任务 2 阻塞）

无。

说明：当前默认目录布局与全局约束一致；`load_settings()` 路径问题为全项目 `_fc_cfg` 设计债，默认值下 run 登记行为正确。

### Minor（可选改进）

1. **测试未覆盖 `meta.json`**  
   简报模板仅断言 Markdown 往返；若后续任务依赖 meta，可补 `meta.json` 存在性与字段断言。

2. **缺少 `run_id` 非法输入负向单测**  
   实现已校验，建议加 `pytest.raises(ValueError)` 用例提高回归信号（YAGNI 下非阻塞）。

3. **测试中未使用的 `monkeypatch.setenv`**  
   ```7:7:e:\0420\functional-case-generator copy\tests\test_run_registry.py``` 可删除或改为注释说明历史模板遗留。

4. **`settings.yaml` 未显式 `runs_subdir`**  
   缺省 `"runs"` 已满足需求；与报告建议一致，属文档/配置增强。

5. **`markdown_path` 在 Windows 为反斜杠**  
   `Path.relative_to` 平台相关；跨平台消费 meta 时需注意；当前 YAGNI 可接受。

6. **`load_run_markdown` 不检查文件是否存在**  
   简报仅要求返回路径；调用方负责处理缺失文件，符合 YAGNI。

---

## 文件级核对

### `src/utils/artifact_layout.py`

- 新增 `functional_cases_runs_dir`，与同文件其他 `functional_cases_*_dir` 函数模式一致。
- 未改动既有函数行为。

### `src/execution/run_registry.py`

- `save_run`：创建目录、写 Markdown、写 `RunMeta` JSON、返回 `run_id`。
- `load_run_markdown`：校验后返回 `runs_dir / run_id / functional_cases.md` 路径（不读 meta）。
- `runs_dir`：薄封装 `functional_cases_runs_dir`，便于测试与调用。

### `src/execution/__init__.py`

- 空文件，满足包导入。

### `tests/test_run_registry.py`

- 与简报步骤 1 模板一致；覆盖保存与读取核心 happy path。

---

## 最终判定

- **规格合规性：✅** — 简报步骤 1–4 均已落实；全局约束（目录布局、run_id 安全、YAGNI、无 git）满足；改动文件范围正确。
- **任务质量：通过** — 实现正确、最小、可测；TDD 流程可复现；`_fc_cfg` 疑虑为既有设计债且默认值下行为正确；仅有 Minor 级可改进项，不构成返工理由。

**审查者建议：** 任务 2 可标记完成；Minor 项可在后续集成任务或 `_fc_cfg` 统一修复时顺带处理，无需阻塞任务 3+。

# 任务 2 报告：run 产物登记（生成后可执行）

## 状态

**已完成** — TDD 红→绿，测试通过。

## 实现摘要

| 文件 | 变更 |
|------|------|
| `src/utils/artifact_layout.py` | 新增 `functional_cases_runs_dir()` |
| `src/execution/__init__.py` | 新建空包 |
| `src/execution/run_registry.py` | 新建 `RunMeta`、`save_run`、`load_run_markdown`、`runs_dir` |
| `tests/test_run_registry.py` | 新建保存/读取集成测试 |

### 目录布局

```
<project_root>/output/functional_cases/runs/<run_id>/
├── functional_cases.md   # 本次生成的 Markdown
└── meta.json             # RunMeta JSON
```

### run_id 格式

`YYYYMMDD_HHMMSS_<8hex>`，例如 `20260808_100630_a1b2c3d4`。

### 安全

`load_run_markdown` 通过正则 `^[A-Za-z0-9_-]+$` 校验 `run_id`，拒绝 `../` 等路径穿越。

## 测试

### TDD 流程

1. **步骤 1–2（红）**：仅创建 `tests/test_run_registry.py`，运行 pytest  
   - 结果：`ModuleNotFoundError: No module named 'src.execution'` ✅ 符合预期

2. **步骤 3–4（绿）**：实现 `artifact_layout` + `run_registry`，再次运行 pytest  
   - 结果：**1 passed in 0.27s**

### 命令

```powershell
cd "e:\0420\functional-case-generator copy"
python -m pytest tests/test_run_registry.py -v
```

## 测试策略说明

简报测试中保留了 `monkeypatch.setenv("FUNCTIONAL_CASES_ROOT_FOR_TEST", ...)`，但**实现未使用该环境变量**。

采用与现有 `artifact_layout` 一致的方式：通过 `project_root=tmp_path` 参数隔离测试目录。产物写入：

`tmp_path/output/functional_cases/runs/<run_id>/`

这样无需额外 env 钩子，且与 `functional_cases_generated_dir` 等 API 风格一致。`settings` 参数可选传入以覆盖 `runs_subdir`。

## 疑虑 / 后续建议

1. **`_fc_cfg` 与 settings.yaml 结构**：YAML 中配置在 `artifact_layout.functional_cases`，而 `_fc_cfg` 读取顶层 `functional_cases`。当前靠默认值工作；若需从 YAML 读 `runs_subdir`，应统一为 `artifact_layout.functional_cases`（属既有问题，本任务未改）。
2. **`settings.yaml` 未加 `runs_subdir`**：缺省 `"runs"` 已满足需求；后续可在 `artifact_layout.functional_cases` 下显式配置。
3. **Commit**：按全局约束跳过 git commit。

## 变更清单

见同目录 `task-2-diff.txt`。

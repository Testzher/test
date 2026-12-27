# 任务 1 实现报告：ui-aitest 支持 CASES_DIR 环境变量

## 状态

**DONE**

## 目标

允许通过环境变量 `CASES_DIR` 覆盖默认的 `cases/` 目录，使功能用例生成器子进程可只跑 `cases/_generated/<job_id>/`，避免误扫手写样例。

## TDD 过程

### RED — 先写失败测试

**文件：** `e:\0420\ui-aitest\tests\test_config_cases_dir.py`（新建）

```python
def test_cases_dir_env_override(tmp_path, monkeypatch):
    custom = tmp_path / "only_me"
    custom.mkdir()
    monkeypatch.setenv("CASES_DIR", str(custom))
    import config as cfg
    importlib.reload(cfg)
    assert Path(cfg.CASES_DIR).resolve() == custom.resolve()
    monkeypatch.delenv("CASES_DIR", raising=False)
    importlib.reload(cfg)
```

**命令：**

```powershell
Set-Location e:\0420\ui-aitest
.\.venv\Scripts\python.exe -m pytest tests/test_config_cases_dir.py -v
```

**输出摘要：**

```
tests/test_config_cases_dir.py::test_cases_dir_env_override FAILED
AssertionError: assert WindowsPath('E:/0420/ui-aitest/cases') == WindowsPath('.../only_me')
============================== 1 failed in 0.35s ==============================
```

失败原因符合预期：`CASES_DIR` 仍为硬编码 `ROOT_DIR / "cases"`，未读取环境变量。

### GREEN — 最少实现

**文件：** `e:\0420\ui-aitest\config.py`

```python
# before
CASES_DIR = ROOT_DIR / "cases"

# after
_cases_env = os.getenv("CASES_DIR", "").strip()
CASES_DIR = Path(_cases_env) if _cases_env else (ROOT_DIR / "cases")
```

**命令：**

```powershell
Set-Location e:\0420\ui-aitest
.\.venv\Scripts\python.exe -m pytest tests/test_config_cases_dir.py -v
```

**输出摘要：**

```
tests/test_config_cases_dir.py::test_cases_dir_env_override PASSED
============================== 1 passed in 0.10s ==============================
```

### 回归验证

**命令：**

```powershell
Set-Location e:\0420\ui-aitest
.\.venv\Scripts\python.exe -m pytest tests/test_case_parser.py tests/test_actions_schema.py tests/test_planner.py tests/test_code_executor.py tests/test_script_assembler.py tests/test_runner_modes.py tests/test_config_cases_dir.py -v
```

**输出摘要：**

```
============================= 34 passed in 6.18s ==============================
```

## 文档更新

**文件：** `e:\0420\ui-aitest\README.md`

在 `.env` 配置说明列表中新增 `CASES_DIR` 条目，说明其为可选绝对路径、用于只跑生成目录，联调时由功能用例生成器子进程注入。

## 改动文件清单

| 文件 | 操作 |
|------|------|
| `ui-aitest/config.py` | 修改 |
| `ui-aitest/tests/test_config_cases_dir.py` | 新建 |
| `ui-aitest/README.md` | 修改 |

## 自审

### 符合简报

- [x] TDD：先 RED 再 GREEN，有命令与输出记录
- [x] 仅改动简报列出的 3 个文件
- [x] 未执行 git commit（无 git 模式）
- [x] 默认行为不变：未设 `CASES_DIR` 时仍为 `ROOT_DIR / "cases"`

### 行为说明

- `load_dotenv` 在读取 `CASES_DIR` 之前执行，因此 `.env` 文件中也可配置该变量（与环境变量等价）。
- 空字符串或未设置时回退默认目录。
- `test_ui_cases.py` 在 import 时读取 `config.CASES_DIR`；子进程 pytest 注入 `CASES_DIR` 环境变量后，模块 reload/import 会使用新路径，满足后续任务 5/6 的子进程隔离需求。

### 疑虑

无阻塞性疑虑。`.env.example` 未追加 `CASES_DIR`——简报未要求，且该变量主要由生成器子进程注入而非用户日常配置。

## Git

按全局约束跳过 commit。

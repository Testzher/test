### 任务 2：run 产物登记（生成后可执行）

**文件：**
- 修改：`src/utils/artifact_layout.py`
- 创建：`src/execution/__init__.py`
- 创建：`src/execution/run_registry.py`
- 测试：`tests/test_run_registry.py`

- [ ] **步骤 1：编写失败的测试**

```python
# tests/test_run_registry.py
from pathlib import Path
from src.execution.run_registry import save_run, load_run_markdown, runs_dir


def test_save_and_load_run(tmp_path, monkeypatch):
    monkeypatch.setenv("FUNCTIONAL_CASES_ROOT_FOR_TEST", str(tmp_path))
    # 若实现用 project_root 参数则直接传入 tmp_path
    run_id = save_run(
        project_root=tmp_path,
        markdown="# x\n##### 用例ID：登录_01\n##### 操作步骤：\n1. 打开\n##### 预期结果：\n1. 成功\n",
        xmind_path=str(tmp_path / "a.xmind"),
        source_name="注册模块需求.md",
    )
    assert run_id
    md_path = load_run_markdown(tmp_path, run_id)
    assert md_path.is_file()
    assert "登录_01" in md_path.read_text(encoding="utf-8")
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd "e:\0420\functional-case-generator copy" && python -m pytest tests/test_run_registry.py -v`  
预期：FAIL（模块不存在）

- [ ] **步骤 3：实现 `artifact_layout` + `run_registry`**

`artifact_layout.py` 新增：

```python
def functional_cases_runs_dir(project_root: Path, settings=None) -> Path:
    sub = (_fc_cfg(settings).get("runs_subdir") or "runs")
    return functional_cases_root(project_root, settings) / str(sub).strip()
```

`run_registry.py` 实现要点：

```python
@dataclass
class RunMeta:
    run_id: str
    markdown_path: str
    xmind_path: str
    source_name: str
    created_at: str

def save_run(project_root: Path, markdown: str, xmind_path: str, source_name: str = "") -> str:
    # run_id = YYYYMMDD_HHMMSS_<8hex>
    # 目录：runs/<run_id>/functional_cases.md + meta.json
    ...

def load_run_markdown(project_root: Path, run_id: str) -> Path:
    # 校验 run_id 仅含 [A-Za-z0-9_-]，防路径穿越
    ...
```

- [ ] **步骤 4：pytest 通过**

运行：`python -m pytest tests/test_run_registry.py -v`  
预期：PASS

- [ ] **步骤 5：Commit**（仅当用户要求时）

```bash
git add src/utils/artifact_layout.py src/execution tests/test_run_registry.py
git commit -m "feat: persist generated functional markdown under run_id"
```

---


### 任务 1：ui-aitest 支持 `CASES_DIR` 环境变量

**文件：**
- 修改：`e:\0420\ui-aitest\config.py`
- 创建：`e:\0420\ui-aitest\tests\test_config_cases_dir.py`
- 修改：`e:\0420\ui-aitest\README.md`

- [ ] **步骤 1：编写失败的测试**

```python
# e:\0420\ui-aitest\tests\test_config_cases_dir.py
from __future__ import annotations

import importlib
import os
from pathlib import Path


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

- [ ] **步骤 2：运行测试验证失败**

运行：`cd /d e:\0420\ui-aitest && python -m pytest tests/test_config_cases_dir.py -v`  
预期：FAIL（`CASES_DIR` 仍为固定 `cases`）

- [ ] **步骤 3：编写最少实现**

在 `config.py` 将：

```python
CASES_DIR = ROOT_DIR / "cases"
```

改为：

```python
_cases_env = os.getenv("CASES_DIR", "").strip()
CASES_DIR = Path(_cases_env) if _cases_env else (ROOT_DIR / "cases")
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_config_cases_dir.py -v`  
预期：PASS

- [ ] **步骤 5：README 补充**

在 `ui-aitest/README.md` 配置表增加：`CASES_DIR`（可选，绝对路径；用于只跑生成目录）。说明联调时由生成器子进程注入。

- [ ] **步骤 6：Commit**（仅当用户要求时）

```bash
git add config.py tests/test_config_cases_dir.py README.md
git commit -m "feat: allow CASES_DIR env override for generated case isolation"
```

---


### 任务 3：解析功能用例 Markdown

**文件：**
- 创建：`src/execution/functional_case_parse.py`
- 测试：`tests/test_functional_case_parse.py`

- [ ] **步骤 1：编写失败的测试**

```python
# tests/test_functional_case_parse.py
from src.execution.functional_case_parse import parse_functional_cases

SAMPLE = """
## 3.1 注册
### 手机号
#### 正向
##### 用例ID：注册_合法手机号_01
##### 优先级：P0
##### 功能点：3.1 注册
##### 归类节点：手机号
##### 测试点：正向
##### 用例依赖：无
##### 操作步骤：
1. 打开注册页
2. 输入手机号 13800138000
##### 预期结果：
1. 提示注册成功
2. 跳转首页
"""

def test_parse_one_case():
    cases = parse_functional_cases(SAMPLE)
    assert len(cases) == 1
    c = cases[0]
    assert c.case_id == "注册_合法手机号_01"
    assert c.priority == "P0"
    assert c.steps == ["打开注册页", "输入手机号 13800138000"]
    assert c.expected == ["提示注册成功", "跳转首页"]
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_functional_case_parse.py -v`  
预期：FAIL

- [ ] **步骤 3：实现解析器**

```python
@dataclass
class FunctionalCase:
    case_id: str
    title: str          # 默认 = case_id
    priority: str
    feature: str
    preconditions: str  # 用例依赖或前置条件
    steps: list[str]
    expected: list[str]

def parse_functional_cases(md: str) -> list[FunctionalCase]:
    # 按「##### 用例ID」或「##### 用例编号」切块
    # 块内匹配 ##### 优先级/功能点/操作步骤/预期结果
    # 步骤与预期：剥掉「1.」「-」前缀
    ...
```

- [ ] **步骤 4：pytest 通过**

运行：`python -m pytest tests/test_functional_case_parse.py -v`  
预期：PASS

---


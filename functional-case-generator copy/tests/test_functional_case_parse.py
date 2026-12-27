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
    assert c.feature == "3.1 注册"
    assert c.steps == ["打开注册页", "输入手机号 13800138000"]
    assert c.expected == ["提示注册成功", "跳转首页"]
    for item in c.steps + c.expected:
        assert "归类节点" not in item
        assert "测试点" not in item

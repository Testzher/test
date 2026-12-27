"""供 execute-tests 接口冒烟：不依赖外部服务。"""


def test_smoke_always_pass():
    assert 1 + 1 == 2

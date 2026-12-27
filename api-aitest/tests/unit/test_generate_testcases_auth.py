"""负向用例：公开接口不生成 no_token。"""

from __future__ import annotations

from tools.generate_testcases import _build_variant_cases, _static_sample


def test_register_login_skip_no_token():
    scenario = {
        "scenario_id": "P0",
        "name": "auth",
        "steps": [
            {
                "step": 1,
                "name": "注册",
                "method": "POST",
                "path": "/api/v1/user/register",
                "auth": True,  # 即使误标 auth，也不应生成 no_token
                "request": {"body": {"loginName": {"source": "static", "value": "1"}, "password": {"source": "static", "value": "x"}}},
            },
            {
                "step": 2,
                "name": "登录",
                "method": "POST",
                "path": "/api/v1/user/login",
                "auth": True,
                "request": {"body": {"loginName": {"source": "static", "value": "1"}, "passwordMd5": {"source": "static", "value": "x"}}},
            },
        ],
    }
    _happy, negative, _boundary = _build_variant_cases(scenario)
    no_token_ids = [c["case_id"] for c in negative if c["case_id"].endswith("-no_token")]
    assert no_token_ids == []


def test_protected_step_still_has_no_token():
    scenario = {
        "scenario_id": "F1",
        "name": "cart",
        "steps": [
            {
                "step": 1,
                "name": "加购",
                "method": "POST",
                "path": "/api/v1/shop-cart",
                "auth": True,
                "request": {"body": {"goodsId": {"source": "static", "value": 1}, "goodsCount": {"source": "static", "value": 1}}},
            },
        ],
    }
    _happy, negative, _boundary = _build_variant_cases(scenario)
    assert any(c["case_id"].endswith("-no_token") for c in negative)


def test_password_sample_is_md5():
    pwd = _static_sample("password", {"password": "123456"})
    assert len(str(pwd)) == 32
    assert str(pwd).isalnum()

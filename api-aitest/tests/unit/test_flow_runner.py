"""flow_runner：共享账号、includes、skip_if=manual。"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from utils import flow_runner
from utils.flow_runner import FlowContext, FlowRunner, reset_shared_flow_context


@pytest.fixture(autouse=True)
def _reset_shared():
    reset_shared_flow_context()
    yield
    reset_shared_flow_context()


def _ok_resp(data=None):
    resp = MagicMock()
    resp.status_code = 200
    payload = {"resultCode": 2000, "message": "SUCCESS", "data": data}
    resp.json.return_value = payload
    return resp


def test_unique_mobile_sticky_across_register_and_login():
    """生成 Flow 里注册/登录都写 unique_mobile 时，必须复用同一手机号。"""
    client = MagicMock()
    token = "c" * 32
    client.request.side_effect = [_ok_resp(None), _ok_resp(token)]
    mobile_ref = {
        "source": "derived",
        "from": "unique_mobile",
        "transform": "unique_mobile",
    }
    p0 = {
        "scenario_id": "P0",
        "name": "auth",
        "description": "d",
        "preconditions": [],
        "steps": [
            {
                "step": 1,
                "name": "注册",
                "method": "POST",
                "path": "/api/v1/user/register",
                "auth": False,
                "request": {
                    "body": {
                        "loginName": mobile_ref,
                        "password": {
                            "source": "derived",
                            "from": "plaintext_password",
                            "transform": "md5",
                        },
                    }
                },
                "assertions": [
                    {"type": "status_code", "expected": 200},
                    {"type": "result_code", "expected": 2000},
                ],
            },
            {
                "step": 2,
                "name": "登录",
                "method": "POST",
                "path": "/api/v1/user/login",
                "auth": False,
                "request": {
                    "body": {
                        "loginName": mobile_ref,
                        "passwordMd5": {
                            "source": "derived",
                            "from": "plaintext_password",
                            "transform": "md5",
                        },
                    }
                },
                "extracts": [{"name": "token", "from": "response.data", "transform": "str"}],
                "assertions": [
                    {"type": "status_code", "expected": 200},
                    {"type": "result_code", "expected": 2000},
                    {"type": "field_length", "path": "data", "expected": 32},
                ],
            },
        ],
        "dependencies": [],
    }
    ctx = FlowContext(fallbacks={"password": "123456"})
    FlowRunner(client, ctx=ctx).run(p0)
    reg_body = client.request.call_args_list[0].kwargs.get("json") or client.request.call_args_list[0][1].get("json")
    # MagicMock call: request(method, path, **kwargs)
    reg_name = client.request.call_args_list[0].kwargs["json"]["loginName"]
    login_name = client.request.call_args_list[1].kwargs["json"]["loginName"]
    assert reg_name == login_name
    assert ctx.get("loginName") == reg_name
    assert ctx.get("token") == token


def test_skip_if_manual_does_not_request():
    client = MagicMock()
    runner = FlowRunner(client)
    step = {
        "step": 1,
        "name": "删除地址",
        "method": "DELETE",
        "path": "/api/v1/address/1",
        "auth": True,
        "skip_if": "manual",
        "assertions": [{"type": "status_code", "expected": 200}],
    }
    runner.run_step(step, {1: step})
    client.request.assert_not_called()


def test_includes_runs_p0_when_no_token():
    client = MagicMock()
    token = "a" * 32
    client.request.side_effect = [
        _ok_resp(None),  # register
        _ok_resp(token),  # login
        _ok_resp({"hotGoodses": [{"goodsId": 1}]}),  # index
    ]
    p0 = {
        "scenario_id": "P0",
        "name": "auth",
        "description": "d",
        "preconditions": [],
        "steps": [
            {
                "step": 1,
                "name": "注册",
                "method": "POST",
                "path": "/api/v1/user/register",
                "auth": False,
                "request": {
                    "body": {
                        "loginName": {
                            "source": "derived",
                            "from": "unique_mobile",
                            "transform": "unique_mobile",
                        },
                        "password": {
                            "source": "derived",
                            "from": "plaintext_password",
                            "transform": "md5",
                        },
                    }
                },
                "extracts": [{"name": "loginName", "from": "request.body.loginName"}],
                "assertions": [
                    {"type": "status_code", "expected": 200},
                    {"type": "result_code", "expected": 2000},
                ],
            },
            {
                "step": 2,
                "name": "登录",
                "method": "POST",
                "path": "/api/v1/user/login",
                "auth": False,
                "request": {
                    "body": {
                        "loginName": {"source": "dynamic", "from": "loginName"},
                        "passwordMd5": {
                            "source": "derived",
                            "from": "plaintext_password",
                            "transform": "md5",
                        },
                    }
                },
                "extracts": [{"name": "token", "from": "response.data", "transform": "str"}],
                "assertions": [
                    {"type": "status_code", "expected": 200},
                    {"type": "result_code", "expected": 2000},
                    {"type": "field_length", "path": "data", "expected": 32},
                ],
            },
        ],
        "dependencies": [],
    }
    f1 = {
        "scenario_id": "F1",
        "name": "order",
        "description": "d",
        "preconditions": [],
        "includes": ["P0"],
        "steps": [
            {
                "step": 1,
                "name": "首页",
                "method": "GET",
                "path": "/api/v1/index-infos",
                "auth": False,
                "extracts": [{"name": "goodsId", "from": "index.goodsId", "transform": "int"}],
                "assertions": [
                    {"type": "status_code", "expected": 200},
                    {"type": "result_code", "expected": 2000},
                ],
            }
        ],
        "dependencies": [],
    }
    bundle = {"scenarios": [p0, f1]}
    ctx = FlowContext(fallbacks={"password": "123456"})
    runner = FlowRunner(client, ctx=ctx, bundle_doc=bundle)
    runner.run(f1)
    assert ctx.get("token") == token
    assert ctx.get("loginName")
    assert ctx.get("goodsId") == 1
    assert client.request.call_count == 3


def test_p0_idempotent_when_token_present():
    client = MagicMock()
    ctx = FlowContext(fallbacks={"password": "123456"})
    ctx.set("token", "b" * 32)
    ctx.set("loginName", "13800000001")
    p0 = {
        "scenario_id": "P0",
        "name": "auth",
        "description": "d",
        "preconditions": [],
        "steps": [
            {
                "step": 1,
                "name": "注册",
                "method": "POST",
                "path": "/api/v1/user/register",
                "auth": False,
                "assertions": [{"type": "status_code", "expected": 200}],
            }
        ],
        "dependencies": [],
    }
    runner = FlowRunner(client, ctx=ctx)
    runner.run(p0)
    client.request.assert_not_called()
    client.set_token.assert_called_with("b" * 32)


def test_shared_context_singleton():
    a = flow_runner.get_shared_flow_context()
    b = flow_runner.get_shared_flow_context()
    assert a is b
    reset_shared_flow_context()
    c = flow_runner.get_shared_flow_context()
    assert c is not a


def test_stale_login_without_token_mints_one_mobile_for_register_and_login():
    """登出后残留 loginName：换新号只发生一次，注册与登录须同一手机号。"""
    client = MagicMock()
    token = "d" * 32
    client.request.side_effect = [_ok_resp(None), _ok_resp(token)]
    mobile_ref = {
        "source": "derived",
        "from": "unique_mobile",
        "transform": "unique_mobile",
    }
    p0 = {
        "scenario_id": "P0",
        "name": "auth",
        "description": "d",
        "preconditions": [],
        "steps": [
            {
                "step": 1,
                "name": "注册",
                "method": "POST",
                "path": "/api/v1/user/register",
                "auth": False,
                "request": {
                    "body": {
                        "loginName": mobile_ref,
                        "password": {
                            "source": "derived",
                            "from": "plaintext_password",
                            "transform": "md5",
                        },
                    }
                },
                "assertions": [
                    {"type": "status_code", "expected": 200},
                    {"type": "result_code", "expected": 2000},
                ],
            },
            {
                "step": 2,
                "name": "登录",
                "method": "POST",
                "path": "/api/v1/user/login",
                "auth": False,
                "request": {
                    "body": {
                        "loginName": mobile_ref,
                        "passwordMd5": {
                            "source": "derived",
                            "from": "plaintext_password",
                            "transform": "md5",
                        },
                    }
                },
                "extracts": [{"name": "token", "from": "response.data", "transform": "str"}],
                "assertions": [
                    {"type": "status_code", "expected": 200},
                    {"type": "result_code", "expected": 2000},
                    {"type": "field_length", "path": "data", "expected": 32},
                ],
            },
        ],
        "dependencies": [],
    }
    ctx = FlowContext(fallbacks={"password": "123456"})
    ctx.set("loginName", "13800009999")
    ctx.set("unique_mobile", "13800009999")
    ctx.set("plaintext_password", "654321")
    FlowRunner(client, ctx=ctx).run(p0)
    reg_name = client.request.call_args_list[0].kwargs["json"]["loginName"]
    login_name = client.request.call_args_list[1].kwargs["json"]["loginName"]
    assert reg_name == login_name
    assert reg_name != "13800009999"
    assert ctx.get("plaintext_password") == "123456"

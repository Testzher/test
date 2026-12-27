from unittest.mock import MagicMock, patch

import pytest

from utils.api_client import ApiClient, dig, md5_hex


def test_dig_nested():
    assert dig({"data": {"token": "abc"}}, "data.token") == "abc"
    assert dig({"token": "x"}, "token") == "x"
    with pytest.raises(KeyError):
        dig({"a": 1}, "b")


def test_md5_hex():
    assert md5_hex("123456789") == "25f9e794323b453885f5181f1b624d0b"


@patch("utils.api_client.requests.Session")
def test_login_sets_token_header(mock_session_cls):
    session = MagicMock()
    session.headers = {}
    mock_session_cls.return_value = session
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"resultCode": 2000, "message": "SUCCESS", "data": "jwt-token-value"}
    resp.text = '{"resultCode":2000,"data":"jwt-token-value"}'
    session.request.return_value = resp

    client = ApiClient(base_url="https://api.example.com", timeout=5)
    client.login("13700002703", "123456789")

    assert client.token == "jwt-token-value"
    assert session.headers["token"] == "jwt-token-value"
    args, kwargs = session.request.call_args
    assert kwargs["json"]["loginName"] == "13700002703"
    assert kwargs["json"]["passwordMd5"] == md5_hex("123456789")


@patch("utils.api_client.requests.Session")
def test_login_business_fail_does_not_set_auth(mock_session_cls):
    session = MagicMock()
    session.headers = {}
    mock_session_cls.return_value = session
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"resultCode": 4101, "message": "登录失败！", "data": None}
    resp.text = '{"resultCode":4101}'
    session.request.return_value = resp

    client = ApiClient(base_url="https://api.example.com", timeout=5)
    result = client.login("u", "p")

    assert result is resp
    assert client.token is None
    assert "token" not in session.headers


@patch("utils.api_client.requests.Session")
def test_get_calls_session_request(mock_session_cls):
    session = MagicMock()
    mock_session_cls.return_value = session
    resp = MagicMock(status_code=200, text="{}")
    resp.json.return_value = {}
    session.request.return_value = resp

    client = ApiClient(base_url="https://api.example.com")
    client.get("/api/v1/search")

    args, kwargs = session.request.call_args
    assert args[0] == "GET"
    assert args[1] == "https://api.example.com/api/v1/search"

import pytest
from types import SimpleNamespace

from utils.assertions import (
    assert_status_code,
    assert_json_keys,
    assert_field_equals,
    assert_error_message,
    assert_result_code,
    assert_search_page_structure,
)


def _resp(status_code=200, json_data=None, text=""):
    return SimpleNamespace(
        status_code=status_code,
        text=text,
        json=lambda: json_data if json_data is not None else {},
    )


def test_assert_status_code_pass_and_fail():
    assert_status_code(_resp(200), 200)
    with pytest.raises(AssertionError):
        assert_status_code(_resp(500), 200)


def test_assert_json_keys():
    assert_json_keys(_resp(json_data={"code": 0, "data": {}}), ["code", "data"])
    with pytest.raises(AssertionError):
        assert_json_keys(_resp(json_data={"code": 0}), ["code", "msg"])


def test_assert_field_equals_nested():
    resp = _resp(json_data={"data": {"name": "alice"}})
    assert_field_equals(resp, "data.name", "alice")
    with pytest.raises(AssertionError):
        assert_field_equals(resp, "data.name", "bob")


def test_assert_error_message():
    resp = _resp(json_data={"message": "invalid password"})
    assert_error_message(resp, "invalid password")
    with pytest.raises(AssertionError):
        assert_error_message(resp, "not found")


def test_assert_result_code():
    assert_result_code(_resp(json_data={"resultCode": 2000}), 2000)
    with pytest.raises(AssertionError):
        assert_result_code(_resp(json_data={"resultCode": 4100}, text="x"), 2000)


def test_assert_search_page_structure():
    resp = _resp(
        json_data={
            "resultCode": 2000,
            "message": "SUCCESS",
            "data": {
                "list": [],
                "currPage": 1,
                "pageSize": 10,
                "totalCount": 0,
                "totalPage": 0,
            },
        }
    )
    assert_search_page_structure(resp)

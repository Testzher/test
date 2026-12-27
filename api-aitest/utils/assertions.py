from typing import Any, Iterable


def _get_by_path(data: dict, path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise AssertionError(f"缺少字段路径: {path}")
        cur = cur[part]
    return cur


def assert_status_code(response, expected: int) -> None:
    actual = response.status_code
    assert actual == expected, f"状态码期望 {expected}，实际 {actual}，body={response.text[:500]}"


def assert_json_keys(response, keys: Iterable[str]) -> None:
    body = response.json()
    missing = [k for k in keys if k not in body]
    assert not missing, f"响应缺少字段: {missing}，body={body}"


def assert_field_equals(response, path: str, expected: Any) -> None:
    body = response.json()
    actual = _get_by_path(body, path)
    assert actual == expected, f"字段 {path} 期望 {expected!r}，实际 {actual!r}"


def assert_result_code(response, expected: int) -> None:
    body = response.json()
    actual = body.get("resultCode")
    assert actual == expected, (
        f"resultCode 期望 {expected}，实际 {actual!r}，body={response.text[:500]}"
    )


def assert_error_message(response, expected_substr: str, message_key: str = "message") -> None:
    body = response.json()
    actual = _get_by_path(body, message_key)
    assert expected_substr in str(actual), (
        f"错误信息期望包含 {expected_substr!r}，实际 {actual!r}"
    )


def assert_search_page_structure(response) -> None:
    assert_json_keys(response, ["resultCode", "message", "data"])
    data = response.json()["data"]
    assert isinstance(data, dict), f"data 应为对象，实际 {type(data)}"
    for key in ("list", "currPage", "pageSize", "totalCount", "totalPage"):
        assert key in data, f"分页缺少字段: {key}，data={data}"
    assert isinstance(data["list"], list), f"list 应为数组，实际 {type(data['list'])}"

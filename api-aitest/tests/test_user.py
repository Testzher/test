import pytest

from config import USER_INFO_PATH
from utils.assertions import (
    assert_error_message,
    assert_status_code,
)


pytestmark = pytest.mark.skip(reason="待接入真实接口")


def _login_cases():
    # 延迟加载，避免 collect 阶段路径问题；实际由 fixture 提供更稳妥
    import json
    from config import DATA_FILE

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return data["login_cases"]


class TestUser:
    @pytest.mark.parametrize("case", _login_cases(), ids=lambda c: c["case_id"])
    def test_login_scenarios(self, api_client, case):
        resp = api_client.login(case["username"], case["password"])
        assert_status_code(resp, case["expected_status"])
        if case.get("expected_msg_contains"):
            assert_error_message(resp, case["expected_msg_contains"])

    def test_get_user_info_when_logged_in(self, auth_client):
        resp = auth_client.get(USER_INFO_PATH)
        assert_status_code(resp, 200)

    def test_get_user_info_unauthorized(self, api_client, test_data):
        resp = api_client.get(USER_INFO_PATH)
        assert_status_code(resp, test_data["user_info_unauthorized"]["expected_status"])

    def test_login_disabled_user_placeholder(self, api_client, test_data):
        case = test_data["user_disabled_placeholder"]
        resp = api_client.login(case["username"], case["password"])
        assert_status_code(resp, case["expected_status"])
        assert_error_message(resp, case["expected_msg_contains"])

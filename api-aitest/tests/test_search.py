"""
商品搜索接口自动化用例：GET /api/v1/search

用例编号规则：
  SEARCH-Nxx  正常场景
  SEARCH-Pxx  参数验证
  SEARCH-Axx  权限验证
  SEARCH-Bxx  业务逻辑
"""

import pytest

from config import ADMIN_PASSWORD, ADMIN_USERNAME, SEARCH_PATH
from utils.assertions import (
    assert_error_message,
    assert_field_equals,
    assert_json_keys,
    assert_result_code,
    assert_search_page_structure,
    assert_status_code,
)


def _load_search_cases(key: str):
    import json

    from config import DATA_FILE

    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)[key]


class TestSearch:
    """GET /api/v1/search 商品搜索接口自动化用例。"""

    # ==========================================================================
    # 一、正常场景（SEARCH-N）
    # ==========================================================================

    def test_search_with_valid_keyword(self, auth_client, test_data):
        """
        用例编号：SEARCH-N01
        用例名称：合法关键字搜索成功
        前置条件：已登录（有效 token）
        请求参数：keyword=手机（见 test_data.search_happy）
        断言内容：
          1. HTTP 状态码 = 200
          2. resultCode = 2000
          3. 响应含 resultCode/message/data，data 含分页字段 list/currPage/pageSize/totalCount/totalPage
          4. totalCount >= 1 且 list 非空
          5. 首条商品含 goodsId/goodsName/goodsIntro/goodsCoverImg/sellingPrice
        """
        case = test_data["search_happy"]
        resp = auth_client.search({"keyword": case["keyword"]})
        # 断言1：HTTP 状态码
        assert_status_code(resp, case.get("expected_http_status", 200))
        # 断言2：业务成功码
        assert_result_code(resp, case["expected_result_code"])
        # 断言3：分页结构完整
        assert_search_page_structure(resp)
        data = resp.json()["data"]
        # 断言4：有命中结果
        assert data["totalCount"] >= 1
        assert len(data["list"]) >= 1
        # 断言5：商品关键字段存在
        item = data["list"][0]
        for key in ("goodsId", "goodsName", "goodsIntro", "goodsCoverImg", "sellingPrice"):
            assert key in item, f"商品缺少字段: {key}"

    def test_search_with_keyword_and_category(self, auth_client, test_data):
        """
        用例编号：SEARCH-N02
        用例名称：关键字 + 一级分类组合搜索成功
        前置条件：已登录
        请求参数：keyword=手机，firstCategoryId=15
        断言内容：
          1. HTTP 状态码 = 200
          2. resultCode = 2000
          3. 分页结构完整
          4. totalCount >= expect_min_total（默认 1）
        """
        case = test_data["search_with_first_category"]
        resp = auth_client.search(
            {
                "keyword": test_data["search_happy"]["keyword"],
                "firstCategoryId": case["firstCategoryId"],
            }
        )
        # 断言1：HTTP 状态码
        assert_status_code(resp, 200)
        # 断言2：业务成功码
        assert_result_code(resp, case["expected_result_code"])
        # 断言3：分页结构完整
        assert_search_page_structure(resp)
        # 断言4：至少有命中条数下限
        assert resp.json()["data"]["totalCount"] >= case.get("expect_min_total", 0)

    def test_search_with_order_by(self, auth_client, test_data):
        """
        用例编号：SEARCH-N03
        用例名称：按价格排序搜索成功
        前置条件：已登录
        请求参数：keyword=手机，orderBy=price
        断言内容：
          1. HTTP 状态码 = 200
          2. resultCode = 2000
          3. 分页结构完整
          4. totalCount >= 1
        """
        case = test_data["search_with_order_by"]
        resp = auth_client.search(
            {"keyword": case["keyword"], "orderBy": case["orderBy"]}
        )
        # 断言1：HTTP 状态码
        assert_status_code(resp, 200)
        # 断言2：业务成功码
        assert_result_code(resp, case["expected_result_code"])
        # 断言3：分页结构完整
        assert_search_page_structure(resp)
        # 断言4：有命中结果
        assert resp.json()["data"]["totalCount"] >= 1

    # ==========================================================================
    # 二、参数验证（SEARCH-P）— 缺失参数 / 错误类型 / 边界值
    # 数据来源：data/test_data.json → search_param_cases
    # --------------------------------------------------------------------------
    # SEARCH-P01 missing_keyword          缺失 keyword
    # SEARCH-P02 empty_keyword            keyword 为空串
    # SEARCH-P03 pageNumber_wrong_type    pageNumber 类型错误（abc）
    # SEARCH-P04 goodsCategoryId_wrong_type  goodsCategoryId 类型错误（xyz）
    # SEARCH-P05 pageNumber_zero_boundary pageNumber=0 边界
    # SEARCH-P06 pageNumber_one_boundary  pageNumber=1 边界
    # SEARCH-P07 pageNumber_huge_boundary pageNumber=99999 边界
    # SEARCH-P08 keyword_too_long_boundary 超长 keyword 边界
    # ==========================================================================

    @pytest.mark.parametrize(
        "case",
        _load_search_cases("search_param_cases"),
        ids=lambda c: c["case_id"],
    )
    def test_search_param_validation(self, auth_client, case):
        """
        用例编号：SEARCH-P01 ~ SEARCH-P08（见上方清单，对应 case_id）
        用例名称：搜索参数校验（缺失 / 错误类型 / 边界）
        前置条件：已登录
        断言内容（按 case 配置选择性执行）：
          1. HTTP 状态码 = 200
          2. resultCode = case.expected_result_code
             - 缺失/空 keyword、错误类型 → 5000
             - 合法边界（0/1/极大页、超长词）→ 2000
          3. 若配置 expected_msg_contains：message 包含指定文案（如「参数」）
          4. 若配置 expect_page_structure：校验分页结构
          5. 若配置 expect_empty_list：totalCount=0 且 list=[]
          6. 若配置 expect_empty_list_only：list=[] 且 currPage=请求页码
             （超大页：list 空但 totalCount 仍为命中总数）
        """
        resp = auth_client.search(case["params"])
        # 断言1：HTTP 状态码
        assert_status_code(resp, 200)
        # 断言2：业务 resultCode（见各 case 期望）
        assert_result_code(resp, case["expected_result_code"])
        # 断言3：错误文案（可选）
        if case.get("expected_msg_contains"):
            assert_error_message(resp, case["expected_msg_contains"])
        # 断言4：分页结构（可选，成功边界场景）
        if case.get("expect_page_structure"):
            assert_search_page_structure(resp)
        # 断言5：空结果且 totalCount=0（可选）
        if case.get("expect_empty_list"):
            assert_field_equals(resp, "data.totalCount", 0)
            assert resp.json()["data"]["list"] == []
        # 断言6：仅 list 为空、currPage 与请求一致（可选，超大页）
        if case.get("expect_empty_list_only"):
            assert resp.json()["data"]["list"] == []
            assert_field_equals(resp, "data.currPage", case["params"]["pageNumber"])

    # ==========================================================================
    # 三、权限验证（SEARCH-A）— 未登录 / 无效 Token / Token 过期 / 无权限
    # 数据来源：data/test_data.json → search_auth_cases
    # --------------------------------------------------------------------------
    # SEARCH-A01 no_token                   未携带 token
    # SEARCH-A02 invalid_token              无效 token
    # SEARCH-A03 expired_token_after_logout 登出后旧 token（过期/失效）
    # SEARCH-A04 no_permission_admin_token  管理员 token 访问前台（无权限）
    # ==========================================================================

    @pytest.mark.parametrize(
        "case",
        _load_search_cases("search_auth_cases"),
        ids=lambda c: c["case_id"],
    )
    def test_search_auth_validation(self, api_client, user_credentials, case):
        """
        用例编号：SEARCH-A01 ~ SEARCH-A04（见上方清单，对应 case_id）
        用例名称：搜索接口权限与鉴权校验
        前置条件：按 mode 构造认证态
          - no_token：清除 token
          - invalid_token：写入非法 token
          - expired_after_logout：登录后登出，再用旧 token
          - admin_token：后台管理员登录拿到的 token
        断言内容：
          1. HTTP 状态码 = 200
          2. resultCode = 4100（未登录 / token 无效 / 跨端无权限）
          3. message 包含 case.expected_msg_contains（如「登录」「认证」）
        """
        mode = case["mode"]
        # 按场景准备鉴权状态
        if mode == "no_token":
            # SEARCH-A01：未登录
            api_client.clear_auth()
        elif mode == "invalid_token":
            # SEARCH-A02：无效 token
            api_client.set_token("invalid_token_xxx")
        elif mode == "expired_after_logout":
            # SEARCH-A03：Token 过期/失效（登出后复用旧 token）
            api_client.login(user_credentials["username"], user_credentials["password"])
            old_token = api_client.token
            api_client.logout()
            api_client.set_token(old_token)
        elif mode == "admin_token":
            # SEARCH-A04：无权限（管理员 token 访问前台搜索）
            api_client.admin_login(ADMIN_USERNAME, ADMIN_PASSWORD)
        else:
            pytest.fail(f"未知 auth mode: {mode}")

        resp = api_client.search(case["params"])
        # 断言1：HTTP 状态码
        assert_status_code(resp, 200)
        # 断言2：鉴权失败业务码
        assert_result_code(resp, case["expected_result_code"])
        # 断言3：错误文案包含关键字
        if case.get("expected_msg_contains"):
            assert_error_message(resp, case["expected_msg_contains"])

    # ==========================================================================
    # 四、业务逻辑（SEARCH-B）— 各种业务状态
    # 数据来源：data/test_data.json → search_business_cases
    # --------------------------------------------------------------------------
    # SEARCH-B01 no_match_keyword                 无匹配关键字 → 空列表
    # SEARCH-B02 filter_by_first_category         按一级分类过滤
    # SEARCH-B03 filter_by_nonexistent_category   不存在的三级分类 → 空列表
    # SEARCH-B04 order_by_new                     按新品排序
    # SEARCH-B05 keyword_and_category_combo       关键字 + 一级分类组合
    # SEARCH-B06 test_search_pagination_curr_page 分页 currPage 正确（独立方法）
    # ==========================================================================

    @pytest.mark.parametrize(
        "case",
        _load_search_cases("search_business_cases"),
        ids=lambda c: c["case_id"],
    )
    def test_search_business_states(self, auth_client, case):
        """
        用例编号：SEARCH-B01 ~ SEARCH-B05（见上方清单，对应 case_id）
        用例名称：搜索业务状态（无匹配 / 分类过滤 / 排序等）
        前置条件：已登录
        断言内容：
          1. HTTP 状态码 = 200
          2. resultCode = case.expected_result_code（成功场景为 2000）
          3. 分页结构完整
          4. 若 expect_empty_list：totalCount=0 且 list=[]
          5. 若 expect_min_total：totalCount >= 下限
        """
        resp = auth_client.search(case["params"])
        # 断言1：HTTP 状态码
        assert_status_code(resp, 200)
        # 断言2：业务 resultCode
        assert_result_code(resp, case["expected_result_code"])
        # 断言3：分页结构完整
        assert_search_page_structure(resp)
        data = resp.json()["data"]
        # 断言4：空结果（可选）
        if case.get("expect_empty_list"):
            assert data["totalCount"] == 0
            assert data["list"] == []
        # 断言5：命中条数下限（可选）
        if case.get("expect_min_total") is not None:
            assert data["totalCount"] >= case["expect_min_total"]

    def test_search_pagination_curr_page(self, auth_client, test_data):
        """
        用例编号：SEARCH-B06
        用例名称：分页页码 currPage 与请求一致
        前置条件：已登录
        请求参数：keyword=手机，分别 pageNumber=1 与 pageNumber=2
        断言内容：
          第 1 页：
            1. resultCode = 2000
            2. data.currPage = 1
          第 2 页：
            3. resultCode = 2000
            4. 响应含 resultCode/message/data
            5. data.currPage = 2
        """
        keyword = test_data["search_happy"]["keyword"]
        resp = auth_client.search({"keyword": keyword, "pageNumber": 1})
        # 断言1：第 1 页业务成功
        assert_result_code(resp, 2000)
        # 断言2：currPage 为 1
        assert_field_equals(resp, "data.currPage", 1)

        resp2 = auth_client.get(
            SEARCH_PATH, params={"keyword": keyword, "pageNumber": 2}
        )
        # 断言3：第 2 页业务成功
        assert_result_code(resp2, 2000)
        # 断言4：顶层字段存在
        assert_json_keys(resp2, ["resultCode", "message", "data"])
        # 断言5：currPage 为 2
        assert_field_equals(resp2, "data.currPage", 2)

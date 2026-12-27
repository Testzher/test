"""
新蜂商城核心业务链路自动化用例（端到端 Flow）

链路：注册 → 登录 → 浏览首页 → 查看商品详情 → 加购 → 添加收货地址 → 生成订单 → 支付

用例编号：FLOW-E2E-01
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from config import (
    ADDRESS_PATH,
    GOODS_DETAIL_PATH,
    INDEX_INFOS_PATH,
    ORDER_DETAIL_PATH,
    PAY_SUCCESS_PATH,
    SAVE_ORDER_PATH,
    SHOP_CART_PATH,
    SHOP_CART_SETTLE_PATH,
    USER_INFO_PATH,
)
from utils.assertions import (
    assert_field_equals,
    assert_json_keys,
    assert_result_code,
    assert_status_code,
)


def _unique_mobile() -> str:
    """生成符合 ^1[3-9]\\d{9}$ 的唯一手机号，避免注册冲突。"""
    tail = int(time.time() * 1000) % 100_000_000
    return f"138{tail:08d}"


def _as_int(value: Any) -> int:
    return int(value)


class TestOrderFlow:
    """注册到支付的完整业务链路。"""

    def test_register_to_pay_happy_path(self, api_client, test_data):
        """
        用例编号：FLOW-E2E-01
        用例名称：新用户下单并支付成功
        前置条件：服务可用，首页存在可售商品且库存充足
        步骤与断言见方法内各 Step 注释
        """
        flow = test_data["order_flow"]
        http_ok = flow.get("expected_http_status", 200)
        biz_ok = flow.get("expected_result_code", 2000)
        password = flow["password"]
        goods_count = flow["goods_count"]
        pay_type = flow["pay_type"]
        address_payload = dict(flow["address"])
        login_name = _unique_mobile()
        address_payload["userPhone"] = login_name

        # ----------------------------------------------------------------------
        # Step 1：用户注册 POST /api/v1/user/register
        # ----------------------------------------------------------------------
        resp_reg = api_client.register(login_name, password)
        assert_status_code(resp_reg, http_ok)
        assert_result_code(resp_reg, biz_ok)
        assert_json_keys(resp_reg, ["resultCode", "message", "data"])

        # ----------------------------------------------------------------------
        # Step 2：用户登录 POST /api/v1/user/login
        # ----------------------------------------------------------------------
        resp_login = api_client.login(login_name, password)
        assert_status_code(resp_login, http_ok)
        assert_result_code(resp_login, biz_ok)
        token = resp_login.json().get("data")
        assert isinstance(token, str) and len(token) == 32, (
            f"登录应返回 32 位 token，实际={token!r}"
        )
        assert api_client.token == token, "客户端应写入登录 token"

        resp_info = api_client.get(USER_INFO_PATH)
        assert_status_code(resp_info, http_ok)
        assert_result_code(resp_info, biz_ok)
        assert_field_equals(resp_info, "data.loginName", login_name)

        # ----------------------------------------------------------------------
        # Step 3：浏览首页 GET /api/v1/index-infos
        # ----------------------------------------------------------------------
        resp_index = api_client.get(INDEX_INFOS_PATH)
        assert_status_code(resp_index, http_ok)
        assert_result_code(resp_index, biz_ok)
        assert_json_keys(resp_index, ["resultCode", "message", "data"])
        index_data = resp_index.json()["data"]
        assert isinstance(index_data, dict), "首页 data 应为对象"
        for key in ("carousels", "hotGoodses", "newGoodses", "recommendGoodses"):
            assert key in index_data, f"首页缺少字段: {key}"
            assert isinstance(index_data[key], list), f"{key} 应为列表"

        goods_candidates = (
            index_data.get("hotGoodses")
            or index_data.get("newGoodses")
            or index_data.get("recommendGoodses")
            or []
        )
        assert goods_candidates, "首页无可用商品，无法继续下单链路"
        goods_id = _as_int(goods_candidates[0]["goodsId"])
        index_goods_name = goods_candidates[0].get("goodsName")
        index_selling_price = goods_candidates[0].get("sellingPrice")

        # ----------------------------------------------------------------------
        # Step 4：查看商品详情 GET /api/v1/goods/detail/{goodsId}
        # ----------------------------------------------------------------------
        resp_detail = api_client.get(GOODS_DETAIL_PATH.format(goodsId=goods_id))
        assert_status_code(resp_detail, http_ok)
        assert_result_code(resp_detail, biz_ok)
        detail = resp_detail.json()["data"]
        assert isinstance(detail, dict), "商品详情 data 应为对象"
        for key in (
            "goodsId",
            "goodsName",
            "goodsIntro",
            "goodsCoverImg",
            "sellingPrice",
            "originalPrice",
            "stockNum",
        ):
            assert key in detail, f"商品详情缺少字段: {key}"
        assert _as_int(detail["goodsId"]) == goods_id
        if index_goods_name is not None:
            assert detail["goodsName"] == index_goods_name
        if index_selling_price is not None:
            assert float(detail["sellingPrice"]) == float(index_selling_price)
        stock_num = _as_int(detail["stockNum"])
        assert stock_num >= goods_count, (
            f"库存不足：stockNum={stock_num}，需购买={goods_count}"
        )
        selling_price = float(detail["sellingPrice"])

        # ----------------------------------------------------------------------
        # Step 5：添加商品到购物车 POST /api/v1/shop-cart
        # ----------------------------------------------------------------------
        resp_add_cart = api_client.post(
            SHOP_CART_PATH,
            json={"goodsId": goods_id, "goodsCount": goods_count},
        )
        assert_status_code(resp_add_cart, http_ok)
        assert_result_code(resp_add_cart, biz_ok)

        resp_cart = api_client.get(SHOP_CART_PATH)
        assert_status_code(resp_cart, http_ok)
        assert_result_code(resp_cart, biz_ok)
        cart_list = resp_cart.json()["data"]
        assert isinstance(cart_list, list) and cart_list, "加购后购物车不应为空"
        matched = [item for item in cart_list if _as_int(item.get("goodsId")) == goods_id]
        assert matched, f"购物车未找到商品 goodsId={goods_id}"
        cart_item = matched[0]
        for key in ("cartItemId", "goodsId", "goodsCount", "goodsName", "sellingPrice"):
            assert key in cart_item, f"购物项缺少字段: {key}"
        assert _as_int(cart_item["goodsCount"]) == goods_count
        assert float(cart_item["sellingPrice"]) == selling_price
        cart_item_id = _as_int(cart_item["cartItemId"])

        # ----------------------------------------------------------------------
        # Step 6：添加收货地址 POST /api/v1/address
        # ----------------------------------------------------------------------
        resp_addr = api_client.post(ADDRESS_PATH, json=address_payload)
        assert_status_code(resp_addr, http_ok)
        assert_result_code(resp_addr, biz_ok)
        # 成功时 data 可能为 true 或 null，以 resultCode + 列表回查为准

        resp_addr_list = api_client.get(ADDRESS_PATH)
        assert_status_code(resp_addr_list, http_ok)
        assert_result_code(resp_addr_list, biz_ok)
        addr_list = resp_addr_list.json()["data"]
        assert isinstance(addr_list, list) and addr_list, "地址列表不应为空"
        matched_addr = [
            a
            for a in addr_list
            if a.get("detailAddress") == address_payload["detailAddress"]
            and a.get("userPhone") == address_payload["userPhone"]
        ]
        assert matched_addr, "未找到刚添加的收货地址"
        address = matched_addr[0]
        for key in (
            "addressId",
            "userName",
            "userPhone",
            "provinceName",
            "cityName",
            "regionName",
            "detailAddress",
        ):
            assert key in address, f"地址缺少字段: {key}"
        assert address["userName"] == address_payload["userName"]
        assert address["provinceName"] == address_payload["provinceName"]
        address_id = _as_int(address["addressId"])

        # ----------------------------------------------------------------------
        # Step 7：生成订单（结算校验 + saveOrder）
        # ----------------------------------------------------------------------
        resp_settle = api_client.get(
            SHOP_CART_SETTLE_PATH,
            params=[("cartItemIds", cart_item_id)],
        )
        assert_status_code(resp_settle, http_ok)
        assert_result_code(resp_settle, biz_ok)
        settle_list = resp_settle.json()["data"]
        assert isinstance(settle_list, list) and len(settle_list) == 1
        assert _as_int(settle_list[0]["cartItemId"]) == cart_item_id
        assert _as_int(settle_list[0]["goodsId"]) == goods_id
        expected_total = round(selling_price * goods_count, 2)

        resp_order = api_client.post(
            SAVE_ORDER_PATH,
            json={"addressId": address_id, "cartItemIds": [cart_item_id]},
        )
        assert_status_code(resp_order, http_ok)
        assert_result_code(resp_order, biz_ok)
        order_no = resp_order.json().get("data")
        assert isinstance(order_no, str) and order_no, f"应返回订单号，实际={order_no!r}"

        resp_order_detail = api_client.get(ORDER_DETAIL_PATH.format(orderNo=order_no))
        assert_status_code(resp_order_detail, http_ok)
        assert_result_code(resp_order_detail, biz_ok)
        order = resp_order_detail.json()["data"]
        assert order.get("orderNo") == order_no
        assert _as_int(order.get("orderStatus")) == flow["order_status_pending_pay"]
        assert float(order.get("totalPrice")) == pytest.approx(expected_total)
        assert address_payload["userName"] in str(order.get("userName", ""))
        assert address_payload["userPhone"] in str(order.get("userPhone", ""))
        items = order.get("newBeeMallOrderItemVOS") or []
        assert items, "订单项列表不应为空"
        assert _as_int(items[0].get("goodsId")) == goods_id
        assert _as_int(items[0].get("goodsCount")) == goods_count

        # 下单后对应购物项应从购物车移除
        resp_cart_after = api_client.get(SHOP_CART_PATH)
        assert_result_code(resp_cart_after, biz_ok)
        cart_after = resp_cart_after.json()["data"] or []
        assert all(_as_int(i.get("cartItemId")) != cart_item_id for i in cart_after), (
            "生成订单后购物项应已结算移除"
        )

        # ----------------------------------------------------------------------
        # Step 8：模拟支付 GET /api/v1/paySuccess
        # ----------------------------------------------------------------------
        resp_pay = api_client.get(
            PAY_SUCCESS_PATH,
            params={"orderNo": order_no, "payType": pay_type},
        )
        assert_status_code(resp_pay, http_ok)
        assert_result_code(resp_pay, biz_ok)

        resp_paid = api_client.get(ORDER_DETAIL_PATH.format(orderNo=order_no))
        assert_status_code(resp_paid, http_ok)
        assert_result_code(resp_paid, biz_ok)
        paid_order = resp_paid.json()["data"]
        assert paid_order.get("orderNo") == order_no
        assert _as_int(paid_order.get("orderStatus")) == flow["order_status_paid"], (
            f"支付后订单状态应为已支付(1)，实际={paid_order.get('orderStatus')}"
        )
        assert _as_int(paid_order.get("payType")) == pay_type
        assert paid_order.get("payTime"), "支付成功后应有 payTime"
        assert float(paid_order.get("totalPrice")) == pytest.approx(expected_total)

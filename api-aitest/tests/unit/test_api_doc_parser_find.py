"""ApiCatalog.find：短路径不得误匹配 manage-api 模板路径。"""

from __future__ import annotations

from tools.api_doc_parser import ApiCatalog, Endpoint


def _catalog() -> ApiCatalog:
    return ApiCatalog(
        title="t",
        version="1",
        source_format="test",
        endpoints=[
            Endpoint("GET", "/manage-api/v1/carousels/{id}", summary="轮播", auth=True, path_params=["id"]),
            Endpoint("GET", "/api/v1/index-infos", summary="首页", auth=False),
            Endpoint("GET", "/api/v1/shop-cart", summary="购物车", auth=True),
            Endpoint("GET", "/api/v1/address", summary="地址列表", auth=True),
            Endpoint("GET", "/api/v1/paySuccess", summary="支付", auth=False, query_params=["orderNo", "payType"]),
            Endpoint("PUT", "/api/v1/shop-cart", summary="改购物车", auth=True),
            Endpoint("PUT", "/manage-api/v1/goods/status/{sellStatus}", summary="改销售状态", auth=True, path_params=["sellStatus"]),
        ],
    )


def test_short_index_infos_not_carousels():
    cat = _catalog()
    ep = cat.find("GET", "/index-infos")
    assert ep is not None
    assert ep.path == "/api/v1/index-infos"


def test_short_shop_cart_not_carousels():
    cat = _catalog()
    ep = cat.find("GET", "/shop-cart")
    assert ep is not None
    assert ep.path == "/api/v1/shop-cart"


def test_short_pay_success_not_carousels():
    cat = _catalog()
    ep = cat.find("GET", "/paySuccess")
    assert ep is not None
    assert ep.path == "/api/v1/paySuccess"


def test_put_shop_cart_not_manage_goods_status():
    cat = _catalog()
    ep = cat.find("PUT", "/shop-cart")
    assert ep is not None
    assert ep.path == "/api/v1/shop-cart"


def test_abs_api_path_exact():
    cat = _catalog()
    ep = cat.find("GET", "/api/v1/address")
    assert ep is not None
    assert ep.path == "/api/v1/address"

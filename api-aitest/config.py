import os
from pathlib import Path

# 项目根目录（本文件所在目录），用于拼接日志、报告、测试数据等相对路径
ROOT_DIR = Path(__file__).resolve().parent

# 环境标识 → 默认 Base URL（可被 API_AITEST_BASE_URL 覆盖）
ENVIRONMENTS = {
    "dev": "http://localhost:28019",
    "staging": "http://localhost:28019",
    "prod": "http://localhost:28019",
}

# 当前测试环境：dev / staging / prod（执行 API 可通过环境变量注入）
TEST_ENV = os.getenv("API_AITEST_ENV", "dev").strip().lower() or "dev"

# 被测接口的根地址，例如 http://localhost:28019（不要末尾斜杠也可，客户端会处理）
BASE_URL = (
    os.getenv("API_AITEST_BASE_URL")
    or ENVIRONMENTS.get(TEST_ENV)
    or ENVIRONMENTS["dev"]
)
# 单次 HTTP 请求超时时间，单位：秒
TIMEOUT = int(os.getenv("API_AITEST_TIMEOUT", "10"))

# 前台登录接口（密码需 MD5 后以 passwordMd5 提交）
LOGIN_PATH = "/api/v1/user/login"
# 前台注册（密码字段名为 password，需 MD5）
REGISTER_PATH = "/api/v1/user/register"
# 前台登出（用于制造 token 失效）
LOGOUT_PATH = "/api/v1/user/logout"
# 商品搜索
SEARCH_PATH = "/api/v1/search"
# 获取当前用户信息
USER_INFO_PATH = "/api/v1/user/info"
# 首页数据
INDEX_INFOS_PATH = "/api/v1/index-infos"
# 商品详情
GOODS_DETAIL_PATH = "/api/v1/goods/detail/{goodsId}"
# 购物车
SHOP_CART_PATH = "/api/v1/shop-cart"
SHOP_CART_SETTLE_PATH = "/api/v1/shop-cart/settle"
# 收货地址
ADDRESS_PATH = "/api/v1/address"
# 生成订单 / 支付 / 订单详情
SAVE_ORDER_PATH = "/api/v1/saveOrder"
PAY_SUCCESS_PATH = "/api/v1/paySuccess"
ORDER_DETAIL_PATH = "/api/v1/order/{orderNo}"
# 后台管理员登录（用于跨端 token / 无权限探测）
ADMIN_LOGIN_PATH = "/manage-api/v1/adminUser/login"
# 登录成功响应中 token 字段路径（新蜂在 data 字符串中返回 token）
TOKEN_JSON_PATH = "data"

# 种子用户（见 newbee_mall_db_v2_schema.sql），明文密码客户端内会 MD5
USERNAME = "13700002703"
PASSWORD = "123456789"
# 管理员账号（跨端 token 场景）
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "123456"

# 日志级别：DEBUG / INFO / WARNING / ERROR / CRITICAL
LOG_LEVEL = "INFO"
# 日志文件所在目录
LOG_DIR = ROOT_DIR / "logs"
# 主日志文件完整路径
LOG_FILE = LOG_DIR / "api-test.log"
# HTML 测试报告输出目录（与 pytest.ini 中 --html 路径对应）
REPORT_DIR = ROOT_DIR / "reports"
# 参数化测试数据文件路径（供 fixtures / 用例读取；执行隔离时可覆盖）
_DATA_OVERRIDE = os.getenv("API_AITEST_DATA_FILE", "").strip()
DATA_FILE = Path(_DATA_OVERRIDE) if _DATA_OVERRIDE else (ROOT_DIR / "data" / "test_data.json")

# 单次执行产物根目录（报告 / 日志 / 失败附件）
RUNS_DIR = ROOT_DIR / "reports" / "runs"

# 测试用例清单 — api-flow-2.0-flows.yaml

- 项目：`default` / 版本：`1.0.0`
- 生成时间：2026-08-06T09:46:10
- 合计：**226** （正向 7 / 反向 135 / 边界 84）

> pytest 脚本为执行薄封装；本清单与同目录 `*_catalog.json` 含全部用例明细。

## P0 — 公共前置（注册 + 登录）

正向 1 / 反向 8 / 边界 4

### 正向用例（Happy Path）

| 用例编号 | 名称 | 说明 |
| --- | --- | --- |
| `P0-H01` | 公共前置（注册 + 登录） | 多数场景复用本前置；下文记为「← P0」。 |

### 反向用例（异常 / 参数校验）

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `P0-N-s1-missing_loginName` | 用户注册缺失loginName | POST | `/api/v1/user/register` | 否 | body={"password": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `P0-N-s1-missing_password` | 用户注册缺失password | POST | `/api/v1/user/register` | 否 | body={"loginName": "13885980770"} | 5000,5001,416,4100,4000,4400 |
| `P0-N-s1-empty_loginName` | 用户注册loginName为空 | POST | `/api/v1/user/register` | 否 | body={"loginName": "", "password": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `P0-N-s1-empty_password` | 用户注册password为空 | POST | `/api/v1/user/register` | 否 | body={"loginName": "13885980770", "password": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `P0-N-s2-missing_loginName` | 登录接口缺失loginName | POST | `/api/v1/user/login` | 否 | body={"passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `P0-N-s2-missing_passwordMd5` | 登录接口缺失passwordMd5 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770"} | 5000,5001,416,4100,4000,4400 |
| `P0-N-s2-empty_loginName` | 登录接口loginName为空 | POST | `/api/v1/user/login` | 否 | body={"loginName": "", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `P0-N-s2-empty_passwordMd5` | 登录接口passwordMd5为空 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770", "passwordMd5": ""} | 5000,5001,416,4100,2000,4000,4400 |

### 边界值用例

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `P0-B-s1-loginName_too_long` | 用户注册loginName超长 | POST | `/api/v1/user/register` | 否 | body={"loginName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "password": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `P0-B-s1-password_too_long` | 用户注册password超长 | POST | `/api/v1/user/register` | 否 | body={"loginName": "13885980770", "password": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `P0-B-s2-loginName_too_long` | 登录接口loginName超长 | POST | `/api/v1/user/login` | 否 | body={"loginName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `P0-B-s2-passwordMd5_too_long` | 登录接口passwordMd5超长 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770", "passwordMd5": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |

## F1 — 主购物流（注册 → 支付）

正向 1 / 反向 50 / 边界 33

### 正向用例（Happy Path）

| 用例编号 | 名称 | 说明 |
| --- | --- | --- |
| `F1-H01` | 主购物流（注册 → 支付） | 同 **P0.1 / P0.2**。 |

### 反向用例（异常 / 参数校验）

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F1-N-s1-missing_loginName` | 用户注册缺失loginName | POST | `/api/v1/user/register` | 否 | body={"password": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s1-missing_password` | 用户注册缺失password | POST | `/api/v1/user/register` | 否 | body={"loginName": "13885980770"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s1-empty_loginName` | 用户注册loginName为空 | POST | `/api/v1/user/register` | 否 | body={"loginName": "", "password": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s1-empty_password` | 用户注册password为空 | POST | `/api/v1/user/register` | 否 | body={"loginName": "13885980770", "password": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s2-missing_loginName` | 登录接口缺失loginName | POST | `/api/v1/user/login` | 否 | body={"passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s2-missing_passwordMd5` | 登录接口缺失passwordMd5 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s2-empty_loginName` | 登录接口loginName为空 | POST | `/api/v1/user/login` | 否 | body={"loginName": "", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s2-empty_passwordMd5` | 登录接口passwordMd5为空 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770", "passwordMd5": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s4-no_token` | 商品详情接口未登录 | GET | `/api/v1/goods/detail/{goodsId}` | 清token | - | 416,4100,5000 |
| `F1-N-s5-no_token` | 添加商品到购物车接口未登录 | POST | `/api/v1/shop-cart` | 清token | body={"goodsCount": 1, "goodsId": 1} | 416,4100,5000 |
| `F1-N-s5-missing_goodsCount` | 添加商品到购物车接口缺失goodsCount | POST | `/api/v1/shop-cart` | 是 | body={"goodsId": 1} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s5-missing_goodsId` | 添加商品到购物车接口缺失goodsId | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s5-empty_goodsCount` | 添加商品到购物车接口goodsCount为空 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": "", "goodsId": 1} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s5-wrongtype_goodsCount` | 添加商品到购物车接口goodsCount类型错误 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": "abc", "goodsId": 1} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s5-empty_goodsId` | 添加商品到购物车接口goodsId为空 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s5-wrongtype_goodsId` | 添加商品到购物车接口goodsId类型错误 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": "abc"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s6-no_token` | 购物车列表(网页移动端不分页)未登录 | GET | `/api/v1/shop-cart` | 清token | - | 416,4100,5000 |
| `F1-N-s7-no_token` | 添加地址未登录 | POST | `/api/v1/address` | 清token | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 416,4100,5000 |
| `F1-N-s7-missing_cityName` | 添加地址缺失cityName | POST | `/api/v1/address` | 是 | body={"defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-missing_defaultFlag` | 添加地址缺失defaultFlag | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-missing_detailAddress` | 添加地址缺失detailAddress | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-missing_provinceName` | 添加地址缺失provinceName | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-missing_regionName` | 添加地址缺失regionName | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-missing_userName` | 添加地址缺失userName | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-missing_userPhone` | 添加地址缺失userPhone | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-empty_cityName` | 添加地址cityName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s7-empty_defaultFlag` | 添加地址defaultFlag为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s7-wrongtype_defaultFlag` | 添加地址defaultFlag类型错误 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "abc", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s7-empty_detailAddress` | 添加地址detailAddress为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s7-empty_provinceName` | 添加地址provinceName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s7-empty_regionName` | 添加地址regionName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s7-empty_userName` | 添加地址userName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s7-empty_userPhone` | 添加地址userPhone为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s8-no_token` | 我的收货地址列表未登录 | GET | `/api/v1/address` | 清token | - | 416,4100,5000 |
| `F1-N-s9-no_token` | 根据购物项id数组查询购物项明细未登录 | GET | `/api/v1/shop-cart/settle` | 清token | query={"cartItemIds": "1"} | 416,4100,5000 |
| `F1-N-s9-missing_cartItemIds` | 根据购物项id数组查询购物项明细缺失cartItemIds | GET | `/api/v1/shop-cart/settle` | 是 | - | 5000,5001,416,4100,4000,4400 |
| `F1-N-s9-empty_cartItemIds` | 根据购物项id数组查询购物项明细cartItemIds为空 | GET | `/api/v1/shop-cart/settle` | 是 | query={"cartItemIds": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s10-no_token` | 生成订单接口未登录 | POST | `/api/v1/saveOrder` | 清token | body={"addressId": 1, "cartItemIds": "1"} | 416,4100,5000 |
| `F1-N-s10-missing_addressId` | 生成订单接口缺失addressId | POST | `/api/v1/saveOrder` | 是 | body={"cartItemIds": "1"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s10-missing_cartItemIds` | 生成订单接口缺失cartItemIds | POST | `/api/v1/saveOrder` | 是 | body={"addressId": 1} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s10-empty_addressId` | 生成订单接口addressId为空 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": "", "cartItemIds": "1"} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s10-wrongtype_addressId` | 生成订单接口addressId类型错误 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": "abc", "cartItemIds": "1"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s10-empty_cartItemIds` | 生成订单接口cartItemIds为空 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": 1, "cartItemIds": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s11-no_token` | 订单详情接口未登录 | GET | `/api/v1/order/{orderNo}` | 清token | - | 416,4100,5000 |
| `F1-N-s12-missing_orderNo` | 模拟支付成功回调接口（Mock）缺失orderNo | GET | `/api/v1/paySuccess` | 否 | query={"payType": 1} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s12-missing_payType` | 模拟支付成功回调接口（Mock）缺失payType | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "1"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s12-empty_orderNo` | 模拟支付成功回调接口（Mock）orderNo为空 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "", "payType": 1} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s12-empty_payType` | 模拟支付成功回调接口（Mock）payType为空 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "1", "payType": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F1-N-s12-wrongtype_payType` | 模拟支付成功回调接口（Mock）payType类型错误 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "1", "payType": "abc"} | 5000,5001,416,4100,4000,4400 |
| `F1-N-s13-no_token` | 订单详情接口未登录 | GET | `/api/v1/order/{orderNo}` | 清token | - | 416,4100,5000 |

### 边界值用例

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F1-B-s1-loginName_too_long` | 用户注册loginName超长 | POST | `/api/v1/user/register` | 否 | body={"loginName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "password": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s1-password_too_long` | 用户注册password超长 | POST | `/api/v1/user/register` | 否 | body={"loginName": "13885980770", "password": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s2-loginName_too_long` | 登录接口loginName超长 | POST | `/api/v1/user/login` | 否 | body={"loginName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s2-passwordMd5_too_long` | 登录接口passwordMd5超长 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770", "passwordMd5": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsCount_zero` | 添加商品到购物车接口goodsCount=0 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 0, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsCount_one` | 添加商品到购物车接口goodsCount=1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsCount_huge` | 添加商品到购物车接口goodsCount=99999 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 99999, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsCount_negative` | 添加商品到购物车接口goodsCount=-1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": -1, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsId_zero` | 添加商品到购物车接口goodsId=0 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 0} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsId_one` | 添加商品到购物车接口goodsId=1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsId_huge` | 添加商品到购物车接口goodsId=99999 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 99999} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s5-goodsId_negative` | 添加商品到购物车接口goodsId=-1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": -1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-cityName_too_long` | 添加地址cityName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-defaultFlag_zero` | 添加地址defaultFlag=0 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": 0, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-defaultFlag_one` | 添加地址defaultFlag=1 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": 1, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-defaultFlag_huge` | 添加地址defaultFlag=99999 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": 99999, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-defaultFlag_negative` | 添加地址defaultFlag=-1 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": -1, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-detailAddress_too_long` | 添加地址detailAddress超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-provinceName_too_long` | 添加地址provinceName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-regionName_too_long` | 添加地址regionName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-userName_too_long` | 添加地址userName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s7-userPhone_too_long` | 添加地址userPhone超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s9-cartItemIds_too_long` | 根据购物项id数组查询购物项明细cartItemIds超长 | GET | `/api/v1/shop-cart/settle` | 是 | query={"cartItemIds": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s10-addressId_zero` | 生成订单接口addressId=0 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": 0, "cartItemIds": "1"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s10-addressId_one` | 生成订单接口addressId=1 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": 1, "cartItemIds": "1"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s10-addressId_huge` | 生成订单接口addressId=99999 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": 99999, "cartItemIds": "1"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s10-addressId_negative` | 生成订单接口addressId=-1 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": -1, "cartItemIds": "1"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s10-cartItemIds_too_long` | 生成订单接口cartItemIds超长 | POST | `/api/v1/saveOrder` | 是 | body={"addressId": 1, "cartItemIds": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s12-orderNo_too_long` | 模拟支付成功回调接口（Mock）orderNo超长 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "payType": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s12-payType_zero` | 模拟支付成功回调接口（Mock）payType=0 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "1", "payType": 0} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s12-payType_one` | 模拟支付成功回调接口（Mock）payType=1 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "1", "payType": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s12-payType_huge` | 模拟支付成功回调接口（Mock）payType=99999 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "1", "payType": 99999} | 2000,5000,5001,416,4100,4000,4400 |
| `F1-B-s12-payType_negative` | 模拟支付成功回调接口（Mock）payType=-1 | GET | `/api/v1/paySuccess` | 否 | query={"orderNo": "1", "payType": -1} | 2000,5000,5001,416,4100,4000,4400 |

## F2 — 浏览 / 分类 / 搜索找货

正向 1 / 反向 1 / 边界 0

### 正向用例（Happy Path）

| 用例编号 | 名称 | 说明 |
| --- | --- | --- |
| `F2-H01` | 浏览 / 分类 / 搜索找货 | 目标：验证无需下单即可完成的「找货」链路，并产出可复用的 `goodsId`。 |

### 反向用例（异常 / 参数校验）

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F2-N-s3-no_token` | 商品详情接口未登录 | GET | `/api/v1/goods/detail/{goodsId}` | 清token | - | 416,4100,5000 |

### 边界值用例

（无）

## F3 — 购物车维护

正向 1 / 反向 16 / 边界 16

### 正向用例（Happy Path）

| 用例编号 | 名称 | 说明 |
| --- | --- | --- |
| `F3-H01` | 购物车维护 | 前置：**P0** + 至少一个可售 `goodsId`（来自 F1 Step 3～4 或 F2）。 |

### 反向用例（异常 / 参数校验）

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F3-N-s1-no_token` | 添加商品到购物车接口未登录 | POST | `/api/v1/shop-cart` | 清token | body={"goodsCount": 1, "goodsId": 1} | 416,4100,5000 |
| `F3-N-s1-missing_goodsCount` | 添加商品到购物车接口缺失goodsCount | POST | `/api/v1/shop-cart` | 是 | body={"goodsId": 1} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s1-missing_goodsId` | 添加商品到购物车接口缺失goodsId | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s1-empty_goodsCount` | 添加商品到购物车接口goodsCount为空 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": "", "goodsId": 1} | 5000,5001,416,4100,2000,4000,4400 |
| `F3-N-s1-wrongtype_goodsCount` | 添加商品到购物车接口goodsCount类型错误 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": "abc", "goodsId": 1} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s1-empty_goodsId` | 添加商品到购物车接口goodsId为空 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F3-N-s1-wrongtype_goodsId` | 添加商品到购物车接口goodsId类型错误 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": "abc"} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s2-no_token` | 购物车列表(网页移动端不分页)未登录 | GET | `/api/v1/shop-cart` | 清token | - | 416,4100,5000 |
| `F3-N-s3-no_token` | 修改购物项数据未登录 | PUT | `/api/v1/shop-cart` | 清token | body={"cartItemId": 1, "goodsCount": 1} | 416,4100,5000 |
| `F3-N-s3-missing_cartItemId` | 修改购物项数据缺失cartItemId | PUT | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s3-missing_goodsCount` | 修改购物项数据缺失goodsCount | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s3-empty_cartItemId` | 修改购物项数据cartItemId为空 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": "", "goodsCount": 1} | 5000,5001,416,4100,2000,4000,4400 |
| `F3-N-s3-wrongtype_cartItemId` | 修改购物项数据cartItemId类型错误 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": "abc", "goodsCount": 1} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s3-empty_goodsCount` | 修改购物项数据goodsCount为空 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1, "goodsCount": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F3-N-s3-wrongtype_goodsCount` | 修改购物项数据goodsCount类型错误 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1, "goodsCount": "abc"} | 5000,5001,416,4100,4000,4400 |
| `F3-N-s4-no_token` | 删除购物项未登录 | DELETE | `/api/v1/shop-cart/{newBeeMallShoppingCartItemId}` | 清token | - | 416,4100,5000 |

### 边界值用例

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F3-B-s1-goodsCount_zero` | 添加商品到购物车接口goodsCount=0 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 0, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s1-goodsCount_one` | 添加商品到购物车接口goodsCount=1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s1-goodsCount_huge` | 添加商品到购物车接口goodsCount=99999 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 99999, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s1-goodsCount_negative` | 添加商品到购物车接口goodsCount=-1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": -1, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s1-goodsId_zero` | 添加商品到购物车接口goodsId=0 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 0} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s1-goodsId_one` | 添加商品到购物车接口goodsId=1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s1-goodsId_huge` | 添加商品到购物车接口goodsId=99999 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": 99999} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s1-goodsId_negative` | 添加商品到购物车接口goodsId=-1 | POST | `/api/v1/shop-cart` | 是 | body={"goodsCount": 1, "goodsId": -1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-cartItemId_zero` | 修改购物项数据cartItemId=0 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 0, "goodsCount": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-cartItemId_one` | 修改购物项数据cartItemId=1 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1, "goodsCount": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-cartItemId_huge` | 修改购物项数据cartItemId=99999 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 99999, "goodsCount": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-cartItemId_negative` | 修改购物项数据cartItemId=-1 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": -1, "goodsCount": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-goodsCount_zero` | 修改购物项数据goodsCount=0 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1, "goodsCount": 0} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-goodsCount_one` | 修改购物项数据goodsCount=1 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1, "goodsCount": 1} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-goodsCount_huge` | 修改购物项数据goodsCount=99999 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1, "goodsCount": 99999} | 2000,5000,5001,416,4100,4000,4400 |
| `F3-B-s3-goodsCount_negative` | 修改购物项数据goodsCount=-1 | PUT | `/api/v1/shop-cart` | 是 | body={"cartItemId": 1, "goodsCount": -1} | 2000,5000,5001,416,4100,4000,4400 |

## F4 — 地址 CRUD

正向 1 / 反向 39 / 边界 24

### 正向用例（Happy Path）

| 用例编号 | 名称 | 说明 |
| --- | --- | --- |
| `F4-H01` | 地址 CRUD | 前置：**P0**。 |

### 反向用例（异常 / 参数校验）

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F4-N-s1-no_token` | 添加地址未登录 | POST | `/api/v1/address` | 清token | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 416,4100,5000 |
| `F4-N-s1-missing_cityName` | 添加地址缺失cityName | POST | `/api/v1/address` | 是 | body={"defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-missing_defaultFlag` | 添加地址缺失defaultFlag | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-missing_detailAddress` | 添加地址缺失detailAddress | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-missing_provinceName` | 添加地址缺失provinceName | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-missing_regionName` | 添加地址缺失regionName | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-missing_userName` | 添加地址缺失userName | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-missing_userPhone` | 添加地址缺失userPhone | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-empty_cityName` | 添加地址cityName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s1-empty_defaultFlag` | 添加地址defaultFlag为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s1-wrongtype_defaultFlag` | 添加地址defaultFlag类型错误 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "abc", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s1-empty_detailAddress` | 添加地址detailAddress为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s1-empty_provinceName` | 添加地址provinceName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s1-empty_regionName` | 添加地址regionName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s1-empty_userName` | 添加地址userName为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s1-empty_userPhone` | 添加地址userPhone为空 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s2-no_token` | 我的收货地址列表未登录 | GET | `/api/v1/address` | 清token | - | 416,4100,5000 |
| `F4-N-s3-no_token` | 获取收货地址详情未登录 | GET | `/api/v1/address/{addressId}` | 清token | - | 416,4100,5000 |
| `F4-N-s4-no_token` | 获取默认收货地址未登录 | GET | `/api/v1/address/default` | 清token | - | 416,4100,5000 |
| `F4-N-s5-no_token` | 修改地址未登录 | PUT | `/api/v1/address` | 清token | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 416,4100,5000 |
| `F4-N-s5-missing_addressId` | 修改地址缺失addressId | PUT | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-missing_cityName` | 修改地址缺失cityName | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-missing_defaultFlag` | 修改地址缺失defaultFlag | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-missing_detailAddress` | 修改地址缺失detailAddress | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-missing_provinceName` | 修改地址缺失provinceName | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-missing_regionName` | 修改地址缺失regionName | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-missing_userName` | 修改地址缺失userName | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-missing_userPhone` | 修改地址缺失userPhone | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-empty_addressId` | 修改地址addressId为空 | PUT | `/api/v1/address` | 是 | body={"addressId": "", "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s5-wrongtype_addressId` | 修改地址addressId类型错误 | PUT | `/api/v1/address` | 是 | body={"addressId": "abc", "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-empty_cityName` | 修改地址cityName为空 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s5-empty_defaultFlag` | 修改地址defaultFlag为空 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s5-wrongtype_defaultFlag` | 修改地址defaultFlag类型错误 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "abc", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,4000,4400 |
| `F4-N-s5-empty_detailAddress` | 修改地址detailAddress为空 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s5-empty_provinceName` | 修改地址provinceName为空 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s5-empty_regionName` | 修改地址regionName为空 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "", "userName": "兜底收件人", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s5-empty_userName` | 修改地址userName为空 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "", "userPhone": "13800138000"} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s5-empty_userPhone` | 修改地址userPhone为空 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F4-N-s6-no_token` | 删除收货地址未登录 | DELETE | `/api/v1/address/{addressId}` | 清token | - | 416,4100,5000 |

### 边界值用例

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F4-B-s1-cityName_too_long` | 添加地址cityName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-defaultFlag_zero` | 添加地址defaultFlag=0 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": 0, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-defaultFlag_one` | 添加地址defaultFlag=1 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": 1, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-defaultFlag_huge` | 添加地址defaultFlag=99999 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": 99999, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-defaultFlag_negative` | 添加地址defaultFlag=-1 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": -1, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-detailAddress_too_long` | 添加地址detailAddress超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-provinceName_too_long` | 添加地址provinceName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-regionName_too_long` | 添加地址regionName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-userName_too_long` | 添加地址userName超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s1-userPhone_too_long` | 添加地址userPhone超长 | POST | `/api/v1/address` | 是 | body={"cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-addressId_zero` | 修改地址addressId=0 | PUT | `/api/v1/address` | 是 | body={"addressId": 0, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-addressId_one` | 修改地址addressId=1 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-addressId_huge` | 修改地址addressId=99999 | PUT | `/api/v1/address` | 是 | body={"addressId": 99999, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-addressId_negative` | 修改地址addressId=-1 | PUT | `/api/v1/address` | 是 | body={"addressId": -1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-cityName_too_long` | 修改地址cityName超长 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-defaultFlag_zero` | 修改地址defaultFlag=0 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": 0, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-defaultFlag_one` | 修改地址defaultFlag=1 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": 1, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-defaultFlag_huge` | 修改地址defaultFlag=99999 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": 99999, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-defaultFlag_negative` | 修改地址defaultFlag=-1 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": -1, "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-detailAddress_too_long` | 修改地址detailAddress超长 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-provinceName_too_long` | 修改地址provinceName超长 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-regionName_too_long` | 修改地址regionName超长 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "userName": "兜底收件人", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-userName_too_long` | 修改地址userName超长 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "userPhone": "13800138000"} | 2000,5000,5001,416,4100,4000,4400 |
| `F4-B-s5-userPhone_too_long` | 修改地址userPhone超长 | PUT | `/api/v1/address` | 是 | body={"addressId": 1, "cityName": "杭州市", "defaultFlag": "1", "detailAddress": "西湖区文三路场景化兜底地址101", "provinceName": "浙江省", "regionName": "西湖区", "userName": "兜底收件人", "userPhone": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |

## F5 — A 取消待支付订单（纯前台可测）

正向 1 / 反向 2 / 边界 0

### 正向用例（Happy Path）

| 用例编号 | 名称 | 说明 |
| --- | --- | --- |
| `F5-H01` | A 取消待支付订单（纯前台可测） | **取消允许的状态：** `0` / `1` / `2` / `3`（取消后恢复库存） **断言取消后：** `orderStatus == -1` |

### 反向用例（异常 / 参数校验）

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F5-N-s1-no_token` | 订单取消接口未登录 | PUT | `/api/v1/order/{orderNo}/cancel` | 清token | - | 416,4100,5000 |
| `F5-N-s2-no_token` | 订单详情接口未登录 | GET | `/api/v1/order/{orderNo}` | 清token | - | 416,4100,5000 |

### 边界值用例

（无）

## F6 — 个人中心

正向 1 / 反向 19 / 边界 7

### 正向用例（Happy Path）

| 用例编号 | 名称 | 说明 |
| --- | --- | --- |
| `F6-H01` | 个人中心 | 前置：**P0**（部分步骤会换密后重登）。 |

### 反向用例（异常 / 参数校验）

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F6-N-s1-no_token` | 获取用户信息未登录 | GET | `/api/v1/user/info` | 清token | - | 416,4100,5000 |
| `F6-N-s2-no_token` | 修改用户信息未登录 | PUT | `/api/v1/user/info` | 清token | body={"introduceSign": "场景化自动化签名", "nickName": "场景化测试用户", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 416,4100,5000 |
| `F6-N-s2-missing_introduceSign` | 修改用户信息缺失introduceSign | PUT | `/api/v1/user/info` | 是 | body={"nickName": "场景化测试用户", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `F6-N-s2-missing_nickName` | 修改用户信息缺失nickName | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "场景化自动化签名", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `F6-N-s2-missing_passwordMd5` | 修改用户信息缺失passwordMd5 | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "场景化自动化签名", "nickName": "场景化测试用户"} | 5000,5001,416,4100,4000,4400 |
| `F6-N-s2-empty_introduceSign` | 修改用户信息introduceSign为空 | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "", "nickName": "场景化测试用户", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `F6-N-s2-empty_nickName` | 修改用户信息nickName为空 | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "场景化自动化签名", "nickName": "", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `F6-N-s2-empty_passwordMd5` | 修改用户信息passwordMd5为空 | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "场景化自动化签名", "nickName": "场景化测试用户", "passwordMd5": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F6-N-s3-no_token` | 获取用户信息未登录 | GET | `/api/v1/user/info` | 清token | - | 416,4100,5000 |
| `F6-N-s4-no_token` | 修改用户密码未登录 | PUT | `/api/v1/user/password` | 清token | body={"newPassword": "c33367701511b4f6020ec61ded352059", "originalPassword": "e10adc3949ba59abbe56e057f20f883e"} | 416,4100,5000 |
| `F6-N-s4-missing_newPassword` | 修改用户密码缺失newPassword | PUT | `/api/v1/user/password` | 是 | body={"originalPassword": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `F6-N-s4-missing_originalPassword` | 修改用户密码缺失originalPassword | PUT | `/api/v1/user/password` | 是 | body={"newPassword": "c33367701511b4f6020ec61ded352059"} | 5000,5001,416,4100,4000,4400 |
| `F6-N-s4-empty_newPassword` | 修改用户密码newPassword为空 | PUT | `/api/v1/user/password` | 是 | body={"newPassword": "", "originalPassword": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `F6-N-s4-empty_originalPassword` | 修改用户密码originalPassword为空 | PUT | `/api/v1/user/password` | 是 | body={"newPassword": "c33367701511b4f6020ec61ded352059", "originalPassword": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F6-N-s5-missing_loginName` | 登录接口缺失loginName | POST | `/api/v1/user/login` | 否 | body={"passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,4000,4400 |
| `F6-N-s5-missing_passwordMd5` | 登录接口缺失passwordMd5 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770"} | 5000,5001,416,4100,4000,4400 |
| `F6-N-s5-empty_loginName` | 登录接口loginName为空 | POST | `/api/v1/user/login` | 否 | body={"loginName": "", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 5000,5001,416,4100,2000,4000,4400 |
| `F6-N-s5-empty_passwordMd5` | 登录接口passwordMd5为空 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770", "passwordMd5": ""} | 5000,5001,416,4100,2000,4000,4400 |
| `F6-N-s6-no_token` | 登出接口未登录 | POST | `/api/v1/user/logout` | 清token | - | 416,4100,5000 |

### 边界值用例

| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |
| --- | --- | --- | --- | --- | --- | --- |
| `F6-B-s2-introduceSign_too_long` | 修改用户信息introduceSign超长 | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "nickName": "场景化测试用户", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `F6-B-s2-nickName_too_long` | 修改用户信息nickName超长 | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "场景化自动化签名", "nickName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `F6-B-s2-passwordMd5_too_long` | 修改用户信息passwordMd5超长 | PUT | `/api/v1/user/info` | 是 | body={"introduceSign": "场景化自动化签名", "nickName": "场景化测试用户", "passwordMd5": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F6-B-s4-newPassword_too_long` | 修改用户密码newPassword超长 | PUT | `/api/v1/user/password` | 是 | body={"newPassword": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "originalPassword": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `F6-B-s4-originalPassword_too_long` | 修改用户密码originalPassword超长 | PUT | `/api/v1/user/password` | 是 | body={"newPassword": "c33367701511b4f6020ec61ded352059", "originalPassword": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |
| `F6-B-s5-loginName_too_long` | 登录接口loginName超长 | POST | `/api/v1/user/login` | 否 | body={"loginName": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "passwordMd5": "e10adc3949ba59abbe56e057f20f883e"} | 2000,5000,5001,416,4100,4000,4400 |
| `F6-B-s5-passwordMd5_too_long` | 登录接口passwordMd5超长 | POST | `/api/v1/user/login` | 否 | body={"loginName": "13885980770", "passwordMd5": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"} | 2000,5000,5001,416,4100,4000,4400 |

## 产物文件

| 类型 | 路径 |
| --- | --- |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_p0.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f1.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f2.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f3.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f4.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f5.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f6.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_all_mall.py` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_p0_variants.py` |
| 文件 | `E:\0420\api-aitest\generated\data\cases_p0.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f1_variants.py` |
| 文件 | `E:\0420\api-aitest\generated\data\cases_f1.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f2_variants.py` |
| 文件 | `E:\0420\api-aitest\generated\data\cases_f2.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f3_variants.py` |
| 文件 | `E:\0420\api-aitest\generated\data\cases_f3.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f4_variants.py` |
| 文件 | `E:\0420\api-aitest\generated\data\cases_f4.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f5_variants.py` |
| 文件 | `E:\0420\api-aitest\generated\data\cases_f5.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\test_flow_f6_variants.py` |
| 文件 | `E:\0420\api-aitest\generated\data\cases_f6.json` |
| 文件 | `E:\0420\api-aitest\generated\data\testcases_api-flow-2_0-flows_catalog.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\TESTCASES_api-flow-2_0-flows.md` |
| 文件 | `E:\0420\api-aitest\generated\flows\api-flow-2.0-flows.yaml` |
| 文件 | `E:\0420\api-aitest\generated\data\fallbacks.json` |
| 文件 | `E:\0420\api-aitest\generated\tests\testcases_api-flow-2_0-flows.zip` |

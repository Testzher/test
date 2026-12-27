# 新蜂商城前台 — 全业务接口调用链路与参数依赖

> 范围：前台 `/api/v1` 全部可测业务场景（不含后台 `manage-api`）  
> 用途：面向 `api-aitest` 编排用例（步骤顺序、变量提取、断言点）  
> Base URL：`http://localhost:28019`  
> 源码依据：`newbee/newbee-mall-api` 的 `api/mall/*API.java`  
> 相关文档：精简主购物流见 [`mall-purchase-flow.md`](./mall-purchase-flow.md)；本文自包含，可独立落地测试

**依赖类型约定**

| 类型 | 含义 |
|------|------|
| 静态入参 | 测试侧预先准备，不依赖上游接口响应 |
| 动态依赖 | 必须从上游步骤响应中提取后传入 |
| 派生值 | 由已有变量计算得出（如 MD5、金额） |

**通用成功约定（除非步骤另有说明）**

- HTTP 状态码 = `200`
- 业务码 `resultCode` = `2000`
- 响应体含 `resultCode` / `message` / `data`

**鉴权约定**

| 项 | 说明 |
|----|------|
| Header 名 | `token`（非 Bearer） |
| 长度 | 32 位 |
| 有效期 | 约 48 小时 |
| 未登录 / 过期 | 常见 `resultCode=416` 或业务码 `4100` 量级（以实际响应为准） |

**订单状态（`orderStatus`）**

| 值 | 含义 | 前台可触发 |
|----|------|------------|
| `0` | 待支付 | 下单后 |
| `1` | 已支付 | `paySuccess` |
| `2` | 配货完成 | 需后台 `checkDone` |
| `3` | 出库成功 | 需后台 `checkOut` |
| `4` | 交易成功 | `PUT .../finish`（仅 status=3） |
| `-1` | 用户关闭 | `PUT .../cancel` |
| `-2` | 超时关闭 | 系统 |
| `-3` | 商家关闭 | 后台 |

---

## 0. 场景索引与公共前置

| 场景 ID | 名称 | 建议用例文件 | 是否依赖公共登录 |
|---------|------|--------------|------------------|
| **P0** | 公共：注册 + 登录 | fixture / conftest | — |
| **F1** | 主购物流（注册→支付） | `test_order_flow.py` | 内含 P0 |
| **F2** | 浏览 / 分类 / 搜索找货 | `test_search.py` 等 | 部分接口需 token |
| **F3** | 购物车维护 | `test_cart.py` | 是 |
| **F4** | 地址 CRUD | `test_address.py` | 是 |
| **F5** | 订单列表 / 取消 / 确认收货 | `test_order_*.py` | 是；确认收货需后台前置 |
| **F6** | 个人中心（资料 / 改密 / 登出） | `test_user.py` | 是 |

### P0 — 公共前置（注册 + 登录）

多数场景复用本前置；下文记为「← P0」。

```text
[P0.1] POST /api/v1/user/register
[P0.2] POST /api/v1/user/login  → token
```

#### P0.1 注册

| 项 | 内容 |
|----|------|
| 方法/路径 | `POST /api/v1/user/register` |
| 鉴权 | 否 |
| Body | `loginName`、`password` |

| 参数 | 位置 | 依赖类型 | 来源 / 取值规则 |
|------|------|----------|-----------------|
| `loginName` | Body | 静态入参 | `^1[3-9]\d{9}$` 唯一手机号（重复 → `4002`） |
| `password` | Body | 派生值 | 明文 → `md5(明文)` 32 位小写；**字段名 `password`** |

**断言：** HTTP 200，`resultCode=2000`

**产出：** `loginName`、明文密码

#### P0.2 登录

| 项 | 内容 |
|----|------|
| 方法/路径 | `POST /api/v1/user/login` |
| 鉴权 | 否 |
| Body | `loginName`、`passwordMd5` |

| 参数 | 位置 | 依赖类型 | 来源 / 取值规则 |
|------|------|----------|-----------------|
| `loginName` | Body | 动态依赖 | **← P0.1** |
| `passwordMd5` | Body | 派生值 | 同一明文 → `md5`；**字段名 `passwordMd5`** |

**断言：** `data` 为长度 32 的字符串

**产出：** `token` ← `$.data`（后续 Header）

---

## F1 — 主购物流（注册 → 支付）

```text
[1]  POST /user/register
[2]  POST /user/login                    → token
[3]  GET  /index-infos                   → goodsId
[4]  GET  /goods/detail/{goodsId}        → sellingPrice, stockNum（需 token）
[5]  POST /shop-cart                     {goodsId, goodsCount}
[6]  GET  /shop-cart                     → cartItemId
[7]  POST /address
[8]  GET  /address                       → addressId
[9]  GET  /shop-cart/settle?cartItemIds=
[10] POST /saveOrder                     → orderNo
[11] GET  /order/{orderNo}               断言 status=0
[12] GET  /paySuccess?orderNo=&payType=  （无需 token）
[13] GET  /order/{orderNo}               断言 status=1
```

### Step 1～2

同 **P0.1 / P0.2**。

### Step 3 — 首页选品

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/index-infos` |
| 鉴权 | 否（可带 token） |

**断言：** `data` 含 `carousels` / `hotGoodses` / `newGoodses` / `recommendGoodses`；至少一组商品非空

**产出：** `goodsId` ← 优先 `hotGoodses[0].goodsId`，否则新品 / 推荐首条

### Step 4 — 商品详情

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/goods/detail/{goodsId}` |
| 鉴权 | **需要**（`@TokenToMallUser`） |

| 参数 | 位置 | 依赖类型 | 来源 |
|------|------|----------|------|
| `token` | Header | 动态依赖 | **← Step 2** |
| `goodsId` | Path | 动态依赖 | **← Step 3** |

**断言：** `data.goodsId` 一致；`stockNum >= goodsCount`（默认加购 1）；含 `sellingPrice`、`goodsName`

**产出：** `sellingPrice`、`stockNum`、`goodsName`

### Step 5 — 加购

| 项 | 内容 |
|----|------|
| 方法/路径 | `POST /api/v1/shop-cart` |
| 鉴权 | **需要** |
| Body | `goodsId`、`goodsCount` |

| 参数 | 依赖类型 | 规则 |
|------|----------|------|
| `goodsId` | 动态依赖 | **← Step 3/4** |
| `goodsCount` | 静态入参 | 默认 `1`；范围 `1～5`；且 ≤ `stockNum`；购物车总项 ≤ 20 |

**断言：** `resultCode=2000`（通常不返回 `cartItemId`）

### Step 6 — 购物车回查

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/shop-cart` |
| 鉴权 | **需要** |

**断言：** 存在 `goodsId` 匹配项；`goodsCount` 正确；`cartItemId` 非空

**产出：** `cartItemId`

### Step 7 — 新增地址

| 项 | 内容 |
|----|------|
| 方法/路径 | `POST /api/v1/address` |
| 鉴权 | **需要** |
| Body | `userName`、`userPhone`、`defaultFlag`、`provinceName`、`cityName`、`regionName`、`detailAddress` |

| 参数 | 依赖类型 | 规则 |
|------|----------|------|
| `userPhone` | 静态 / 建议复用 | 建议 **← Step 1** `loginName`；格式 `^1[3-9]\d{9}$` |
| `defaultFlag` | 静态入参 | `Byte`：`0` 非默认 / `1` 默认 |
| 其余地址字段 | 静态入参 | 测试数据；`detailAddress` 建议唯一便于回查 |

### Step 8 — 地址回查

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/address` |
| 鉴权 | **需要** |

**断言：** 用 `userPhone` + `detailAddress` 匹配；`addressId` 非空

**产出：** `addressId`

### Step 9 — 结算

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/shop-cart/settle` |
| 鉴权 | **需要** |
| Query | `cartItemIds`（可重复：`?cartItemIds=1&cartItemIds=2`） |

| 参数 | 依赖类型 | 来源 |
|------|----------|------|
| `cartItemIds` | 动态依赖 | **← Step 6**（至少 1 个） |

**断言：** 列表非空；含对应 `cartItemId` / `goodsId`

### Step 10 — 下单

| 项 | 内容 |
|----|------|
| 方法/路径 | `POST /api/v1/saveOrder` |
| 鉴权 | **需要** |
| Body | `addressId`、`cartItemIds`（数组） |

| 参数 | 依赖类型 | 来源 |
|------|----------|------|
| `addressId` | 动态依赖 | **← Step 8**（须属当前用户） |
| `cartItemIds` | 动态依赖 | **← Step 6** |

**断言：** `data` 为非空订单号字符串

**产出：** `orderNo` ← `$.data`；`expectedTotal` ← `sellingPrice × goodsCount`

### Step 11 — 待支付复核

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/order/{orderNo}` |
| 鉴权 | **需要** |

**断言：**

1. `orderStatus == 0`（统一转数值比较）
2. `totalPrice` ≈ `expectedTotal`
3. 订单项含该 `goodsId`，数量 == `goodsCount`
4. `userName` / `userPhone` 与 Step 7 一致
5. （可选）原 `cartItemId` 已从购物车消失

### Step 12 — Mock 支付

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/paySuccess` |
| 鉴权 | **不需要**（源码无 `@TokenToMallUser`） |
| Query | `orderNo`、`payType` |

| 参数 | 依赖类型 | 规则 |
|------|----------|------|
| `orderNo` | 动态依赖 | **← Step 10** |
| `payType` | 静态入参 | `1` 支付宝 / `2` 微信；仅待支付可付 |

**断言：** `resultCode=2000`

### Step 13 — 已支付复核

**断言：** `orderStatus == 1`；`payType` 与 Step 12 一致；`payTime` 非空；`totalPrice` 正确

### F1 关键数据依赖总表

| 变量 | 产出 | 消费 |
|------|------|------|
| `loginName` / 明文密码 | 1 | 2；7（建议 `userPhone`） |
| `token` | 2 | 4～11、13（Header）；12 不需要 |
| `goodsId` | 3 | 4～6、9、11 |
| `sellingPrice` / `stockNum` | 4 | 5 约束；6/11/13 断言 |
| `goodsCount` | 5 | 6、11、13 |
| `cartItemId` | 6 | 9、10 |
| 收货快照 | 7 | 8、11 |
| `addressId` | 8 | 10 |
| `orderNo` / `expectedTotal` | 10 | 11～13 |
| `payType` | 12 | 13 |

---

## F2 — 浏览 / 分类 / 搜索找货

目标：验证无需下单即可完成的「找货」链路，并产出可复用的 `goodsId`。

```text
[可选] P0 登录 → token
[1] GET /categories 或 /categories/all     → firstCategoryId / goodsCategoryId(三级)
[2a] GET /goods/list?...                   （无需登录）→ goodsId
[2b] GET /search?...                       （需登录）→ goodsId
[2c] GET /index-infos/list?type=3|4|5      （无需登录）→ goodsId
[3] GET /goods/detail/{goodsId}            （需登录）
```

### F2.1 分类树

| 方法/路径 | 鉴权 | 说明 |
|-----------|------|------|
| `GET /api/v1/categories` | 否 | 首页分类（有数量上限） |
| `GET /api/v1/categories/all` | 否 | 全部分类 |

**响应结构（一级）：** `categoryId`、`categoryName`、`secondLevelCategoryVOS[]`  
**二级：** 内含 `thirdLevelCategoryVOS[]`（三级 `categoryId` 即商品的 `goodsCategoryId`）

**断言：** 列表非空；至少能取到一个三级 `categoryId`（若库中有数据）

**产出：**

| 变量 | 提取 | 用途 |
|------|------|------|
| `firstCategoryId` | 一级 `categoryId` | `/goods/list`、`/search`、`/index-infos/list` |
| `goodsCategoryId` | 三级 `categoryId` | `/goods/list`、`/search` |

### F2.2 商品列表（免登录）

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/goods/list` |
| 鉴权 | **否** |

| 参数 | 位置 | 必填 | 规则 |
|------|------|------|------|
| `pageNumber` | Query | 否 | 默认 1；&lt;1 时按 1 |
| `pageSize` | Query | 否 | 默认 10；最大 50 |
| `orderBy` | Query | 否 | `price` / `price_desc` / `new` |
| `goodsCategoryId` | Query | 否 | **← F2.1** 三级 id |
| `firstCategoryId` | Query | 否 | **← F2.1** 一级 id |

**断言：** `data.list` 为数组；分页字段完整（`totalCount` / `pageSize` / `currPage` 等）  
**产出：** `goodsId` ← `data.list[0].goodsId`

### F2.3 搜索（需登录）

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/search` |
| 鉴权 | **需要** |

| 参数 | 位置 | 依赖类型 | 规则 |
|------|------|----------|------|
| `token` | Header | 动态依赖 | **← P0** |
| `keyword` | Query | 静态入参 | 与 `goodsCategoryId` / `firstCategoryId` **至少一个非空**，否则非法参数 |
| `goodsCategoryId` | Query | 动态依赖 | **← F2.1**（可选） |
| `firstCategoryId` | Query | 动态依赖 | **← F2.1**（可选） |
| `orderBy` | Query | 静态入参 | 可选 |
| `pageNumber` | Query | 静态入参 | 默认 1；每页固定约 10 条 |

**断言：** `resultCode=2000`；无条件搜索应失败  
**产出：** `goodsId`（有结果时）

### F2.4 首页配置商品分页（免登录）

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/index-infos/list` |
| 鉴权 | **否** |

| 参数 | 规则 |
|------|------|
| `type` | **必填**：`3` 热销 / `4` 新品 / `5` 推荐；非法 → 失败 |
| `pageNumber` / `pageSize` | 默认 1 / 10；`pageSize` 最大 50 |
| `orderBy` / `firstCategoryId` | 可选 |

**产出：** `goodsId` ← `data.list[0].goodsId`

### F2.5 详情复核

同 F1 Step 4：`GET /goods/detail/{goodsId}` **需 token**；断言上架且字段完整。

### F2 参数依赖小结

| 变量 | 产出 | 消费 |
|------|------|------|
| `token` | P0 | search、detail |
| `firstCategoryId` / `goodsCategoryId` | F2.1 | list / search / index-infos/list |
| `keyword` | 静态 | search |
| `goodsId` | F2.2～2.4 | detail；可接 F1/F3 |

---

## F3 — 购物车维护

前置：**P0** + 至少一个可售 `goodsId`（来自 F1 Step 3～4 或 F2）。

```text
[1] POST /shop-cart                         →（回查）cartItemId
[2] GET  /shop-cart 或 /shop-cart/page
[3] PUT  /shop-cart                         {cartItemId, goodsCount}  改数量 / 传 0 删除
[4] DELETE /shop-cart/{cartItemId}          显式删除
[5] （可选）GET /shop-cart/settle           结算预览
```

### F3.1 加购 + 回查

同 F1 Step 5～6。  
另：`GET /api/v1/shop-cart/page?pageNumber=` — 分页，每页默认 5 条，需 token。

### F3.2 修改数量

| 项 | 内容 |
|----|------|
| 方法/路径 | `PUT /api/v1/shop-cart` |
| 鉴权 | **需要** |
| Body | `cartItemId`、`goodsCount` |

| 参数 | 依赖类型 | 规则 |
|------|----------|------|
| `cartItemId` | 动态依赖 | **← 回查** |
| `goodsCount` | 静态入参 | `0～5`；**`0` = 自动删除该购物项** |

**断言：**

- 改成 `2`：回查 `goodsCount == 2`
- 改成 `0`：回查列表中无该 `cartItemId`

### F3.3 删除购物项

| 项 | 内容 |
|----|------|
| 方法/路径 | `DELETE /api/v1/shop-cart/{newBeeMallShoppingCartItemId}` |
| 鉴权 | **需要** |

| 参数 | 依赖类型 | 来源 |
|------|----------|------|
| Path id | 动态依赖 | **← cartItemId**（须属当前用户，否则禁止） |

**断言：** 成功后列表中不存在该 id

### F3.4 结算预览（可选）

同 F1 Step 9；`cartItemIds` 至少 1 个且属于本人。

### F3 参数依赖小结

| 变量 | 产出 | 消费 |
|------|------|------|
| `token` | P0 | 全部 |
| `goodsId` | F1/F2 | 加购 |
| `cartItemId` | 回查 | PUT / DELETE / settle |

---

## F4 — 地址 CRUD

前置：**P0**。

```text
[1] POST   /address              → 回查 addressId
[2] GET    /address
[3] GET    /address/{addressId}
[4] GET    /address/default      （需曾设 defaultFlag=1）
[5] PUT    /address              {addressId, ...}
[6] DELETE /address/{addressId}
```

### F4.1 新增 + 列表回查

同 F1 Step 7～8。  
建议第二条地址用不同 `detailAddress`，并设 `defaultFlag=1`，便于测默认地址。

### F4.2 地址详情

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/address/{addressId}` |
| 鉴权 | **需要** |

| 参数 | 依赖类型 | 来源 |
|------|----------|------|
| `addressId` | 动态依赖 | **← 列表回查** |

**断言：** `data.addressId` 一致；字段与创建时一致；他人地址 → 禁止

### F4.3 默认地址

| 项 | 内容 |
|----|------|
| 方法/路径 | `GET /api/v1/address/default` |
| 鉴权 | **需要** |

**断言：** 若存在默认地址，`data.defaultFlag == 1` 且 `addressId` 非空；无默认时按实际实现断言（可能 `data` 为空）

### F4.4 修改地址

| 项 | 内容 |
|----|------|
| 方法/路径 | `PUT /api/v1/address` |
| 鉴权 | **需要** |
| Body | `addressId` + 可改字段（同新增） |

| 参数 | 依赖类型 | 来源 |
|------|----------|------|
| `addressId` | 动态依赖 | **← 回查** |
| 其它字段 | 静态入参 | 如改 `detailAddress` 为新值便于断言 |

**断言：** 再 `GET /address/{addressId}` 字段已更新

### F4.5 删除地址

| 项 | 内容 |
|----|------|
| 方法/路径 | `DELETE /api/v1/address/{addressId}` |
| 鉴权 | **需要** |

**断言：** 列表中不再出现；再 GET 详情应失败 / 不存在

### F4 参数依赖小结

| 变量 | 产出 | 消费 |
|------|------|------|
| `token` | P0 | 全部 |
| 地址快照 | POST | 列表匹配、详情断言 |
| `addressId` | GET 列表 | 详情 / 修改 / 删除 /（可接 F1 下单） |

---

## F5 — 订单列表 / 取消 / 确认收货

### F5-A 取消待支付订单（纯前台可测）

```text
[前置] 跑完 F1 至 Step 11（得到 orderNo，status=0），不要支付
[1] PUT /order/{orderNo}/cancel
[2] GET /order/{orderNo}          断言 status=-1
[3] （可选）GET /order?status=-1  列表可见
```

| 步骤 | 方法/路径 | 鉴权 | 参数依赖 |
|------|-----------|------|----------|
| 取消 | `PUT /api/v1/order/{orderNo}/cancel` | 需要 | `orderNo` **← 下单** |
| 详情 | `GET /api/v1/order/{orderNo}` | 需要 | 同上 |
| 列表 | `GET /api/v1/order` | 需要 | Query：`pageNumber`、`status`（可选） |

**取消允许的状态：** `0` / `1` / `2` / `3`（取消后恢复库存）  
**断言取消后：** `orderStatus == -1`

**列表断言：** `data.list` 中存在该 `orderNo`；`pageNumber` 默认 1，每页约 5 条

### F5-B 支付后取消（纯前台可测）

```text
[前置] F1 完整至 Step 13（status=1）
[1] PUT /order/{orderNo}/cancel
[2] GET /order/{orderNo}  → status=-1
```

### F5-C 确认收货（依赖后台出库）

```text
[前置] F1 支付完成 status=1
[后台] PUT /manage-api/v1/orders/checkDone  {ids:[orderId]}   → status=2（可选）
[后台] PUT /manage-api/v1/orders/checkOut   {ids:[orderId]}   → status=3
[前台] PUT /api/v1/order/{orderNo}/finish                     → status=4
[前台] GET /api/v1/order/{orderNo}                            断言 status=4
```

| 注意 | 说明 |
|------|------|
| `orderNo` vs `orderId` | 前台 Path 用 **业务单号 `orderNo`**；后台批量操作用 **库主键 `orderId`**（来自 `GET /manage-api/v1/orders`） |
| 纯前台套件 | 若无管理端 token，可将 F5-C 标为 `skip` / 单独标记 `need_admin` |
| `finish` 前置 | **仅** `orderStatus=3` 可确认收货，否则 `ORDER_STATUS_ERROR` |

### F5 参数依赖小结

| 变量 | 产出 | 消费 |
|------|------|------|
| `token`（商城） | P0 / F1 | 取消、详情、列表、确认收货 |
| `orderNo` | saveOrder | 取消 / finish / 详情 / paySuccess |
| `orderId` | 后台订单列表 | 仅 F5-C 后台配货出库 |
| `status` Query | 静态 | 订单列表筛选 |

---

## F6 — 个人中心

前置：**P0**（部分步骤会换密后重登）。

```text
[1] GET  /user/info
[2] PUT  /user/info                 {nickName?, introduceSign?}
[3] GET  /user/info                 复核
[4] PUT  /user/password             {originalPassword, newPassword}（均为 MD5）
[5] POST /user/login                用新密码登录 → newToken
[6] POST /user/logout               用 newToken
[7] （可选）带旧 token 调需登录接口 → 应失败
```

### F6.1 查询 / 修改资料

| 方法/路径 | 鉴权 | Body / 说明 |
|-----------|------|-------------|
| `GET /api/v1/user/info` | 需要 | 无 |
| `PUT /api/v1/user/info` | 需要 | `nickName`、`introduceSign`（可选字段） |

**断言 GET：** `data.loginName ==` 注册手机号；含 `nickName`、`introduceSign`  
**断言 PUT 后 GET：** 修改字段已更新

### F6.2 修改密码

| 项 | 内容 |
|----|------|
| 方法/路径 | `PUT /api/v1/user/password` |
| 鉴权 | **需要** |
| Body | `originalPassword`、`newPassword`（均为 MD5） |

| 参数 | 依赖类型 | 规则 |
|------|----------|------|
| `originalPassword` | 派生值 | **← P0** 当前明文 → `md5` |
| `newPassword` | 派生值 | 新明文 → `md5`；与原密码不同 |

**断言：**

1. 改密成功 `resultCode=2000`
2. 用**旧**明文登录 → 失败
3. 用**新**明文登录 → 成功，得到 `newToken`
4. （说明）源码改密**不**主动删旧 token；测「登出失效」请走 logout，勿假设改密即踢下线

### F6.3 登出

| 项 | 内容 |
|----|------|
| 方法/路径 | `POST /api/v1/user/logout` |
| 鉴权 | **需要** |

**断言：** 成功后，同一 `token` 再调 `GET /user/info` 应未登录失败

### F6 参数依赖小结

| 变量 | 产出 | 消费 |
|------|------|------|
| `token` | P0 登录 | info / 改密 / logout |
| 原/新明文与 MD5 | 静态 + 派生 | 改密、再登录 |
| `newToken` | 新密码登录 | logout 与后续鉴权 |

---

## 附录 A — 前台接口速查（鉴权与关键出参）

| Method | Path | Auth | 关键入参 | 下游常用出参 |
|--------|------|------|----------|--------------|
| POST | `/user/register` | 否 | loginName, password(MD5) | — |
| POST | `/user/login` | 否 | loginName, passwordMd5 | **token** |
| POST | `/user/logout` | 是 | — | — |
| GET | `/user/info` | 是 | — | nickName, loginName |
| PUT | `/user/info` | 是 | nickName, introduceSign | — |
| PUT | `/user/password` | 是 | originalPassword, newPassword | — |
| GET | `/index-infos` | 否 | — | goodsId（各商品块） |
| GET | `/index-infos/list` | 否 | type, page… | goodsId |
| GET | `/categories` | 否 | — | categoryId 树 |
| GET | `/categories/all` | 否 | — | categoryId 树 |
| GET | `/goods/list` | 否 | page…, category 可选 | goodsId |
| GET | `/search` | **是** | keyword 或分类 id | goodsId |
| GET | `/goods/detail/{goodsId}` | **是** | goodsId | sellingPrice, stockNum |
| GET | `/shop-cart` | 是 | — | **cartItemId** |
| GET | `/shop-cart/page` | 是 | pageNumber | cartItemId |
| POST | `/shop-cart` | 是 | goodsId, goodsCount | （需回查） |
| PUT | `/shop-cart` | 是 | cartItemId, goodsCount | — |
| DELETE | `/shop-cart/{id}` | 是 | cartItemId | — |
| GET | `/shop-cart/settle` | 是 | cartItemIds[] | 结算明细 |
| GET | `/address` | 是 | — | **addressId** |
| POST | `/address` | 是 | 地址字段 | （需回查） |
| PUT | `/address` | 是 | addressId + 字段 | — |
| GET | `/address/{id}` | 是 | addressId | 详情 |
| GET | `/address/default` | 是 | — | addressId |
| DELETE | `/address/{id}` | 是 | addressId | — |
| POST | `/saveOrder` | 是 | addressId, cartItemIds | **orderNo** |
| GET | `/order/{orderNo}` | 是 | orderNo | orderStatus, totalPrice |
| GET | `/order` | 是 | pageNumber, status | orderNo 列表 |
| PUT | `/order/{orderNo}/cancel` | 是 | orderNo | — |
| PUT | `/order/{orderNo}/finish` | 是 | orderNo | — |
| GET | `/paySuccess` | **否** | orderNo, payType | — |

---

## 附录 B — 测试侧约定

| 项 | 建议 |
|----|------|
| 注册账号 | 每次唯一手机号 |
| 密码字段 | 注册用 `password`，登录 / 改密用 `*Md5` 字段名 |
| 加购数量 | 默认 1；单品 ≤ 5；购物车 ≤ 20 |
| 选品 | 动态从首页 / 列表 / 搜索取 `goodsId`，避免写死 |
| 写后读 | 加购、地址创建后必须列表回查拿主键 |
| 支付 | Mock：`payType=1`；**可不带 token** |
| 确认收货 | 单独标记依赖后台；默认套件可 skip |
| 与旧文档 | 主购物流细节亦可对照 `mall-purchase-flow.md`；本文修正：`/paySuccess` 无需鉴权，`/search` 与 `/goods/detail` 必须鉴权 |

---

## 附录 C — 场景与用例映射建议

| 场景 | 最小步骤集 | 硬依赖变量 |
|------|------------|------------|
| F1 主购物 | P0 → 首页 → 详情 → 加购 → 地址 → 结算 → 下单 → 支付 → 查单 | token, goodsId, cartItemId, addressId, orderNo |
| F2 找货 | 分类 → list/search → detail | categoryId → goodsId；（search/detail 需 token） |
| F3 购物车 | 加购 → 改数量 / 删除 | token, goodsId, cartItemId |
| F4 地址 | 增查改删 + default | token, addressId |
| F5-A/B 取消 | 下单（±支付）→ cancel | token, orderNo |
| F5-C 确认收货 | 支付 → 后台出库 → finish | token, orderNo,（后台）orderId |
| F6 个人中心 | info → 改密 → 重登 → logout | token, 密码 MD5 |

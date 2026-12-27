# auto-generated — do not edit by hand unless for hotfix
from playwright.sync_api import expect

def test_order(page):
    page.goto("http://localhost:4173/")
    page.wait_for_timeout(2000)
    # step 1: 点击"免费注册"
    page.get_by_text('免费注册').click()
    page.wait_for_timeout(2000)
    # step 2: 在"请输入手机号"输入框输入 "18000000022"
    page.get_by_role('textbox', name='请输入手机号').fill('18000000022')
    page.wait_for_timeout(2000)
    # step 3: 在"请输入密码（6-16位）"输入框输入 "123456"
    page.get_by_placeholder('请输入密码（6-16位）', exact=True).fill('123456')
    page.wait_for_timeout(2000)
    # step 4: 在"请确认密码"输入框输入 "123456"
    page.get_by_placeholder('请确认密码', exact=True).fill('123456')
    page.wait_for_timeout(2000)
    # step 5: 点击"注册"按钮
    page.get_by_role('button', name='注册').click()
    page.wait_for_timeout(2000)
    # step 6: 等待登录页出现，在"请输入密码"输入框中输入 "123456"
    page.get_by_placeholder('请输入密码', exact=True).fill('123456')
    page.wait_for_timeout(2000)
    # step 7: 点击"登录"按钮
    page.get_by_role('button', name='登录').click()
    page.wait_for_timeout(2000)
    # step 8: 等待进入首页，页面出现手机号 "18000000022"
    page.get_by_text('18000000022').first.wait_for(state='visible')
    page.wait_for_timeout(2000)
    # step 9: 打开收货地址页：执行 page.goto(page.url.split("#")[0] + "#/address")，等待出现「添加收货地址」或「添加新地址」（禁止再点手机号按钮或下拉菜单）
    page.goto(page.url.split('#')[0] + '#/address')
    page.get_by_text('添加收货地址').first.wait_for(state='visible')
    page.wait_for_timeout(2000)
    # step 10: 点击链接文案恰好为「添加收货地址」（优先 page.get_by_role("link", name="添加收货地址")；不要点「添加新地址」），等待 URL 包含 `#/address-edit`，并 expect(page.get_by_placeholder("请输入收货人姓名")).to_be_visible()
    page.get_by_role('link', name='添加收货地址').click()
    page.wait_for_url('**/#/address-edit**')
    expect(page.get_by_placeholder('请输入收货人姓名', exact=True)).to_be_visible()
    page.wait_for_timeout(2000)
    # step 11: 在"请输入收货人姓名"输入框输入 "张三"
    page.get_by_placeholder('请输入收货人姓名', exact=True).fill('张三')
    page.wait_for_timeout(2000)
    # step 12: 在"请输入联系电话"输入框输入 "18000000022"
    page.get_by_placeholder('请输入联系电话', exact=True).fill('18000000022')
    page.wait_for_timeout(2000)
    # step 13: 省份选择浙江省
    page.get_by_text('省份').click()
    page.locator('.el-select-dropdown__item').filter(has_text='浙江省').click()
    page.wait_for_timeout(2000)
    # step 14: 城市选择杭州市
    page.get_by_text('城市').click()
    page.locator('.el-select-dropdown__item').filter(has_text='杭州市').click()
    page.wait_for_timeout(2000)
    # step 15: 区县选择西湖区
    page.get_by_text('区县').click()
    page.locator('.el-select-dropdown__item').filter(has_text='西湖区').click()
    page.wait_for_timeout(2000)
    # step 16: 在"请输入详细地址，如街道、门牌号等"输入框输入 "XX街道XXXX小区1号楼"
    page.get_by_placeholder('请输入详细地址，如街道、门牌号等', exact=True).fill('XX街道XXXX小区1号楼')
    page.wait_for_timeout(2000)
    # step 17: 勾选"设为默认地址"
    page.get_by_text('设为默认地址').click()
    page.wait_for_timeout(2000)
    # step 18: 点击"保存地址"按钮，等待保存完成
    page.get_by_role('button', name='保存地址').click()
    page.wait_for_timeout(1000)
    page.wait_for_timeout(2000)
    # step 19: 在顶部"搜索商品..."输入框输入 "耳机" 后按搜索按钮
    page.get_by_placeholder('搜索商品...', exact=True).fill('耳机')
    page.get_by_placeholder('搜索商品...', exact=True).press('Enter')
    page.wait_for_timeout(2000)
    # step 20: 在商品列表页点击标题为"小米 Redmi AirDots"的商品
    page.get_by_text('小米 Redmi AirDots').click()
    page.wait_for_timeout(2000)
    # step 21: 在商品详情页点击按钮"加入购物车"
    page.get_by_role('button', name='加入购物车').click()
    page.wait_for_timeout(2000)
    # step 22: 点击"购物车"菜单进入购物车页面
    page.get_by_role('link', name='购物车').click()
    page.wait_for_timeout(2000)
    # step 23: 点击"结算(1)"按钮
    page.get_by_role('button', name='结算 (1)').click()
    page.wait_for_timeout(2000)
    # step 24: 断言：页面应出现"订单提交成功"
    page.get_by_role('button', name='提交订单').click()
    expect(page.get_by_text('订单提交成功')).to_be_visible()
    page.wait_for_timeout(2000)
    # step 25: 在「选择支付方式」弹窗中点击「支付宝支付」
    page.get_by_text('支付宝支付').click()
    page.wait_for_timeout(2000)
    # step 26: 断言：页面应出现"支付成功"
    expect(page.get_by_text('已支付')).to_be_visible()

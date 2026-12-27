# auto-generated — do not edit by hand unless for hotfix
from playwright.sync_api import expect

def test_register_success_switch_login_tab(page):
    page.goto("http://localhost:4173/#/login?type=register")
    page.wait_for_timeout(2000)
    # step 1: 确认当前在「注册」Tab；若为「登录」Tab则点击「注册」
    if page.get_by_text('登录').first.is_visible() and page.get_by_text('注册').first.is_visible():
        page.get_by_text('注册').first.click()
    page.wait_for_timeout(2000)
    # step 2: 在注册表单「请输入手机号」输入框输入 "13980080114"
    page.get_by_role('textbox', name='请输入手机号').fill('13980080114')
    page.wait_for_timeout(2000)
    # step 3: 在「请输入密码（6-16位）」输入框输入 "12345678"
    page.get_by_placeholder('请输入密码（6-16位）', exact=True).fill('12345678')
    page.wait_for_timeout(2000)
    # step 4: 在「请确认密码」输入框输入 "12345678"
    page.get_by_placeholder('请确认密码', exact=True).fill('12345678')
    page.wait_for_timeout(2000)
    # step 5: 点击「注册」按钮
    page.get_by_role('button', name='注册').click()
    page.wait_for_timeout(2000)
    # step 6: 断言：页面已切换至「登录」Tab（可见「登录」按钮，且「请确认密码」输入框不可见）
    expect(page.get_by_role('button', name='登录')).to_be_visible()
    expect(page.get_by_placeholder('请确认密码', exact=True)).not_to_be_visible()
    page.wait_for_timeout(2000)
    # step 7: 断言：页面已切换至「登录」Tab（可见「登录」按钮，且「请确认密码」输入框不可见）
    expect(page.get_by_role('button', name='登录')).to_be_visible()
    expect(page.get_by_placeholder('请确认密码', exact=True)).to_be_hidden()
    page.wait_for_timeout(2000)
    # step 8: 断言：登录页「请输入手机号」输入框已自动填入注册时使用的手机号
    expect(page.get_by_role('textbox', name='请输入手机号')).to_have_value('13980080114')

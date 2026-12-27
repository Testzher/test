# auto-generated — do not edit by hand unless for hotfix
from playwright.sync_api import expect

def test_login_demo(page):
    page.goto("http://localhost:4173/")
    page.wait_for_timeout(2000)
    # step 1: 点击"登录"按钮，打开登录页面
    page.get_by_role("link", name="登录", exact=True).click()
    page.wait_for_timeout(2000)
    # step 2: 在"请输入手机号"输入框输入 "18000000022"
    page.get_by_placeholder("请输入手机号").first.fill("18000000022")
    page.wait_for_timeout(2000)
    # step 3: 在"请输入密码"输入框输入 "123456"
    page.get_by_placeholder("请输入密码").first.fill("123456")
    page.wait_for_timeout(2000)
    # step 4: 点击"登录"按钮
    page.get_by_role("button", name="登录").click()
    page.wait_for_timeout(2000)
    # step 5: 断言：页面应出现"18000000022"
    expect(page.get_by_text("18000000022").first).to_be_visible()

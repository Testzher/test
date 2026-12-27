from __future__ import annotations

import json

from config import LLM_RETRY
from ui.llm_client import chat_json

SYSTEM_PROMPT = """你是 Playwright 单步代码生成器。根据自然语言步骤与页面可交互 DOM 快照，输出一个 JSON 对象。
只输出 JSON，不要 markdown。格式：{"code":"<单步 Python 代码>"}
规则：
- 必须使用 Playwright sync_api 风格的 Python 代码；禁止 await、禁止 async/await 写法
- code 只能使用已注入变量 page 与 expect（必要时）；禁止 re、asyncio 等未注入名字
- 文案/正则匹配用普通字符串，例如 page.get_by_text("添加收货地址")；禁止 JS 正则 /.../，禁止 re.compile(...)
- 单步完成当前自然语言意图；同一自然语言步骤内可写多行代码；不要跨用例步骤写流程；不要 page.goto 除非步骤明确要求打开 URL
- 优先使用 snapshot.elements 中的 placeholder / name / text / role / selector
- 禁止使用动态 id 选择器：不得写 page.locator("#el-id-...") 或任何 #el-id-*、匹配 el-id- 的 CSS id
- 输入框优先 page.get_by_placeholder(...)；引擎会自动补 exact=True，你也可显式写 exact=True。页面上有隐藏的同名控件时，只对当前可见区域操作
- 按钮优先 page.get_by_role("button", name=...)
- 多个同文案控件并存时（如登录/注册双表单）：禁止直接 get_by_placeholder("请输入手机号").fill（会 strict 双匹配）。手机号用 page.get_by_role("textbox", name="请输入手机号").fill(...)；注册密码用 get_by_placeholder("请输入密码（6-16位）")，确认密码用 get_by_placeholder("请确认密码")，以区别登录框「请输入密码」
- 短时 Toast（如「注册成功，请登录」约 3 秒消失）：若自然语言断言要求 Toast 文案，优先改为断言稳定后果（已切「登录」Tab、可见「登录」按钮、「请确认密码」不可见、手机号已回填）；不要单独长时间 wait Toast
- 下拉/选择类步骤（如「省份选择浙江省」「城市选择杭州市」）：必须在同一次 code 里完成「打开下拉 + 点击目标选项」；禁止只点占位文案（如只 click「省份」/「城市」/「区县」而不选选项）。推荐：先 click 对应下拉（get_by_text / get_by_placeholder / .el-select），再 page.locator(".el-select-dropdown__item").filter(has_text="目标选项").click()（或对可见选项 get_by_text("目标选项").click()）；选完后占位应变为目标值
- 级联下拉：城市依赖省份已选、区县依赖城市已选；若快照仍显示占位或出现 No data，应先完成上级选择，不要对空列表点选项
- 禁止 import、文件、网络、子进程、eval
- 断言可见文案用 expect(page.get_by_text(...)).to_be_visible() 或 page.get_by_text(...).first.wait_for(state="visible")
"""


def plan_step_code(
    step: str,
    snapshot: dict,
    description: str = "",
    previous_error: str | None = None,
    previous_code: str | None = None,
) -> str:
    payload = {
        "description": (description or "")[:500],
        "step": step,
        "snapshot": snapshot,
    }
    if previous_error:
        payload["previous_error"] = previous_error
        payload["previous_code"] = previous_code or ""
    user = json.dumps(payload, ensure_ascii=False)
    last_error: Exception | None = None
    attempts = 1 + max(0, int(LLM_RETRY))
    for _ in range(attempts):
        try:
            raw = chat_json(SYSTEM_PROMPT, user)
            data = json.loads(raw)
            if isinstance(data, dict) and "code" in data:
                code = data["code"]
            elif isinstance(data, dict) and "python" in data:
                code = data["python"]
            else:
                raise ValueError("LLM JSON missing code")
            if not isinstance(code, str) or not code.strip():
                raise ValueError("empty code from LLM")
            return code.strip()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
    raise RuntimeError(f"plan_step_code failed after retries: {last_error}")

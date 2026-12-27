"""功能用例 → ui-aitest Markdown：LLM 改写并写文件。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Optional

from src.execution.functional_case_parse import FunctionalCase
from src.utils.llm_adapter import create_llm_adapter_for_code_generation

REGISTER_ENTRY_BASE = "${BASE_URL}#/login?type=register"
REGISTER_TAB_STEP = "确认当前在「注册」Tab；若为「登录」Tab则点击「注册」"
ASSERT_LOGIN_TAB = (
    "断言：页面已切换至「登录」Tab（可见「登录」按钮，且「请确认密码」输入框不可见）"
)
ASSERT_PHONE_PREFILLED = (
    "断言：登录页「请输入手机号」输入框已自动填入注册时使用的手机号"
)

REWRITE_SYSTEM_PROMPT = """你是 UI 自动化测试用例编写专家。将功能测试用例改写为 ui-aitest Markdown 格式。

输出必须严格符合以下 schema（不要输出多余说明）：

# <用例标题>
id: <snake_case_id>
base_url: ${BASE_URL}

## 场景说明
<一句话描述测试场景>

## 步骤
1. <自然语言操作步骤>
2. 断言：<预期结果的自然语言描述>
...

规则：
1. 步骤使用自然语言描述用户操作，便于 AI 浏览器自动化执行
2. 每条预期结果改写为独立步骤，前缀「断言：」
3. 禁止出现 Playwright API（如 page.click、getByRole、locator 等）
4. 保留原用例的业务语义与数据
5. 只输出 Markdown 正文，不要代码块包裹
6. 页面入口必须可执行，禁止只写「打开注册页面」「打开登录页」这类模糊步骤：
   - 注册相关用例：优先 base_url 设为 ${BASE_URL}#/login?type=register，第一步写「确认当前在「注册」Tab；若为「登录」Tab则点击「注册」」
   - 若必须从首页进入：base_url 保持 ${BASE_URL}，第一步写「点击「免费注册」」或「点击「请登录」」
   - 需要 page.goto 时，步骤须写明完整 hash 路由，例如「打开 URL：${BASE_URL}#/login?type=register」
7. 登录相关（非注册）可用 base_url: ${BASE_URL}#/login，或首页点击「请登录」
8. 注册成功类断言不要依赖短时 Toast（如「注册成功，请登录」约 3 秒消失）；改为稳定后果：
   - 断言：页面已切换至「登录」Tab（可见「登录」按钮，且「请确认密码」输入框不可见）
   - 断言：登录页「请输入手机号」输入框已自动填入注册时使用的手机号
   - 禁止单独断言「Toast 几秒后消失」"""

_UNSAFE_FILENAME_RE = re.compile(r'[/\\:*?"<>|:\s]+')
_FENCE_RE = re.compile(r"^```(?:markdown|md)?\s*\n?", re.IGNORECASE)
_TRAILING_FENCE_RE = re.compile(r"\n?```\s*$")
_BASE_URL_LINE_RE = re.compile(r"(?m)^base_url:\s*.+$")
_FIRST_STEP_RE = re.compile(r"(?m)^1\.\s*(.+)$")
_STEP_LINE_RE = re.compile(r"(?m)^(\d+)\.\s*(.+)$")
_VAGUE_OPEN_REGISTER_RE = re.compile(
    r"^打开(?:登录/)?注册页面(?:[，,]\s*切换至[「\"]注册[」\"]\s*Tab)?$"
)
_CLICK_FREE_REGISTER_RE = re.compile(r"点击[「\"]?免费注册[」\"]?")
_EPHEMERAL_TOAST_ASSERT_RE = re.compile(
    r"断言：.*(注册成功|Toast|轻提示|成功提示)",
    re.IGNORECASE,
)
_TOAST_DISAPPEAR_RE = re.compile(r"断言：.*(Toast|轻提示).*(消失|自动消失)")
_LOGIN_TAB_ASSERT_RE = re.compile(r"断言：.*(登录[」\"]?\s*Tab|切换至.*登录)")
_PHONE_PREFILL_ASSERT_RE = re.compile(r"断言：.*(手机号).*(填入|回填|自动)")

ChatFn = Callable[[str, Optional[str]], str]


def safe_case_filename(name: str) -> str:
    """将用例 ID 转为安全文件名（替换 / : 等非法字符）。"""
    cleaned = _UNSAFE_FILENAME_RE.sub("_", (name or "").strip())
    return cleaned.strip("_") or "case"


def _looks_like_register_case(text: str) -> bool:
    head = (text or "")[:800]
    return "注册" in head


def _renumber_steps(body: str) -> str:
    """将 ## 步骤 下有序列表重新编号为从 1 连续递增。"""
    marker = "## 步骤"
    idx = body.find(marker)
    if idx < 0:
        return body
    head, tail = body[:idx], body[idx:]
    lines = tail.splitlines()
    out: list[str] = []
    n = 0
    for line in lines:
        m = _STEP_LINE_RE.match(line)
        if m:
            n += 1
            out.append(f"{n}. {m.group(2).strip()}")
        else:
            out.append(line)
    return head + "\n".join(out)


def _normalize_register_success_assertions(body: str) -> str:
    """把短时 Toast 成功断言替换为登录 Tab / 手机号回填等稳定断言。"""
    marker = "## 步骤"
    idx = body.find(marker)
    if idx < 0:
        return body
    head, steps_block = body[:idx], body[idx:]
    lines = steps_block.splitlines()
    new_lines: list[str] = []
    need_login_tab = False
    need_phone = False
    has_login_tab = False
    has_phone = False

    for line in lines:
        m = _STEP_LINE_RE.match(line)
        if not m:
            new_lines.append(line)
            continue
        nl = m.group(2).strip()
        if _TOAST_DISAPPEAR_RE.search(nl):
            continue
        if _EPHEMERAL_TOAST_ASSERT_RE.search(nl) and (
            "注册成功" in nl or "Toast" in nl or "轻提示" in nl or "成功提示" in nl
        ):
            # 纯 Toast/文案成功断言 → 记为需要稳定断言，本行丢弃
            if "登录" not in nl or "Tab" not in nl:
                need_login_tab = True
                need_phone = True
                continue
        if _LOGIN_TAB_ASSERT_RE.search(nl):
            has_login_tab = True
            new_lines.append(f"{m.group(1)}. {ASSERT_LOGIN_TAB}")
            continue
        if _PHONE_PREFILL_ASSERT_RE.search(nl):
            has_phone = True
            new_lines.append(f"{m.group(1)}. {ASSERT_PHONE_PREFILLED}")
            continue
        new_lines.append(line)

    if need_login_tab and not has_login_tab:
        new_lines.append(f"99. {ASSERT_LOGIN_TAB}")
        has_login_tab = True
    if need_phone and not has_phone:
        new_lines.append(f"99. {ASSERT_PHONE_PREFILLED}")

    # 若原有登录 Tab 断言很弱（仅「自动切换」），上面已替换；确保至少有一条
    if has_login_tab or has_phone or need_login_tab or need_phone:
        pass

    return _renumber_steps(head + "\n".join(new_lines))


def normalize_ui_case_entry(text: str) -> str:
    """规范化注册入口与注册成功断言（短时 Toast → 稳定后果）。"""
    body = (text or "").strip()
    if not body or not _looks_like_register_case(body):
        return body

    first = _FIRST_STEP_RE.search(body)
    first_nl = (first.group(1).strip() if first else "")

    # 已从首页点「免费注册」：保持首页 base_url
    if _CLICK_FREE_REGISTER_RE.search(first_nl):
        if not _BASE_URL_LINE_RE.search(body):
            body = re.sub(r"(?m)^(id:\s*\S+\s*)$", r"\1\nbase_url: ${BASE_URL}", body, count=1)
        else:
            body = _BASE_URL_LINE_RE.sub("base_url: ${BASE_URL}", body, count=1)
    else:
        body = (
            _BASE_URL_LINE_RE.sub(f"base_url: {REGISTER_ENTRY_BASE}", body, count=1)
            if _BASE_URL_LINE_RE.search(body)
            else re.sub(
                r"(?m)^(id:\s*\S+\s*)$",
                rf"\1\nbase_url: {REGISTER_ENTRY_BASE}",
                body,
                count=1,
            )
        )
        if first and _VAGUE_OPEN_REGISTER_RE.match(first_nl):
            body = _FIRST_STEP_RE.sub(f"1. {REGISTER_TAB_STEP}", body, count=1)
        elif first and first_nl.startswith("打开") and "注册" in first_nl and "URL" not in first_nl:
            body = _FIRST_STEP_RE.sub(f"1. {REGISTER_TAB_STEP}", body, count=1)

    body = _normalize_register_success_assertions(body)
    return body.strip()


def build_rewrite_prompt(case: FunctionalCase) -> str:
    """组装 LLM 改写用户提示，包含步骤与预期（预期需改写为「断言：」）。"""
    steps_text = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(case.steps)) or "（无）"
    expected_text = "\n".join(f"{i + 1}. {e}" for i, e in enumerate(case.expected)) or "（无）"
    entry_hint = ""
    blob = f"{case.case_id} {case.title} {case.feature} {case.preconditions} {expected_text}"
    if "注册" in blob:
        entry_hint = (
            f"\n入口要求：本用例与注册相关。请将 base_url 设为 {REGISTER_ENTRY_BASE}，"
            f"第一步使用「{REGISTER_TAB_STEP}」（不要只写打开注册页面）。\n"
        )
        if "成功" in blob or "Toast" in blob:
            entry_hint += (
                "成功断言要求：不要断言短时 Toast 文案；使用「"
                + ASSERT_LOGIN_TAB
                + "」与「"
                + ASSERT_PHONE_PREFILLED
                + "」。\n"
            )
    return f"""请将以下功能测试用例改写为 ui-aitest Markdown 格式。

用例ID：{case.case_id}
标题：{case.title}
优先级：{case.priority}
功能点：{case.feature}
前置条件：{case.preconditions or "无"}
{entry_hint}
操作步骤：
{steps_text}

预期结果（请改写为步骤中的「断言：」）：
{expected_text}

输出 id 建议使用 snake_case（如 login_01）。"""


def parse_llm_ui_markdown(raw: str) -> str:
    """解析 LLM 输出，去除 markdown 代码块包裹。"""
    text = (raw or "").strip()
    text = _FENCE_RE.sub("", text)
    text = _TRAILING_FENCE_RE.sub("", text)
    return text.strip()


def validate_ui_case_markdown(text: str) -> None:
    """校验 ui-aitest Markdown 最小 schema；不通过则抛 ValueError。"""
    body = (text or "").strip()
    missing: list[str] = []
    if not re.search(r"(?m)^#\s+\S", body):
        missing.append("# 标题")
    if not re.search(r"(?m)^id:\s*\S", body):
        missing.append("id:")
    if "## 步骤" not in body:
        missing.append("## 步骤")
    if missing:
        raise ValueError(f"ui-aitest markdown schema 不完整，缺少: {', '.join(missing)}")


def write_ui_case_file(out_dir: Path, case_id: str, text: str) -> Path:
    """将改写后的 Markdown 写入 out_dir/<safe_filename>.md。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{safe_case_filename(case_id)}.md"
    path = out_dir / filename
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def _default_chat_fn() -> ChatFn:
    adapter = create_llm_adapter_for_code_generation()

    def chat(prompt: str, system: Optional[str] = None) -> str:
        return adapter.chat(prompt, system)

    return chat


def rewrite_one_case(
    case: FunctionalCase,
    chat_fn: Optional[ChatFn] = None,
) -> str:
    """调用 LLM 改写单条用例，返回 ui-aitest Markdown 文本。"""
    fn = chat_fn or _default_chat_fn()
    prompt = build_rewrite_prompt(case)
    raw = fn(prompt, REWRITE_SYSTEM_PROMPT)
    text = parse_llm_ui_markdown(raw)
    validate_ui_case_markdown(text)
    return normalize_ui_case_entry(text)


def rewrite_all_cases(
    cases: list[FunctionalCase],
    out_dir: Path,
    chat_fn: Optional[ChatFn] = None,
) -> dict:
    """批量改写并写文件；单条失败继续，返回统计与错误列表。"""
    fn = chat_fn or _default_chat_fn()
    out_dir = Path(out_dir)
    files: list[str] = []
    errors: list[str] = []
    ok = 0
    failed = 0

    for case in cases:
        try:
            md = rewrite_one_case(case, chat_fn=fn)
            path = write_ui_case_file(out_dir, case.case_id, md)
            files.append(str(path))
            ok += 1
        except Exception as exc:
            failed += 1
            errors.append(f"{case.case_id}: {exc}")

    return {
        "total": len(cases),
        "ok": ok,
        "failed": failed,
        "files": files,
        "errors": errors,
    }


__all__ = [
    "REWRITE_SYSTEM_PROMPT",
    "REGISTER_ENTRY_BASE",
    "REGISTER_TAB_STEP",
    "ASSERT_LOGIN_TAB",
    "ASSERT_PHONE_PREFILLED",
    "ChatFn",
    "safe_case_filename",
    "normalize_ui_case_entry",
    "build_rewrite_prompt",
    "parse_llm_ui_markdown",
    "validate_ui_case_markdown",
    "write_ui_case_file",
    "rewrite_one_case",
    "rewrite_all_cases",
]

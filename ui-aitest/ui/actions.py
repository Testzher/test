from __future__ import annotations

from dataclasses import dataclass
from typing import Any

ACTION_TYPES = frozenset({"goto", "fill", "click", "assert_text", "assert_url", "wait"})


@dataclass(frozen=True)
class Action:
    type: str
    target: str | None = None
    value: str | None = None
    selector: str | None = None
    text: str | None = None
    url: str | None = None
    contains: str | None = None
    ms: int | None = None


def parse_action(data: Any) -> Action:
    if isinstance(data, list):
        if not data:
            raise ValueError("empty action list")
        data = data[0]
    if not isinstance(data, dict):
        raise ValueError("action must be object")
    t = data.get("type")
    if t not in ACTION_TYPES:
        raise ValueError(f"unsupported action type: {t}")
    text = data.get("text")
    contains = data.get("contains")
    # LLM 常把 assert_text 的文案误填到 contains（该字段本属 assert_url）
    if t == "assert_text" and not text and contains:
        text = contains
    return Action(
        type=t,
        target=data.get("target"),
        value=data.get("value"),
        selector=data.get("selector"),
        text=text,
        url=data.get("url"),
        contains=contains,
        ms=data.get("ms"),
    )


def match_selector_from_snapshot(snapshot: dict, target: str) -> str | None:
    if not target:
        return None
    needle = target.strip().lower()
    elements = snapshot.get("elements") or []
    scored: list[tuple[int, str]] = []
    for el in elements:
        sel = el.get("selector")
        if not sel:
            continue
        blob = " ".join(
            str(el.get(k) or "")
            for k in ("placeholder", "name", "text", "aria_label", "label", "role", "tag")
        ).lower()
        score = 0
        if needle == str(el.get("placeholder") or "").lower():
            score += 5
        if needle in blob:
            score += 2
        if score:
            scored.append((score, sel))
    if not scored:
        return None
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored[0][1]


def _button_accessible_names(target: str) -> list[str]:
    """从 target 推导 get_by_role(button) 可用的 accessible name。"""
    raw = (target or "").strip()
    if not raw:
        return []
    names: list[str] = [raw]
    if raw.endswith("按钮"):
        base = raw[: -len("按钮")].strip()
        if base and base not in names:
            names.append(base)
    return names


def _try_click_by_role(page: Any, action: Action) -> Any | None:
    """点击优先按 button role 定位，避免误用输入框等错误 selector。"""
    if action.type != "click" or not action.target:
        return None
    for name in _button_accessible_names(action.target):
        try:
            loc = page.get_by_role("button", name=name)
            if loc.count() > 0:
                return loc.first
        except Exception:  # noqa: BLE001
            continue
    return None


def _resolve_locator(page: Any, action: Action, snapshot: dict | None) -> Any:
    if action.type == "click":
        by_role = _try_click_by_role(page, action)
        if by_role is not None:
            return by_role

    candidates: list[str] = []
    if action.selector:
        candidates.append(action.selector)
    if snapshot is not None and action.target:
        matched = match_selector_from_snapshot(snapshot, action.target)
        if matched and matched not in candidates:
            candidates.append(matched)
    if action.target and action.target not in candidates:
        # Playwright text / role style fallbacks
        candidates.append(f"text={action.target}")
        candidates.append(f'role=button[name="{action.target}"]')

    last_error: Exception | None = None
    for sel in candidates:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0:
                return loc
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
    raise LookupError(
        f"cannot locate element for action={action.type} target={action.target!r} "
        f"selector={action.selector!r}; last_error={last_error}"
    )


def execute_action(page: Any, action: Action, snapshot: dict | None = None) -> None:
    from config import DEFAULT_TIMEOUT_MS

    page.set_default_timeout(DEFAULT_TIMEOUT_MS)

    if action.type == "goto":
        if not action.url:
            raise ValueError("goto requires url")
        page.goto(action.url)
        return

    if action.type == "wait":
        if action.ms is not None:
            page.wait_for_timeout(int(action.ms))
            return
        if action.text:
            page.get_by_text(action.text).first.wait_for(state="visible")
            return
        raise ValueError("wait requires ms or text")

    if action.type == "assert_text":
        needle = action.text or action.contains
        if not needle:
            raise ValueError("assert_text requires text")
        loc = page.get_by_text(needle).first
        loc.wait_for(state="visible")
        return

    if action.type == "assert_url":
        current = page.url
        if action.url and current != action.url and action.url not in current:
            raise AssertionError(f"url expected {action.url!r}, got {current!r}")
        if action.contains and action.contains not in current:
            raise AssertionError(f"url should contain {action.contains!r}, got {current!r}")
        if not action.url and not action.contains:
            raise ValueError("assert_url requires url or contains")
        return

    if action.type == "fill":
        if action.value is None:
            raise ValueError("fill requires value")
        loc = _resolve_locator(page, action, snapshot)
        loc.fill(str(action.value))
        return

    if action.type == "click":
        loc = _resolve_locator(page, action, snapshot)
        loc.click()
        return

    raise ValueError(f"unsupported action type: {action.type}")

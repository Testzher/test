from __future__ import annotations

import ast
import re
from typing import Any

# 允许的名称根
_ALLOWED_ROOTS = frozenset({"page", "expect"})

# Load 上下文允许的 Name（sync 执行器已注入或字面量）
_ALLOWED_NAMES = frozenset({"page", "expect", "True", "False", "None"})

# Attribute 调用允许的方法名（可按需扩展）
_ALLOWED_METHODS = frozenset({
    "click", "fill", "press", "type", "check", "uncheck", "select_option",
    "hover", "focus", "blur", "clear", "wait_for", "wait_for_timeout",
    "goto", "reload", "get_by_role", "get_by_text", "get_by_label",
    "get_by_placeholder", "get_by_test_id", "get_by_alt_text", "get_by_title",
    "locator", "first", "nth", "filter", "or_", "and_",
    "evaluate", "inner_text", "text_content", "is_visible", "count",
    "to_be_visible", "to_contain_text", "to_have_url", "to_have_text",
    "to_have_value", "not_to_be_visible",
})


def strip_code_fence(code: str) -> str:
    s = code.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:python)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```$", "", s)
    return s.strip()


class _EnsurePlaceholderExact(ast.NodeTransformer):
    """为 get_by_placeholder(...) 补上 exact=True，避免子串命中多个控件。"""

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "get_by_placeholder":
            if not any(kw.arg == "exact" for kw in node.keywords):
                node.keywords.append(
                    ast.keyword(arg="exact", value=ast.Constant(value=True))
                )
        return node


def ensure_placeholder_exact(code: str) -> str:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    tree = _EnsurePlaceholderExact().visit(tree)
    ast.fix_missing_locations(tree)
    return ast.unparse(tree)


def normalize_playwright_code(code: str) -> str:
    """剥除 sync 执行器不兼容的 await，并为 placeholder 补 exact=True。"""
    cleaned = strip_code_fence(code)
    cleaned = re.sub(r"\bawait\s+", "", cleaned).strip()
    if not cleaned:
        return cleaned
    return ensure_placeholder_exact(cleaned)


def validate_playwright_code(code: str) -> str:
    cleaned = normalize_playwright_code(code)
    if not cleaned:
        raise ValueError("empty code")
    try:
        tree = ast.parse(cleaned)
    except SyntaxError as exc:
        raise ValueError(f"syntax error: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Await):
            raise ValueError("await not allowed (sync Playwright only)")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ValueError("import not allowed")
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id not in _ALLOWED_ROOTS:
                if node.func.id != "expect":
                    raise ValueError(f"call not allowed: {node.func.id}")
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in _ALLOWED_NAMES:
                raise ValueError(f"name not allowed: {node.id}")
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            if node.attr.startswith("__"):
                raise ValueError(f"dunder not allowed: {node.attr}")
            if node.attr in {"system", "popen", "remove", "unlink"}:
                raise ValueError(f"attr not allowed: {node.attr}")

    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    if not (names & _ALLOWED_ROOTS):
        raise ValueError("code must use page or expect")
    return cleaned


def execute_playwright_code(page: Any, code: str, wait_ms: int = 2000) -> str:
    cleaned = validate_playwright_code(code)
    page.wait_for_timeout(int(wait_ms))
    try:
        from playwright.sync_api import expect
    except Exception:  # noqa: BLE001
        expect = None  # type: ignore
    globals_dict = {"__builtins__": {}, "page": page, "expect": expect}
    exec(cleaned, globals_dict, {})  # noqa: S102
    return cleaned

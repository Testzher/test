"""pytest 插件：失败时落盘请求/响应详情，并挂到 HTML 报告。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest


def _artifacts_dir() -> Path:
    raw = os.getenv("API_AITEST_ARTIFACTS_DIR", "").strip()
    if raw:
        path = Path(raw)
    else:
        path = Path("reports") / "artifacts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_name(nodeid: str) -> str:
    return (
        nodeid.replace("/", "_")
        .replace("\\", "_")
        .replace("::", "__")
        .replace(" ", "_")[:180]
    )


def _dump_exchange(client: Any, nodeid: str) -> Path | None:
    exchange = getattr(client, "last_exchange", None)
    if not exchange:
        return None
    out = _artifacts_dir() / f"{_safe_name(nodeid)}_exchange.json"
    payload = {
        "nodeid": nodeid,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "exchange": exchange,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return out


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return

    client = item.funcargs.get("api_client") or item.funcargs.get("auth_client")
    if client is None:
        return

    path = _dump_exchange(client, item.nodeid)
    if path is None:
        return

    # pytest-html extras（若已安装）
    try:
        from pytest_html import extras  # type: ignore

        extra = getattr(report, "extras", None)
        if extra is None:
            report.extras = []
            extra = report.extras
        extra.append(extras.url(path.as_uri(), name="request_response_json"))
        exchange = getattr(client, "last_exchange", {}) or {}
        html = (
            "<div style='font-family:monospace;white-space:pre-wrap;'>"
            f"<b>{exchange.get('method')} {exchange.get('url')}</b>\n"
            f"status={exchange.get('status_code')} elapsed_ms={exchange.get('elapsed_ms')}\n"
            f"request={json.dumps(exchange.get('request_body'), ensure_ascii=False, default=str)}\n"
            f"response={json.dumps(exchange.get('response_body'), ensure_ascii=False, default=str)}"
            "</div>"
        )
        extra.append(extras.html(html))
    except Exception:  # noqa: BLE001
        pass

    # API 测试无真实浏览器截图；写入占位说明，满足「失败附件」约定
    shot = _artifacts_dir() / f"{_safe_name(item.nodeid)}_screenshot.txt"
    shot.write_text(
        "API 自动化无页面截图。失败时请查看同目录 *_exchange.json 中的请求/响应详情。\n"
        f"nodeid={item.nodeid}\n",
        encoding="utf-8",
    )

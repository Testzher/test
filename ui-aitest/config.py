from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")

_cases_env = os.getenv("CASES_DIR", "").strip()
CASES_DIR = Path(_cases_env) if _cases_env else (ROOT_DIR / "cases")
DEMO_DIR = ROOT_DIR / "demo"
REPORTS_DIR = ROOT_DIR / "reports"
ARTIFACTS_DIR = ROOT_DIR / "artifacts"
LOGS_DIR = ROOT_DIR / "logs"

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
BASE_URL = os.getenv("BASE_URL", "")
HEADLESS = os.getenv("HEADLESS", "true").lower() in {"1", "true", "yes", "on"}
# 空=下载的 Chromium；设为 chrome 则用本机 Google Chrome（可跳过 playwright install）
BROWSER_CHANNEL = os.getenv("BROWSER_CHANNEL", "").strip().lower()

DEFAULT_TIMEOUT_MS = 10_000
LLM_RETRY = 1

GENERATED_DIR = ROOT_DIR / "generated"
RUN_MODE = os.getenv("RUN_MODE", "generate").strip().lower()
STEP_WAIT_MS = int(os.getenv("STEP_WAIT_MS", "2000"))
CODE_RETRY = int(os.getenv("CODE_RETRY", "1"))


def resolve_base_url(raw: str | None) -> str:
    value = (raw or BASE_URL or "").strip()
    if "${BASE_URL}" not in value:
        return value
    base = BASE_URL or ""
    if value == "${BASE_URL}":
        return base
    suffix = value.replace("${BASE_URL}", "", 1)
    if suffix.startswith("#"):
        return base.rstrip("/") + "/" + suffix
    return base.rstrip("/") + "/" + suffix.lstrip("/")

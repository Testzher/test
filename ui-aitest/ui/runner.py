from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from config import (
    CODE_RETRY,
    DEMO_DIR,
    GENERATED_DIR,
    RUN_MODE,
    STEP_WAIT_MS,
    resolve_base_url,
)
from ui.case_parser import UiCase
from ui.code_executor import execute_playwright_code
from ui.planner import plan_step_code
from ui.script_assembler import write_generated_script
from ui.snapshot import collect_snapshot
from utils.logger import setup_logger
from utils.report_artifacts import screenshot_path

logger = setup_logger()


def _append_jsonl(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _resolve_case_base(case: UiCase) -> str:
    base = resolve_base_url(case.base_url)
    if not base:
        base = (DEMO_DIR / "login.html").resolve().as_uri()
    return base


def _user_payload(
    step: str,
    snapshot: dict,
    description: str,
    previous_error: str | None,
    previous_code: str | None,
) -> dict:
    payload: dict = {
        "description": (description or "")[:500],
        "step": step,
        "snapshot": snapshot,
    }
    if previous_error:
        payload["previous_error"] = previous_error
        payload["previous_code"] = previous_code or ""
    return payload


def run_ui_case(page, case: UiCase, run_dir: Path) -> None:
    if RUN_MODE == "regress":
        return _run_regress(page, case, run_dir)
    if RUN_MODE != "generate":
        raise ValueError(f"unsupported RUN_MODE={RUN_MODE!r}")
    return _run_generate(page, case, run_dir)


def _run_generate(page, case: UiCase, run_dir: Path) -> None:
    base = _resolve_case_base(case)
    page.goto(base)
    log_path = run_dir / "steps.jsonl"
    collected_codes: list[str] = []
    max_attempts = 1 + max(0, int(CODE_RETRY))

    for idx, step in enumerate(case.steps, start=1):
        last_err: str | None = None
        last_code: str | None = None

        for attempt in range(1, max_attempts + 1):
            snapshot = collect_snapshot(page)
            payload = _user_payload(
                step, snapshot, case.description, last_err, last_code
            )
            user_prompt = json.dumps(payload, ensure_ascii=False)
            logger.info(
                "step %s attempt %s/%s user prompt: %s",
                idx,
                attempt,
                max_attempts,
                user_prompt,
            )
            logger.info(
                "step %s attempt %s DOM: %s",
                idx,
                attempt,
                json.dumps(snapshot, ensure_ascii=False),
            )

            code = plan_step_code(
                step,
                snapshot,
                description=case.description,
                previous_error=last_err,
                previous_code=last_code,
            )
            logger.info(
                "step %s attempt %s generated code:\n%s", idx, attempt, code
            )

            try:
                logger.info(
                    "step %s attempt %s execute start", idx, attempt
                )
                cleaned = execute_playwright_code(
                    page, code, wait_ms=STEP_WAIT_MS
                )
                logger.info(
                    "step %s attempt %s execute ok: %s",
                    idx,
                    attempt,
                    cleaned,
                )
                collected_codes.append(cleaned)
                _append_jsonl(
                    log_path,
                    {
                        "step": idx,
                        "nl": step,
                        "prompt": user_prompt,
                        "dom": snapshot,
                        "code": cleaned,
                        "attempt": attempt,
                        "ok": True,
                    },
                )
                break
            except Exception as exc:  # noqa: BLE001
                last_err = str(exc)
                last_code = code
                shot = screenshot_path(run_dir, idx)
                try:
                    page.screenshot(path=str(shot), full_page=True)
                except Exception:  # noqa: BLE001
                    pass
                _append_jsonl(
                    log_path,
                    {
                        "step": idx,
                        "nl": step,
                        "prompt": user_prompt,
                        "dom": snapshot,
                        "code": code,
                        "attempt": attempt,
                        "ok": False,
                        "error": last_err,
                        "screenshot": str(shot),
                    },
                )
                logger.exception(
                    "step %s attempt %s/%s failed: %s",
                    idx,
                    attempt,
                    max_attempts,
                    step,
                )
                if attempt >= max_attempts:
                    raise

    write_generated_script(
        case_id=case.id,
        base_url=base,
        steps_nl=list(case.steps),
        step_codes=collected_codes,
        wait_ms=STEP_WAIT_MS,
        dest_dir=GENERATED_DIR,
    )
    logger.info("generated script written for case %s", case.id)


def _run_regress(page, case: UiCase, run_dir: Path) -> None:
    del run_dir  # reserved for future artifacts; regress script self-contained
    path = GENERATED_DIR / f"{case.id}.py"
    if not path.exists():
        raise FileNotFoundError(
            f"missing {path}; run RUN_MODE=generate first"
        )

    module_name = f"ui_aitest_generated_{case.id}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load module from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    test_fn = None
    for name in dir(mod):
        if not name.startswith("test_"):
            continue
        candidate = getattr(mod, name)
        if callable(candidate):
            test_fn = candidate
            break
    if test_fn is None:
        raise AttributeError(f"no test_* function found in {path}")

    logger.info("regress: calling %s from %s", test_fn.__name__, path)
    test_fn(page)

from __future__ import annotations

from pathlib import Path

from config import GENERATED_DIR


def _safe_func_name(case_id: str) -> str:
    name = "".join(c if c.isalnum() or c == "_" else "_" for c in case_id)
    if not name or name[0].isdigit():
        name = f"case_{name}"
    return f"test_{name}"


def assemble_script(
    *,
    case_id: str,
    base_url: str,
    steps_nl: list[str],
    step_codes: list[str],
    wait_ms: int,
) -> str:
    if len(steps_nl) != len(step_codes):
        raise ValueError("steps_nl and step_codes length mismatch")
    fn = _safe_func_name(case_id)
    lines = [
        "# auto-generated — do not edit by hand unless for hotfix",
        "from playwright.sync_api import expect",
        "",
        f"def {fn}(page):",
        f'    page.goto("{base_url}")',
    ]
    for i, (nl, code) in enumerate(zip(steps_nl, step_codes), start=1):
        lines.append(f"    page.wait_for_timeout({int(wait_ms)})")
        lines.append(f"    # step {i}: {nl}")
        for code_line in code.strip().splitlines():
            lines.append(f"    {code_line}")
    lines.append("")
    return "\n".join(lines)


def write_generated_script(
    *,
    case_id: str,
    base_url: str,
    steps_nl: list[str],
    step_codes: list[str],
    wait_ms: int,
    dest_dir: Path | None = None,
) -> Path:
    root = dest_dir or GENERATED_DIR
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{case_id}.py"
    path.write_text(
        assemble_script(
            case_id=case_id,
            base_url=base_url,
            steps_nl=steps_nl,
            step_codes=step_codes,
            wait_ms=wait_ms,
        ),
        encoding="utf-8",
    )
    return path

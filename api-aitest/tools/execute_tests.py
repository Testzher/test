"""上传用例执行器：隔离目录 + pytest/unittest + HTML 报告。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from xml.etree import ElementTree as ET

from config import ENVIRONMENTS, ROOT_DIR, RUNS_DIR

Framework = Literal["pytest", "unittest"]

DEFAULT_TIMEOUT_SEC = 600
ALLOWED_CASE_SUFFIXES = {".py", ".zip"}
ALLOWED_DATA_SUFFIXES = {".json", ".yaml", ".yml", ".txt"}


class ExecuteTestsError(ValueError):
    """执行参数或准备阶段错误。"""


@dataclass
class Summary:
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    error: int = 0
    duration_seconds: float = 0.0


@dataclass
class ExecuteResult:
    run_id: str
    report_path: str
    report_file_name: str
    summary: dict[str, Any]
    execution_time: str
    framework: str
    environment: str
    parallel: bool
    exit_code: int
    log_path: str
    junit_path: str | None = None
    artifacts_dir: str | None = None
    timed_out: bool = False
    stdout_tail: str | None = None
    warnings: list[str] | None = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _run_id() -> str:
    return _utc_now().strftime("%Y%m%dT%H%M%S") + f"_{os.getpid()}"


def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "gbk", "utf-8-sig"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def detect_framework(target: Path) -> Framework:
    """根据文件内容粗判 unittest / pytest（默认 pytest）。"""
    if target.is_dir():
        samples = list(target.rglob("test_*.py"))[:5] + list(target.rglob("*_test.py"))[:5]
        texts = []
        for p in samples:
            try:
                texts.append(p.read_text(encoding="utf-8", errors="ignore")[:4000])
            except OSError:
                continue
        blob = "\n".join(texts)
    else:
        blob = target.read_text(encoding="utf-8", errors="ignore")[:8000]

    has_unittest = "unittest.TestCase" in blob or "import unittest" in blob
    has_pytest = "import pytest" in blob or "@pytest" in blob or "def test_" in blob
    if has_unittest and not has_pytest:
        return "unittest"
    return "pytest"


def _extract_zip(zip_path: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                raise ExecuteTestsError(f"ZIP 含非法路径: {info.filename}")
            zf.extract(info, dest)
    children = [p for p in dest.iterdir() if p.name not in {"__MACOSX"}]
    if len(children) == 1 and children[0].is_dir():
        return children[0]
    return dest


def _has_tests(dir_path: Path) -> bool:
    if not dir_path.is_dir():
        return False
    return any(dir_path.glob("test_*.py")) or any(dir_path.glob("*_test.py"))


def _resolve_zip_test_target(extracted: Path) -> Path:
    """从解压目录定位可执行用例根（兼容 generate-testcases 产物包）。"""
    if extracted.is_file() and extracted.suffix.lower() == ".py":
        return extracted

    preferred = [
        extracted / "generated" / "tests",
        extracted / "tests",
        extracted,
    ]
    for cand in preferred:
        if _has_tests(cand):
            return cand

    # 递归找最近的含 test_*.py 的目录
    hits = sorted(
        {p.parent for p in extracted.rglob("test_*.py") if p.is_file()},
        key=lambda p: (len(p.parts), str(p)),
    )
    if hits:
        return hits[0]

    raise ExecuteTestsError(
        "ZIP 中未找到可执行用例（需要 test_*.py）。"
        "请上传 pytest 用例包，或使用「生成用例」产出的 testcases_*.zip"
    )


def _ensure_generated_deps(extracted_root: Path, test_target: Path, warnings: list[str]) -> None:
    """
    生成用例 ZIP 常缺 Flow YAML / fallbacks。
    若解压后存在 generated/tests，则从项目补齐 generated/flows 与 data/fallbacks。
    """
    # 定位 zip 内的 generated 根
    generated_root: Path | None = None
    if (extracted_root / "generated" / "tests").is_dir():
        generated_root = extracted_root / "generated"
    elif test_target.name == "tests" and test_target.parent.name == "generated":
        generated_root = test_target.parent
    elif (ROOT_DIR / "generated" / "tests") == test_target:
        return

    if generated_root is None:
        # 单文件/扁平包：若用例引用 ../flows，尝试在同级补齐
        sibling_flows = test_target.parent / "flows" if test_target.is_file() else test_target / "flows"
        project_flows = ROOT_DIR / "generated" / "flows"
        if not sibling_flows.exists() and project_flows.is_dir():
            # 仅当目标旁没有 flows 且能从 py 中识别需要时再复制
            py_files = (
                [test_target]
                if test_target.is_file()
                else list(test_target.glob("test_*.py"))
            )
            needs_flow = any("flows" in p.read_text(encoding="utf-8", errors="ignore") for p in py_files[:20])
            if needs_flow:
                shutil.copytree(project_flows, sibling_flows, dirs_exist_ok=True)
                warnings.append(f"已从项目补齐 Flow 目录: {sibling_flows}")
        return

    dest_flows = generated_root / "flows"
    src_flows = ROOT_DIR / "generated" / "flows"
    if not dest_flows.exists() and src_flows.is_dir():
        shutil.copytree(src_flows, dest_flows)
        warnings.append("ZIP 缺少 generated/flows，已从项目补齐")

    dest_fb = generated_root / "data" / "fallbacks.json"
    src_fb = ROOT_DIR / "generated" / "data" / "fallbacks.json"
    if not dest_fb.exists() and src_fb.is_file():
        dest_fb.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_fb, dest_fb)
        warnings.append("ZIP 缺少 fallbacks.json，已从项目补齐")


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _parse_junit(junit_path: Path) -> Summary:
    summary = Summary()
    if not junit_path.is_file():
        return summary
    try:
        root = ET.parse(junit_path).getroot()
    except ET.ParseError:
        return summary

    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    if root.tag == "testsuites":
        suites = list(root.findall("testsuite"))

    for suite in suites:
        summary.total += int(suite.attrib.get("tests") or 0)
        summary.failed += int(suite.attrib.get("failures") or 0)
        summary.error += int(suite.attrib.get("errors") or 0)
        summary.skipped += int(suite.attrib.get("skipped") or 0)
        try:
            summary.duration_seconds += float(suite.attrib.get("time") or 0)
        except ValueError:
            pass

    summary.passed = max(
        0, summary.total - summary.failed - summary.error - summary.skipped
    )
    return summary


def _parse_pytest_stdout(text: str) -> Summary | None:
    m = re.search(
        r"=+\s*((?:\d+\s+\w+,?\s*)+)\s+in\s+([\d.]+)s\s*=+",
        text,
    )
    if not m:
        return None
    chunk, dur = m.group(1), m.group(2)
    summary = Summary(duration_seconds=float(dur))
    for part in re.findall(r"(\d+)\s+(passed|failed|skipped|error|errors)", chunk):
        n, kind = int(part[0]), part[1].rstrip("s")
        if kind == "passed":
            summary.passed = n
        elif kind == "failed":
            summary.failed = n
        elif kind == "skipped":
            summary.skipped = n
        elif kind == "error":
            summary.error = n
    summary.total = summary.passed + summary.failed + summary.skipped + summary.error
    return summary


def _simple_html_report(
    report_path: Path,
    *,
    title: str,
    summary: Summary,
    log_text: str,
    environment: str,
    framework: str,
) -> None:
    rows = [
        ("总数", summary.total),
        ("通过", summary.passed),
        ("失败", summary.failed),
        ("错误", summary.error),
        ("跳过", summary.skipped),
        ("耗时(s)", f"{summary.duration_seconds:.3f}"),
        ("环境", environment),
        ("框架", framework),
    ]
    body_rows = "".join(
        f"<tr><td>{k}</td><td><code>{v}</code></td></tr>" for k, v in rows
    )
    safe_log = (
        log_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<title>{title}</title>
<style>
body{{font-family:Segoe UI,PingFang SC,Microsoft YaHei,sans-serif;margin:24px;background:#0f1419;color:#e7eef7}}
table{{border-collapse:collapse;width:100%;max-width:720px;margin-bottom:20px}}
td,th{{border:1px solid #2f3b4c;padding:8px 10px;text-align:left}}
pre{{background:#1a222d;padding:14px;border-radius:10px;overflow:auto;max-height:480px;font-size:12px}}
h1{{font-size:1.4rem}}
</style></head><body>
<h1>{title}</h1>
<table>{body_rows}</table>
<h2>执行日志</h2>
<pre>{safe_log}</pre>
</body></html>
"""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(html, encoding="utf-8")


def _resolve_base_url(environment: str, base_url_override: str | None) -> str:
    if base_url_override and base_url_override.strip():
        return base_url_override.strip().rstrip("/")
    env = (environment or "dev").strip().lower()
    if env not in ENVIRONMENTS:
        raise ExecuteTestsError(f"environment 仅支持: {', '.join(ENVIRONMENTS)}")
    return ENVIRONMENTS[env].rstrip("/")


def prepare_workspace(
    *,
    test_case_bytes: bytes | None,
    test_case_filename: str | None,
    test_case_path: str | Path | None,
    test_data_bytes: bytes | None,
    test_data_filename: str | None,
    test_data_json: str | None,
    run_dir: Path,
) -> tuple[Path, list[str]]:
    """落盘用例与数据，返回 (pytest/unittest 目标路径, warnings)。"""
    warnings: list[str] = []
    cases_dir = run_dir / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)
    target: Path | None = None

    if test_case_bytes is not None and test_case_filename:
        name = Path(test_case_filename).name
        suffix = Path(name).suffix.lower()
        if suffix not in ALLOWED_CASE_SUFFIXES:
            raise ExecuteTestsError("test_case_file 仅支持 .py 或 .zip")
        saved = cases_dir / name
        _write_bytes(saved, test_case_bytes)
        if suffix == ".zip":
            extracted = _extract_zip(saved, cases_dir / "extracted")
            target = _resolve_zip_test_target(extracted)
            _ensure_generated_deps(extracted, target, warnings)
        else:
            target = saved
    elif test_case_path:
        src = Path(test_case_path)
        if not src.is_absolute():
            for base in (ROOT_DIR, ROOT_DIR / "generated" / "tests", ROOT_DIR / "tests"):
                cand = (base / test_case_path).resolve()
                if cand.exists():
                    src = cand
                    break
            else:
                src = (ROOT_DIR / test_case_path).resolve()
        if not src.exists():
            raise ExecuteTestsError(f"test_case_path 不存在: {test_case_path}")
        try:
            src.resolve().relative_to(ROOT_DIR.resolve())
        except ValueError as exc:
            raise ExecuteTestsError("test_case_path 必须位于 api-aitest 项目内") from exc
        # 原地执行，保留用例内相对路径（如 Flow YAML）
        target = src.resolve()
        # 记录引用，便于审计
        (cases_dir / "SOURCE.txt").write_text(str(target), encoding="utf-8")
    else:
        raise ExecuteTestsError("请上传 test_case_file，或提供 test_case_path")

    data_path = run_dir / "data" / "test_data.json"
    data_path.parent.mkdir(parents=True, exist_ok=True)
    if test_data_bytes is not None and test_data_filename:
        dname = Path(test_data_filename).name
        dsuffix = Path(dname).suffix.lower()
        if dsuffix and dsuffix not in ALLOWED_DATA_SUFFIXES:
            raise ExecuteTestsError("test_data 文件仅支持 json/yaml/yml/txt")
        raw_path = run_dir / "data" / dname
        _write_bytes(raw_path, test_data_bytes)
        if dsuffix in {".yaml", ".yml"}:
            try:
                import yaml

                obj = yaml.safe_load(_decode(test_data_bytes))
                data_path.write_text(
                    json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception as exc:  # noqa: BLE001
                raise ExecuteTestsError(f"test_data YAML 解析失败: {exc}") from exc
        elif dsuffix == ".json" or not dsuffix:
            text = _decode(test_data_bytes)
            json.loads(text)
            data_path.write_text(text, encoding="utf-8")
        else:
            data_path.write_text(_decode(test_data_bytes), encoding="utf-8")
            warnings.append("test_data 非 JSON，已原样保存；fixtures 可能无法解析")
    elif test_data_json and test_data_json.strip():
        try:
            obj = json.loads(test_data_json)
        except json.JSONDecodeError as exc:
            raise ExecuteTestsError(f"test_data JSON 无效: {exc}") from exc
        data_path.write_text(
            json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    else:
        default_data = ROOT_DIR / "data" / "test_data.json"
        if default_data.is_file():
            shutil.copy2(default_data, data_path)
        else:
            data_path.write_text("{}", encoding="utf-8")
            warnings.append("未提供 test_data，且默认 data/test_data.json 不存在")

    assert target is not None
    return target, warnings


def _build_pytest_cmd(
    target: Path,
    *,
    report_path: Path,
    junit_path: Path,
    parallel: bool,
    timeout_sec: int,
) -> list[str]:
    from utils.scenario_dedupe import batch_ignore_path_for_target

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(target),
        "-v",
        f"--html={report_path}",
        "--self-contained-html",
        f"--junitxml={junit_path}",
        "-p",
        "no:cacheprovider",
        "-p",
        "utils.pytest_capture_plugin",
        f"--rootdir={ROOT_DIR}",
        f"--override-ini=pythonpath={ROOT_DIR}",
    ]
    ignore = batch_ignore_path_for_target(target)
    if ignore is not None:
        cmd.append(f"--ignore={ignore}")

    try:
        import pytest_timeout  # noqa: F401

        per_test = max(30, min(timeout_sec, 300))
        cmd.append(f"--timeout={per_test}")
    except ImportError:
        pass

    if parallel:
        try:
            import xdist  # noqa: F401

            cmd.extend(["-n", "auto", "--dist", "loadscope"])
        except ImportError:
            pass
    return cmd


def _build_unittest_cmd(target: Path) -> list[str]:
    if target.is_file():
        return [sys.executable, "-m", "unittest", str(target)]
    return [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        str(target),
        "-p",
        "test*.py",
        "-v",
    ]


def execute_tests(
    *,
    test_case_bytes: bytes | None = None,
    test_case_filename: str | None = None,
    test_case_path: str | Path | None = None,
    test_data_bytes: bytes | None = None,
    test_data_filename: str | None = None,
    test_data_json: str | None = None,
    parallel: bool = False,
    environment: str = "dev",
    base_url: str | None = None,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
    framework: Framework | None = None,
) -> ExecuteResult:
    """
    在隔离 run 目录执行用例，生成 HTML 报告与摘要。

    隔离策略：独立 run_id 目录、独立数据文件、子进程 + 环境变量注入 Base URL。
    """
    if timeout_sec <= 0:
        raise ExecuteTestsError("timeout 必须为正整数秒")
    if timeout_sec > 3600:
        raise ExecuteTestsError("timeout 上限为 3600 秒")

    env_name = (environment or "dev").strip().lower()
    resolved_base = _resolve_base_url(env_name, base_url)

    run_id = _run_id()
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir = run_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    report_path = run_dir / "report.html"
    junit_path = run_dir / "junit.xml"
    log_path = run_dir / "execution.log"

    target, warnings = prepare_workspace(
        test_case_bytes=test_case_bytes,
        test_case_filename=test_case_filename,
        test_case_path=test_case_path,
        test_data_bytes=test_data_bytes,
        test_data_filename=test_data_filename,
        test_data_json=test_data_json,
        run_dir=run_dir,
    )

    fw: Framework = framework or detect_framework(target)
    data_file = run_dir / "data" / "test_data.json"

    child_env = os.environ.copy()
    child_env["API_AITEST_ENV"] = env_name
    child_env["API_AITEST_BASE_URL"] = resolved_base
    child_env["API_AITEST_DATA_FILE"] = str(data_file.resolve())
    child_env["API_AITEST_ARTIFACTS_DIR"] = str(artifacts_dir.resolve())
    child_env["PYTHONPATH"] = (
        str(ROOT_DIR) + os.pathsep + child_env.get("PYTHONPATH", "")
    ).rstrip(os.pathsep)
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"

    if fw == "pytest":
        cmd = _build_pytest_cmd(
            target,
            report_path=report_path,
            junit_path=junit_path,
            parallel=parallel,
            timeout_sec=timeout_sec,
        )
        from utils.scenario_dedupe import batch_ignore_path_for_target

        ignored = batch_ignore_path_for_target(target)
        if ignored is not None:
            warnings.append(
                f"场景去重：已忽略 {ignored.name}（与单场景 test_flow_*.py 重复）"
            )
        if parallel:
            try:
                import xdist  # noqa: F401
            except ImportError:
                warnings.append(
                    "未安装 pytest-xdist，已回退串行执行；请 pip install pytest-xdist"
                )
    else:
        cmd = _build_unittest_cmd(target)
        if parallel:
            warnings.append("unittest 模式不支持并行，已串行执行")

    started = time.perf_counter()
    timed_out = False
    exit_code = 1
    stdout = ""
    stderr = ""
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT_DIR),
            env=child_env,
            capture_output=True,
            timeout=timeout_sec,
            check=False,
        )
        exit_code = int(proc.returncode)
        stdout = _decode(proc.stdout or b"")
        stderr = _decode(proc.stderr or b"")
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = 124
        stdout = _decode(exc.stdout or b"")
        stderr = _decode(exc.stderr or b"") + f"\n[timeout] 超过 {timeout_sec}s 已终止\n"
        warnings.append(f"执行超时（{timeout_sec}s）")

    elapsed = time.perf_counter() - started
    log_text = (
        f"$ {' '.join(cmd)}\n"
        f"env={env_name} base_url={resolved_base} parallel={parallel} framework={fw}\n"
        f"exit_code={exit_code} timed_out={timed_out}\n\n"
        f"--- stdout ---\n{stdout}\n\n--- stderr ---\n{stderr}\n"
    )
    log_path.write_text(log_text, encoding="utf-8")

    summary = _parse_junit(junit_path)
    if summary.total == 0:
        parsed = _parse_pytest_stdout(stdout + "\n" + stderr)
        if parsed:
            summary = parsed
    if summary.duration_seconds <= 0:
        summary.duration_seconds = round(elapsed, 3)

    if not report_path.is_file():
        _simple_html_report(
            report_path,
            title=f"Test Report · {run_id}",
            summary=summary,
            log_text=log_text[-20000:],
            environment=env_name,
            framework=fw,
        )

    meta = {
        "run_id": run_id,
        "environment": env_name,
        "base_url": resolved_base,
        "framework": fw,
        "parallel": parallel,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "summary": asdict(summary),
        "created_at": _utc_now().isoformat(),
        "command": cmd,
    }
    (run_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return ExecuteResult(
        run_id=run_id,
        report_path=str(report_path.resolve()),
        report_file_name=report_path.name,
        summary=asdict(summary),
        execution_time=f"{elapsed:.3f}s",
        framework=fw,
        environment=env_name,
        parallel=parallel,
        exit_code=exit_code,
        log_path=str(log_path.resolve()),
        junit_path=str(junit_path.resolve()) if junit_path.is_file() else None,
        artifacts_dir=str(artifacts_dir.resolve()),
        timed_out=timed_out,
        stdout_tail=(stdout + stderr)[-4000:] or None,
        warnings=warnings or None,
    )


def list_executable_tests() -> list[dict[str, Any]]:
    """列出项目内可勾选执行的用例文件。"""
    roots = [
        ROOT_DIR / "generated" / "tests",
        ROOT_DIR / "tests",
    ]
    files: list[dict[str, Any]] = []
    for root in roots:
        if not root.is_dir():
            continue
        for p in sorted(root.glob("test_*.py")):
            if p.is_file():
                rel = p.relative_to(ROOT_DIR).as_posix()
                files.append(
                    {
                        "name": p.name,
                        "path": rel,
                        "size": p.stat().st_size,
                        "group": root.relative_to(ROOT_DIR).as_posix(),
                    }
                )
    return files

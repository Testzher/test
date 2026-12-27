"""Flow / 用例生成 / 测试执行 HTTP 服务：Web 操作页 + REST API。"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# 保证以 `uvicorn server.app:app` 启动时可导入 tools.*
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import RUNS_DIR  # noqa: E402
from tools.execute_tests import (  # noqa: E402
    DEFAULT_TIMEOUT_SEC,
    ExecuteTestsError,
    execute_tests,
    list_executable_tests,
)
from tools.generate_flow import DEFAULT_OUT_DIR, GenerateFlowError, generate_flow  # noqa: E402
from tools.generate_testcases import (  # noqa: E402
    DATA_DIR as CASES_DATA_DIR,
    TESTS_DIR,
    GenerateTestcasesError,
    generate_testcases,
    resolve_flow_path,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
FLOWS_DIR = DEFAULT_OUT_DIR.resolve()
ALLOWED_SUFFIXES = {
    ".json",
    ".yaml",
    ".yml",
    ".md",
    ".txt",
    ".openapi",
    ".postman_collection",
}

# docs/redoc 默认走国外 CDN，国内常白屏；改为本地静态资源
app = FastAPI(
    title="API Flow / Testcase / Execute",
    description="生成 Flow → 生成用例 → 执行测试并产出 HTML 报告",
    version="1.2.0",
    docs_url=None,
    redoc_url=None,
)


class GenerateFlowResponse(BaseModel):
    flow_file_path: str
    flow_file_name: str
    download_url: str
    project_name: str
    version: str
    created_at: str
    scenario_ids: list[str] = []
    scenario_count: int = 0
    api_format: str | None = None
    warnings: list[str] = []
    api_doc_filename: str | None = None
    chain_doc_filename: str | None = None


class GenerateTestcasesResponse(BaseModel):
    test_cases_path: str
    test_cases_count: int
    project_name: str
    version: str
    flow_file: str | None = None
    flow_file_name: str | None = None
    created_at: str | None = None
    generated_files: list[str] = Field(default_factory=list)
    happy_count: int = 0
    negative_count: int = 0
    boundary_count: int = 0
    prompt: str | None = None
    download_url: str | None = None
    catalog_md_path: str | None = None
    package_zip_path: str | None = None
    catalog_json_name: str | None = None
    catalog_md_name: str | None = None
    package_zip_name: str | None = None
    catalog_download_url: str | None = None
    md_download_url: str | None = None
    zip_download_url: str | None = None


class ExecuteSummary(BaseModel):
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    error: int = 0
    duration_seconds: float = 0.0


class ExecuteTestsResponse(BaseModel):
    report_path: str
    report_url: str
    summary: ExecuteSummary
    execution_time: str
    run_id: str
    framework: str
    environment: str
    parallel: bool
    exit_code: int
    timed_out: bool = False
    log_path: str | None = None
    log_url: str | None = None
    junit_path: str | None = None
    artifacts_dir: str | None = None
    warnings: list[str] = Field(default_factory=list)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/docs", include_in_schema=False)
def swagger_ui() -> HTMLResponse:
    """使用本地 Swagger UI，避免 jsDelivr 在国内加载失败导致白屏。"""
    return get_swagger_ui_html(
        openapi_url=app.openapi_url or "/openapi.json",
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/static/swagger-ui/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui/swagger-ui.css",
    )


@app.get("/redoc", include_in_schema=False)
def redoc_ui() -> HTMLResponse:
    return get_redoc_html(
        openapi_url=app.openapi_url or "/openapi.json",
        title=f"{app.title} - ReDoc",
        redoc_js_url="https://cdn.bootcdn.net/ajax/libs/redoc/2.1.3/redoc.standalone.min.js",
    )


async def _read_upload(file: UploadFile, field_name: str) -> tuple[str, str]:
    """读取上传文件为文本，返回 (filename, content)。"""
    if file is None or not file.filename:
        raise HTTPException(status_code=400, detail=f"{field_name} 必须上传文件")

    name = Path(file.filename).name
    suffix = Path(name).suffix.lower()
    if suffix and suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"{field_name} 不支持的文件类型: {suffix}，请上传 json/yaml/yml/md/txt",
        )

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail=f"{field_name} 文件内容为空")
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"{field_name} 文件过大（上限 20MB）")

    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            text = None
    else:
        raise HTTPException(status_code=400, detail=f"{field_name} 无法按文本解码，请使用 UTF-8")

    if not text.strip():
        raise HTTPException(status_code=400, detail=f"{field_name} 文件内容为空")
    return name, text


async def _read_upload_bytes(
    file: UploadFile,
    field_name: str,
    *,
    allowed_suffixes: set[str],
    max_mb: int = 30,
) -> tuple[str, bytes]:
    if file is None or not file.filename:
        raise HTTPException(status_code=400, detail=f"{field_name} 必须上传文件")
    name = Path(file.filename).name
    suffix = Path(name).suffix.lower()
    if suffix not in allowed_suffixes:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{field_name} 不支持的类型: {suffix or '(无后缀)'}，"
                f"允许: {', '.join(sorted(allowed_suffixes))}"
            ),
        )
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail=f"{field_name} 文件内容为空")
    if len(raw) > max_mb * 1024 * 1024:
        raise HTTPException(
            status_code=400, detail=f"{field_name} 文件过大（上限 {max_mb}MB）"
        )
    return name, raw


@app.post(
    "/api/generate-flow",
    response_model=GenerateFlowResponse,
    summary="根据上传的接口文档与链路文档生成 Flow",
)
async def api_generate_flow(
    api_doc: UploadFile = File(..., description="接口文档文件（OpenAPI/Postman/YAML/JSON/MD）"),
    chain_doc: UploadFile = File(..., description="链路/流程文档文件（Markdown/文本）"),
    prompt: str | None = Form(None, description="额外生成提示词"),
    project_name: str | None = Form(None, description="项目名称，用于命名 flow 文件"),
    version: str | None = Form(None, description="版本号"),
) -> GenerateFlowResponse:
    api_name, api_text = await _read_upload(api_doc, "api_doc")
    chain_name, chain_text = await _read_upload(chain_doc, "chain_doc")

    try:
        result = generate_flow(
            api_doc=api_text,
            chain_doc=chain_text,
            prompt=(prompt or None),
            project_name=(project_name or None),
            version=(version or None),
        )
    except GenerateFlowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"生成失败: {exc}") from exc

    result["api_doc_filename"] = api_name
    result["chain_doc_filename"] = chain_name
    fname = result["flow_file_name"]
    result["download_url"] = f"/api/download-flow/{quote(fname)}"
    return GenerateFlowResponse(**result)


@app.get(
    "/api/download-flow/{filename:path}",
    summary="下载已生成的 Flow 文件",
    response_class=FileResponse,
)
def download_flow(filename: str) -> FileResponse:
    """仅允许下载 generated/flows 目录下的 yaml/yml/json 文件。"""
    safe_name = Path(filename).name
    if not safe_name or ".." in filename:
        raise HTTPException(status_code=400, detail="非法文件名")

    suffix = Path(safe_name).suffix.lower()
    if suffix not in {".yaml", ".yml", ".json"}:
        raise HTTPException(status_code=400, detail="仅支持下载 yaml/yml/json Flow 文件")

    target = (FLOWS_DIR / safe_name).resolve()
    try:
        target.relative_to(FLOWS_DIR)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="非法文件路径") from exc

    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"文件不存在: {safe_name}")

    media = "application/x-yaml" if suffix in {".yaml", ".yml"} else "application/json"
    ascii_fallback = _ascii_filename(safe_name, suffix)
    content_disposition = (
        f'attachment; filename="{ascii_fallback}"; '
        f"filename*=UTF-8''{quote(safe_name)}"
    )
    return FileResponse(
        path=str(target),
        media_type=media,
        headers={"Content-Disposition": content_disposition},
    )


@app.get("/api/list-flows", summary="列出可用的 Flow 文件")
def list_flows() -> dict:
    FLOWS_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(
        [
            {
                "name": p.name,
                "path": str(p.resolve()),
                "size": p.stat().st_size,
            }
            for p in FLOWS_DIR.glob("*")
            if p.is_file() and p.suffix.lower() in {".yaml", ".yml", ".json"}
        ],
        key=lambda x: x["name"],
    )
    return {"flows": files, "count": len(files)}


@app.post(
    "/api/generate-testcases",
    response_model=GenerateTestcasesResponse,
    summary="基于 Flow 文件生成可执行测试用例",
)
async def api_generate_testcases(
    flow_file: str | None = Form(
        None, description="Flow 文件路径（相对 generated/flows 或项目内绝对/相对路径）"
    ),
    flow_upload: UploadFile | None = File(
        None, description="可选：直接上传 Flow YAML（优先于 flow_file）"
    ),
    prompt: str | None = Form(None, description="额外生成指令"),
    project_name: str | None = Form(None, description="项目名称"),
    version: str | None = Form(None, description="版本号"),
) -> GenerateTestcasesResponse:
    resolved_path: str | None = None

    if flow_upload is not None and flow_upload.filename:
        name, text = await _read_upload(flow_upload, "flow_upload")
        suffix = Path(name).suffix.lower()
        if suffix not in {".yaml", ".yml", ".json"}:
            raise HTTPException(status_code=400, detail="flow_upload 仅支持 yaml/yml/json")
        FLOWS_DIR.mkdir(parents=True, exist_ok=True)
        dest = FLOWS_DIR / Path(name).name
        dest.write_text(text, encoding="utf-8")
        resolved_path = str(dest)
    elif flow_file and flow_file.strip():
        resolved_path = flow_file.strip()
    else:
        raise HTTPException(status_code=400, detail="请提供 flow_file 路径或上传 flow_upload")

    try:
        resolve_flow_path(resolved_path)
        result = generate_testcases(
            resolved_path,
            prompt=(prompt or None),
            project_name=(project_name or None),
            version=(version or None),
        )
    except GenerateTestcasesError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"生成失败: {exc}") from exc

    catalog_name = result.get("catalog_json_name") or Path(result["test_cases_path"]).name
    md_name = result.get("catalog_md_name")
    zip_name = result.get("package_zip_name")
    result["download_url"] = f"/api/download-testcase/{quote(catalog_name)}"
    result["catalog_download_url"] = result["download_url"]
    if md_name:
        result["md_download_url"] = f"/api/download-testcase/{quote(md_name)}"
    if zip_name:
        result["zip_download_url"] = f"/api/download-testcase/{quote(zip_name)}"
    return GenerateTestcasesResponse(**result)


@app.get(
    "/api/download-testcase/{filename:path}",
    summary="下载已生成的测试用例文件",
    response_class=FileResponse,
)
def download_testcase(filename: str) -> FileResponse:
    """下载 pytest / 用例数据 JSON / 清单 MD / 产物 ZIP。"""
    safe_name = Path(filename).name
    if not safe_name or ".." in filename:
        raise HTTPException(status_code=400, detail="非法文件名")

    suffix = Path(safe_name).suffix.lower()
    tests_dir = TESTS_DIR.resolve()
    data_dir = CASES_DATA_DIR.resolve()

    candidates: list[Path] = []
    if suffix == ".py":
        candidates.append(tests_dir / safe_name)
    elif suffix == ".md" and safe_name.upper().startswith("TESTCASES_"):
        candidates.append(tests_dir / safe_name)
    elif suffix == ".zip" and safe_name.startswith("testcases_"):
        candidates.append(tests_dir / safe_name)
    elif suffix == ".json" and (
        safe_name.startswith("cases_") or safe_name.startswith("testcases_")
    ):
        candidates.append(data_dir / safe_name)
    else:
        raise HTTPException(
            status_code=400,
            detail="仅支持下载 .py / cases_*.json / testcases_*_catalog.json / TESTCASES_*.md / testcases_*.zip",
        )

    target = None
    for cand in candidates:
        resolved = cand.resolve()
        base = tests_dir if resolved.parent == tests_dir else data_dir
        try:
            resolved.relative_to(base)
        except ValueError:
            continue
        if resolved.is_file():
            target = resolved
            break

    if target is None:
        raise HTTPException(status_code=404, detail=f"文件不存在: {safe_name}")

    media_map = {
        ".py": "text/x-python",
        ".json": "application/json",
        ".md": "text/markdown; charset=utf-8",
        ".zip": "application/zip",
    }
    media = media_map.get(suffix, "application/octet-stream")
    ascii_fallback = _ascii_filename(safe_name, suffix)
    content_disposition = (
        f'attachment; filename="{ascii_fallback}"; '
        f"filename*=UTF-8''{quote(safe_name)}"
    )
    return FileResponse(
        path=str(target),
        media_type=media,
        headers={"Content-Disposition": content_disposition},
    )


def _parse_bool(value: str | bool | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on", "y"}


@app.get("/api/list-tests", summary="列出可执行的测试用例文件")
def api_list_tests() -> dict:
    files = list_executable_tests()
    return {"tests": files, "count": len(files)}


@app.post(
    "/api/execute-tests",
    response_model=ExecuteTestsResponse,
    summary="执行上传（或已有）测试用例并生成 HTML 报告",
)
async def api_execute_tests(
    test_case_file: UploadFile | None = File(
        None, description="测试用例文件（.py 或 .zip），与 test_case_path 二选一"
    ),
    test_case_path: str | None = Form(
        None, description="项目内已有用例路径，如 generated/tests/test_flow_p0.py"
    ),
    test_data: UploadFile | None = File(
        None, description="可选：额外测试数据文件（json/yaml）"
    ),
    test_data_json: str | None = Form(
        None, description="可选：额外测试数据 JSON 字符串（无文件时可用）"
    ),
    parallel: str | None = Form("false", description="是否并行执行，默认 false"),
    environment: str | None = Form("dev", description="测试环境：dev / staging / prod"),
    base_url: str | None = Form(None, description="可选：覆盖环境默认 Base URL"),
    timeout: int | None = Form(
        DEFAULT_TIMEOUT_SEC, description=f"整次执行超时秒数，默认 {DEFAULT_TIMEOUT_SEC}"
    ),
    framework: str | None = Form(
        None, description="可选强制框架：pytest / unittest（默认自动检测）"
    ),
) -> ExecuteTestsResponse:
    case_bytes: bytes | None = None
    case_name: str | None = None
    if test_case_file is not None and test_case_file.filename:
        case_name, case_bytes = await _read_upload_bytes(
            test_case_file,
            "test_case_file",
            allowed_suffixes={".py", ".zip"},
        )
    path_arg = (test_case_path or "").strip() or None
    if case_bytes is None and not path_arg:
        raise HTTPException(
            status_code=400,
            detail="请上传 test_case_file，或提供 test_case_path",
        )

    data_bytes: bytes | None = None
    data_name: str | None = None
    if test_data is not None and test_data.filename:
        data_name, data_bytes = await _read_upload_bytes(
            test_data,
            "test_data",
            allowed_suffixes={".json", ".yaml", ".yml", ".txt"},
            max_mb=10,
        )

    fw = (framework or "").strip().lower() or None
    if fw and fw not in {"pytest", "unittest"}:
        raise HTTPException(status_code=400, detail="framework 仅支持 pytest / unittest")

    try:
        result = execute_tests(
            test_case_bytes=case_bytes,
            test_case_filename=case_name,
            test_case_path=path_arg,
            test_data_bytes=data_bytes,
            test_data_filename=data_name,
            test_data_json=(test_data_json or None),
            parallel=_parse_bool(parallel, False),
            environment=(environment or "dev"),
            base_url=(base_url or None),
            timeout_sec=int(timeout or DEFAULT_TIMEOUT_SEC),
            framework=fw,  # type: ignore[arg-type]
        )
    except ExecuteTestsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"执行失败: {exc}") from exc

    report_url = f"/api/reports/{quote(result.run_id)}/report.html"
    log_url = f"/api/reports/{quote(result.run_id)}/execution.log"
    return ExecuteTestsResponse(
        report_path=result.report_path,
        report_url=report_url,
        summary=ExecuteSummary(**result.summary),
        execution_time=result.execution_time,
        run_id=result.run_id,
        framework=result.framework,
        environment=result.environment,
        parallel=result.parallel,
        exit_code=result.exit_code,
        timed_out=result.timed_out,
        log_path=result.log_path,
        log_url=log_url,
        junit_path=result.junit_path,
        artifacts_dir=result.artifacts_dir,
        warnings=result.warnings or [],
    )


@app.get(
    "/api/reports/{run_id}/{filename:path}",
    summary="查看或下载某次执行的报告 / 日志",
    response_class=FileResponse,
)
def download_report(run_id: str, filename: str) -> FileResponse:
    safe_run = Path(run_id).name
    safe_name = Path(filename).name
    if not safe_run or not safe_name or ".." in run_id or ".." in filename:
        raise HTTPException(status_code=400, detail="非法路径")

    runs_root = RUNS_DIR.resolve()
    runs_root.mkdir(parents=True, exist_ok=True)
    target = (runs_root / safe_run / safe_name).resolve()
    try:
        target.relative_to(runs_root)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="非法文件路径") from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"文件不存在: {safe_run}/{safe_name}")

    suffix = target.suffix.lower()
    media = {
        ".html": "text/html; charset=utf-8",
        ".log": "text/plain; charset=utf-8",
        ".xml": "application/xml",
        ".json": "application/json",
        ".txt": "text/plain; charset=utf-8",
    }.get(suffix, "application/octet-stream")
    if suffix == ".html":
        return FileResponse(path=str(target), media_type=media)
    ascii_fallback = _ascii_filename(safe_name, suffix)
    content_disposition = (
        f'attachment; filename="{ascii_fallback}"; '
        f"filename*=UTF-8''{quote(safe_name)}"
    )
    return FileResponse(
        path=str(target),
        media_type=media,
        headers={"Content-Disposition": content_disposition},
    )


def _ascii_filename(name: str, suffix: str) -> str:
    base = Path(name).stem
    ascii_base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip(".-_") or "file"
    return f"{ascii_base[:80]}{suffix}"


@app.get("/")
def index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Web 页面缺失")
    return FileResponse(index_path)


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

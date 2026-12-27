# src/api/main.py
"""功能测试用例生成器 - API 入口"""

import asyncio
import logging
import os
import re
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Query, Form, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from urllib.parse import quote

from src.agents.test_agent import SuperTestAgent
from src.execution.job_store import JobStore
from src.execution.pipeline import run_execution_job
from src.execution.run_registry import load_run_markdown, save_run
from src.utils.config import load_settings
from src.utils.document_processing import extract_requirement_sections
from src.utils.docx_vl_enrich import enrich_md_with_docx_vl
from src.utils.read_file import read_doc_file, read_md_file
from src.docx_to_requirement_template import DocxToRequirementConverter
from src.utils.artifact_layout import (
    functional_cases_generated_dir,
    functional_cases_tmp_dir,
    functional_cases_logs_dir,
)
from src.api.routers.test_case_extractor_router import router as test_case_extractor_router
from src.utils.stdio_utf8 import ensure_utf8_stdio

# Windows 默认控制台常为 GBK，生成流程中大量 print("⚠️...") 会触发编码异常
ensure_utf8_stdio()

logger = logging.getLogger(__name__)

# ── 项目根目录 ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# ── 执行任务状态（进程内）──
_JOB_STORE = JobStore()
_JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def _resolve_ui_aitest_root() -> Optional[Path]:
    """读取优先级：环境变量 UI_AITEST_ROOT > settings.ui_aitest.root；均未配置时返回 None。"""
    env_root = (os.getenv("UI_AITEST_ROOT") or "").strip()
    if env_root:
        return Path(env_root)
    cfg = (load_settings().get("ui_aitest") or {})
    root = str(cfg.get("root") or "").strip()
    if not root:
        return None
    return Path(root)


def _require_ui_aitest_root() -> Path:
    root = _resolve_ui_aitest_root()
    if root is None:
        raise HTTPException(
            status_code=400,
            detail="UI_AITEST_ROOT 未配置或路径无效，请设置环境变量或 settings.ui_aitest.root",
        )
    if not root.is_dir():
        raise HTTPException(
            status_code=400,
            detail="UI_AITEST_ROOT 未配置或路径无效，请设置环境变量或 settings.ui_aitest.root",
        )
    entry = root / "tests" / "test_ui_cases.py"
    if not entry.is_file():
        raise HTTPException(
            status_code=400,
            detail=f"UI_AITEST_ROOT 无效：未找到 {entry}",
        )
    return root


def _validate_job_id(job_id: str) -> str:
    if not job_id or not _JOB_ID_PATTERN.match(job_id):
        raise HTTPException(status_code=400, detail="非法的 job_id")
    return job_id


# ── FastAPI 应用 ──
app = FastAPI(
    title="功能测试用例生成器",
    description="基于 PRD 自动生成功能测试用例的智能服务",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    test_case_extractor_router,
    prefix="/api/v1/test-case-extractor",
    tags=["测试用例提取"],
)

# ── Web 上传页（普通用户）──
STATIC_WEB_DIR = PROJECT_ROOT / "static" / "web"
if STATIC_WEB_DIR.is_dir():
    app.mount("/static/web", StaticFiles(directory=str(STATIC_WEB_DIR)), name="web-static")


@app.get("/", include_in_schema=False)
async def web_upload_page():
    """普通用户上传页：上传需求文档 → 生成并下载用例。"""
    index_path = STATIC_WEB_DIR / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="上传页未找到，请确认 static/web/index.html 存在")
    return FileResponse(index_path)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 路由：生成功能测试用例
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@app.post(
    "/generate-test-cases/",
    summary="上传需求/PRD文档并生成测试用例",
    tags=["测试用例管理"],
)
async def generate_test_cases_api(
        file: UploadFile = File(...),
        category: str = Form(None),
        prd_path: str = Form(None),
        usecase_path: str = Form(None),
        use_knowledge_base: Optional[bool] = Form(False),
        output_format: Optional[str] = Query("markdown"),
):
    """
    测试智能体 - 上传需求/PRD 文档并生成测试用例

    Args:
        file: 需求或 PRD 文档（支持 .doc/.docx/.md/.txt）
        category: 产品类别（仅在显式开启知识库时用于检索）
        prd_path: 历史PRD知识库路径（默认不使用）
        usecase_path: 历史功能测试用例知识库路径（默认不使用）
        use_knowledge_base: 是否使用知识库（默认 false，仅基于上传文档生成）
        output_format: 输出格式（保留参数；当前固定返回 XMind）

    Returns:
        成功时返回 .xmind 附件流；失败返回 JSON 错误
    """
    from src.utils.read_file import generate_test_cases
    from src.utils.functional_case_generation_log import generation_session_log

    FUNCTIONAL_CASES_GENERATED_DIR = functional_cases_generated_dir(PROJECT_ROOT)
    FUNCTIONAL_CASES_TMP_DIR = functional_cases_tmp_dir(PROJECT_ROOT)
    FUNCTIONAL_CASES_LOGS_DIR = functional_cases_logs_dir(PROJECT_ROOT)

    os.makedirs(FUNCTIONAL_CASES_GENERATED_DIR, exist_ok=True)
    os.makedirs(FUNCTIONAL_CASES_TMP_DIR, exist_ok=True)
    os.makedirs(FUNCTIONAL_CASES_LOGS_DIR, exist_ok=True)

    # 默认关闭知识库；调用方可显式传 use_knowledge_base=true 临时开启（代码保留）
    if use_knowledge_base is None:
        kb_cfg = load_settings().get("knowledge_base", {}) or {}
        use_knowledge_base = bool(kb_cfg.get("enabled", False))
    use_knowledge_base = bool(use_knowledge_base)

    try:
        # 1. 保存上传文件到临时目录
        test_input_filename = os.path.join(FUNCTIONAL_CASES_TMP_DIR, file.filename)
        with open(test_input_filename, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # 2. 读取文档内容并转换为 Markdown
        md_content = None
        md_filename = None
        file_extension = os.path.splitext(file.filename)[1].lower()

        if file_extension in ['.doc', '.docx']:
            doc_content = read_doc_file(test_input_filename)
            if doc_content:
                md_content = extract_requirement_sections(doc_content)
                settings = load_settings()
                if settings.get('prd_docx', {}).get('extract_images_for_vl', False):
                    md_content = enrich_md_with_docx_vl(md_content, test_input_filename, settings)
        elif file_extension in ['.md', '.txt', '.markdown']:
            md_content = read_md_file(test_input_filename)
        else:
            raise HTTPException(status_code=400, detail=f"不支持的文件格式: {file_extension}")

        if not md_content:
            raise HTTPException(status_code=500, detail="文档内容读取失败或为空")

        # 3. 保存 Markdown 内容到文件
        md_filename = os.path.splitext(file.filename)[0] + '.md'
        md_filepath = os.path.join(FUNCTIONAL_CASES_TMP_DIR, md_filename)
        with open(md_filepath, 'w', encoding='utf-8') as f:
            f.write(md_content)

        # 4. 生成测试用例
        dest_filename = os.path.splitext(file.filename)[0] + '_test_cases.xmind'
        dest_file = os.path.join(FUNCTIONAL_CASES_GENERATED_DIR, dest_filename)

        agent = SuperTestAgent()
        try:
            generation_log_abs = os.path.join(
                FUNCTIONAL_CASES_LOGS_DIR,
                os.path.splitext(file.filename)[0] + '_generation.log'
            )
            meta = {
                "input_file": file.filename,
                "category": category,
                "prd_path": prd_path,
                "usecase_path": usecase_path,
                "use_knowledge_base": use_knowledge_base,
                "dest_file": dest_filename,
            }

            def _run_generate():
                with generation_session_log(generation_log_abs, metadata=meta):
                    return generate_test_cases(
                        agent, md_filepath, str(PROJECT_ROOT), dest_file,
                        category=category,
                        prd_path=prd_path,
                        usecase_path=usecase_path,
                        use_knowledge_base=use_knowledge_base,
                    )

            loop = asyncio.get_event_loop()
            with ThreadPoolExecutor() as executor:
                result = await loop.run_in_executor(executor, _run_generate)

            if isinstance(result, dict):
                out_path = result.get("dest_file") or dest_file
            else:
                out_path = dest_file
            if not out_path or not os.path.isfile(out_path):
                raise HTTPException(status_code=500, detail="用例已生成但未找到 XMind 文件")

            md_body = (result.get("test_cases") or "") if isinstance(result, dict) else ""
            run_id: Optional[str] = None
            try:
                run_id = save_run(
                    project_root=PROJECT_ROOT,
                    markdown=md_body,
                    xmind_path=str(out_path),
                    source_name=file.filename or "",
                )
            except Exception as exc:
                logger.exception("save_run 失败，仍返回 XMind: %s", exc)

            out_name = os.path.basename(out_path)
            encoded_filename = quote(out_name, safe='')
            content_disposition = f"attachment; filename*=UTF-8''{encoded_filename}"
            file_data = Path(out_path).read_bytes()
            if not file_data:
                raise HTTPException(status_code=500, detail="生成的 XMind 文件为空")

            headers = {
                "Content-Disposition": content_disposition,
                "Content-Type": "application/vnd.xmind.workbook",
                "Access-Control-Expose-Headers": "X-Run-Id, Content-Disposition",
            }
            if run_id:
                headers["X-Run-Id"] = run_id
            else:
                logger.warning("未生成 run_id，响应不含 X-Run-Id")

            return Response(
                content=file_data,
                media_type="application/vnd.xmind.workbook",
                headers=headers,
            )

        finally:
            agent.close()

    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"测试用例生成失败: {str(e)}")
        detail = str(e)
        status = 502 if "401" in detail or "Unauthorized" in detail else 400
        raise HTTPException(status_code=status, detail=detail)
    except Exception as e:
        logger.error(f"测试用例生成失败: {str(e)}")
        detail = str(e)
        status = 502 if "401" in detail or "Unauthorized" in detail else 500
        raise HTTPException(status_code=status, detail=f"测试用例生成失败: {detail}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 路由：执行功能用例（改写 → ui-aitest pytest）
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@app.post(
    "/execute-test-cases/",
    summary="按 run_id 启动用例执行任务",
    tags=["用例执行"],
)
async def execute_test_cases(
    run_id: str = Form(...),
    base_url: str = Form(""),
):
    """校验 run 产物与 UI_AITEST_ROOT，后台线程跑流水线，立即返回 job_id。"""
    try:
        md_path = load_run_markdown(PROJECT_ROOT, run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="非法的 run_id")
    if not md_path.is_file():
        raise HTTPException(status_code=404, detail="未找到本次生成产物，请先生成用例")

    ui_root = _require_ui_aitest_root()
    cfg = (load_settings().get("ui_aitest") or {})
    python_exe = str(cfg.get("python_exe") or "python")

    job_id = _JOB_STORE.create(run_id=run_id, base_url=base_url or "")

    def _worker() -> None:
        try:
            run_execution_job(
                store=_JOB_STORE,
                job_id=job_id,
                project_root=PROJECT_ROOT,
                ui_aitest_root=ui_root,
                python_exe=python_exe,
            )
        except Exception as exc:
            logger.exception("执行任务异常 job_id=%s", job_id)
            try:
                _JOB_STORE.update(job_id, status="failed", message=f"执行任务异常: {exc}")
            except KeyError:
                pass

    threading.Thread(target=_worker, name=f"exec-{job_id}", daemon=True).start()
    return {"job_id": job_id}


@app.get(
    "/execute-test-cases/{job_id}",
    summary="查询用例执行任务状态",
    tags=["用例执行"],
)
async def get_execute_job(job_id: str):
    _validate_job_id(job_id)
    try:
        job = _JOB_STORE.get(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="任务不存在")
    return job


@app.get(
    "/execute-reports/{job_id}/report.html",
    summary="获取用例执行 HTML 报告",
    tags=["用例执行"],
)
async def get_report(job_id: str):
    _validate_job_id(job_id)
    ui_root = _require_ui_aitest_root()
    report_path = (ui_root / "reports" / job_id / "report.html").resolve()
    reports_root = (ui_root / "reports").resolve()
    try:
        report_path.relative_to(reports_root)
    except ValueError:
        raise HTTPException(status_code=400, detail="非法的报告路径")
    if not report_path.is_file():
        raise HTTPException(status_code=404, detail="报告尚未生成或不存在")
    return FileResponse(report_path, media_type="text/html; charset=utf-8")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 路由：DOCX 转需求文档模板
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@app.post(
    "/convert-docx-to-requirement",
    summary="将DOCX文档转换为需求文档模板格式",
    tags=["文档转换"],
)
async def convert_docx_to_requirement_api(file: UploadFile = File(...)):
    """
    将DOCX格式的需求文档转换为标准的需求文档模板格式（Markdown）
    """
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix='.docx') as temp_file:
            shutil.copyfileobj(file.file, temp_file)
            temp_file_path = temp_file.name

        output_filename = os.path.splitext(file.filename)[0] + '_requirement_template.md'
        output_file_path = tempfile.mktemp(suffix='.md')

        converter = DocxToRequirementConverter()
        converter.convert(temp_file_path, output_file_path)

        with open(output_file_path, 'rb') as f:
            file_data = f.read()

        os.unlink(temp_file_path)
        os.unlink(output_file_path)

        encoded_filename = quote(output_filename, safe='')
        content_disposition = f"attachment; filename*=UTF-8''{encoded_filename}"

        return Response(
            content=file_data,
            media_type='text/markdown; charset=utf-8',
            headers={
                "Content-Disposition": content_disposition,
                "Content-Type": "text/markdown; charset=utf-8"
            }
        )

    except FileNotFoundError as e:
        logger.error(f"文件不存在: {str(e)}")
        raise HTTPException(status_code=400, detail=f"文件不存在: {str(e)}")
    except Exception as e:
        logger.error(f"文档转换失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"文档转换失败: {str(e)}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 路由：测试用例文件管理
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@app.get(
    "/test-cases/",
    summary="列出所有已生成的测试用例文件",
    tags=["测试用例管理"],
)
async def list_test_cases():
    """列出本地已生成的测试用例文件"""
    generated_dir = functional_cases_generated_dir(PROJECT_ROOT)
    test_files = []

    try:
        if generated_dir.is_dir():
            files = list(generated_dir.glob("*.xmind")) + list(generated_dir.glob("*.md"))
            for path in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True):
                stat = path.stat()
                test_files.append({
                    "filename": path.name,
                    "object_name": None,
                    "size": stat.st_size,
                    "last_modified": str(stat.st_mtime),
                    "url": f"/test-cases/{quote(path.name)}",
                    "local_path": str(path),
                })

        return JSONResponse(content={"test_files": test_files}, status_code=200)

    except Exception as e:
        logger.error(f"获取测试用例列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取测试用例列表失败: {str(e)}")


@app.get(
    "/test-cases/{filename}",
    summary="按文件名称获取已生成的测试用例",
    tags=["测试用例管理"],
)
async def get_test_case_file(filename: str):
    """获取本地已生成的测试用例文件"""
    # 防止路径穿越
    safe_name = os.path.basename(filename)
    file_path = functional_cases_generated_dir(PROJECT_ROOT) / safe_name

    if not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"文件不存在: {safe_name}")

    try:
        file_data = file_path.read_bytes()
        encoded_filename = quote(safe_name, safe='')
        content_disposition = f"attachment; filename*=UTF-8''{encoded_filename}"
        media = (
            "application/vnd.xmind.workbook"
            if safe_name.lower().endswith(".xmind")
            else "text/markdown; charset=utf-8"
        )

        return Response(
            content=file_data,
            media_type=media,
            headers={"Content-Disposition": content_disposition}
        )

    except Exception as e:
        logger.error(f"下载测试用例失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"下载测试用例失败: {str(e)}")

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 健康检查
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@app.get("/health", tags=["健康检查"])
async def health_check():
    return {"status": "ok", "service": "functional-case-generator"}

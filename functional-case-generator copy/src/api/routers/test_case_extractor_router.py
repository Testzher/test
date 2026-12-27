"""
测试用例提取路由模块
提供从 Markdown 文件中提取测试用例名称的 API 接口
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from src.agents.test_case_extractor_agent import TestCaseExtractorAgent
from src.utils.artifact_layout import functional_cases_extraction_dir
from src.utils.config import load_settings

logger = logging.getLogger(__name__)

# 创建路由
router = APIRouter(
    prefix="/api/v1/test-case-extractor",
    tags=["测试用例提取"]
)

# 初始化智能体
agent = TestCaseExtractorAgent()


# ========== 数据模型 ==========
class ExtractRequest(BaseModel):
    """提取请求模型"""
    md_file_path: str = Field(..., description="Markdown 文件路径", json_schema_extra={"example": "KAX/response-全部.md"})
    output_file_path: Optional[str] = Field(None, description="输出 CSV 文件路径（可选，默认与输入文件同目录）", json_schema_extra={"example": "KAX/test_cases_extracted.csv"})
    default_adopted: int = Field(1, description="默认 adopted 值（1 表示已采用，0 表示未采用）", ge=0, le=1)


class ExtractResponse(BaseModel):
    """提取响应模型"""
    success: bool = Field(..., description="是否成功")
    case_count: int = Field(..., description="提取的用例数量")
    output_file: Optional[str] = Field(None, description="输出文件路径")
    error: Optional[str] = Field(None, description="错误信息（如果失败）")
    message: str = Field(..., description="响应消息")


class ExtractOnlyResponse(BaseModel):
    """仅提取响应模型"""
    success: bool = Field(..., description="是否成功")
    case_count: int = Field(..., description="提取的用例数量")
    case_names: list = Field(default_factory=list, description="用例名称列表")
    error: Optional[str] = Field(None, description="错误信息（如果失败）")


# ========== 路由定义 ==========
@router.post(
    "/extract",
    response_model=ExtractResponse,
    summary="提取测试用例名称",
    description="""
    从 Markdown 文件中提取测试用例名称并保存为 CSV 文件
    
    **功能说明**：
    - 支持从 Markdown 文件中提取格式为 `##### 用例ID：用例名称[new]` 的用例
    - 自动识别并去除 `[new]` 或 `_[new]` 后缀
    - 将结果保存为 CSV 文件，格式：`case_id,adopted`
    - 默认 adopted 值为 1（已采用）
    
    **参数说明**：
    - **md_file_path**: Markdown 文件路径（相对于项目根目录）
    - **output_file_path**: 输出 CSV 文件路径（可选，默认与输入文件同目录）
    - **default_adopted**: 默认 adopted 值（0 或 1）
    """
)
async def extract_test_cases(request: ExtractRequest) -> ExtractResponse:
    """提取测试用例名称并保存为 CSV"""
    try:
        # 获取项目根目录
        project_root = Path(__file__).parent.parent.parent.parent
        md_file_path = project_root / request.md_file_path
        
        # 验证文件是否存在
        if not md_file_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"文件不存在: {request.md_file_path}"
            )
        
        # 处理输出文件路径
        output_file_path = None
        if request.output_file_path:
            output_file_path = str(project_root / request.output_file_path)
        else:
            # 默认与输入文件同目录
            output_file_path = str(md_file_path.parent / f"{md_file_path.stem}_extracted.csv")
        
        # 调用智能体提取
        result = agent.run(
            md_file_path=str(md_file_path),
            output_file_path=output_file_path,
            default_adopted=request.default_adopted
        )
        
        if result["success"]:
            # 返回相对路径
            relative_output = os.path.relpath(result["output_file"], project_root)
            return ExtractResponse(
                success=True,
                case_count=result["case_count"],
                output_file=relative_output,
                message=f"成功提取 {result['case_count']} 个用例名称"
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=result.get("error", "提取失败")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"提取测试用例时发生错误: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"提取测试用例时发生错误: {str(e)}"
        )


@router.post(
    "/extract-only",
    response_model=ExtractOnlyResponse,
    summary="仅提取用例名称（不保存文件）",
    description="""
    从 Markdown 文件中提取测试用例名称，但不保存文件
    
    **功能说明**：
    - 仅提取用例名称，返回 JSON 格式的结果
    - 不生成 CSV 文件
    - 适用于需要直接获取用例列表的场景
    """
)
async def extract_test_cases_only(
    md_file_path: str = Form(..., description="Markdown 文件路径")
) -> ExtractOnlyResponse:
    """仅提取用例名称，不保存文件"""
    try:
        # 获取项目根目录
        project_root = Path(__file__).parent.parent.parent.parent
        md_file_path_obj = project_root / md_file_path
        
        # 验证文件是否存在
        if not md_file_path_obj.exists():
            raise HTTPException(
                status_code=404,
                detail=f"文件不存在: {md_file_path}"
            )
        
        # 调用智能体提取
        result = agent.extract_only(str(md_file_path_obj))
        
        if result["success"]:
            return ExtractOnlyResponse(
                success=True,
                case_count=result["case_count"],
                case_names=result["case_names"]
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=result.get("error", "提取失败")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"提取测试用例时发生错误: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"提取测试用例时发生错误: {str(e)}"
        )


@router.post(
    "/upload-and-extract",
    response_model=ExtractResponse,
    summary="上传文件并提取用例名称",
    description="""
    上传 Markdown 文件并提取测试用例名称
    
    **功能说明**：
    - 支持上传 .md 文件
    - 自动提取用例名称并保存为 CSV
    - 返回下载链接
    """
)
async def upload_and_extract(
    file: UploadFile = File(..., description="Markdown 文件"),
    default_adopted: int = Form(1, description="默认 adopted 值")
) -> ExtractResponse:
    """上传文件并提取用例名称"""
    try:
        # 验证文件类型
        if not file.filename.endswith('.md'):
            raise HTTPException(
                status_code=400,
                detail="仅支持 .md 文件"
            )
        
        project_root = Path(__file__).parent.parent.parent.parent
        temp_dir = functional_cases_extraction_dir(project_root, load_settings())
        temp_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存上传的文件
        temp_md_path = temp_dir / file.filename
        with open(temp_md_path, 'wb') as f:
            content = await file.read()
            f.write(content)
        
        # 生成输出文件路径
        output_file_path = temp_dir / f"{temp_md_path.stem}_extracted.csv"
        
        # 调用智能体提取
        result = agent.run(
            md_file_path=str(temp_md_path),
            output_file_path=str(output_file_path),
            default_adopted=default_adopted
        )
        
        if result["success"]:
            # 返回相对路径
            relative_output = os.path.relpath(result["output_file"], project_root)
            return ExtractResponse(
                success=True,
                case_count=result["case_count"],
                output_file=relative_output,
                message=f"成功提取 {result['case_count']} 个用例名称"
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=result.get("error", "提取失败")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"上传并提取测试用例时发生错误: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"上传并提取测试用例时发生错误: {str(e)}"
        )


@router.get(
    "/download/{file_path:path}",
    summary="下载提取的 CSV 文件",
    description="下载指定路径的 CSV 文件"
)
async def download_csv(file_path: str):
    """下载 CSV 文件"""
    try:
        project_root = Path(__file__).parent.parent.parent.parent
        csv_file_path = project_root / file_path
        
        if not csv_file_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"文件不存在: {file_path}"
            )
        
        if not csv_file_path.suffix == '.csv':
            raise HTTPException(
                status_code=400,
                detail="仅支持下载 CSV 文件"
            )
        
        return FileResponse(
            path=str(csv_file_path),
            filename=csv_file_path.name,
            media_type='text/csv'
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载文件时发生错误: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"下载文件时发生错误: {str(e)}"
        )

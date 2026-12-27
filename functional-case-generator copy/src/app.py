"""功能测试用例生成器 - CLI 入口"""

import argparse
import os
from pathlib import Path

from src.agents.test_agent import SuperTestAgent
from src.utils.config import load_settings
from src.utils.document_processing import extract_requirement_sections
from src.utils.docx_vl_enrich import enrich_md_with_docx_vl
from src.utils.read_file import read_doc_file, generate_test_cases, resolve_versioned_output_path
from src.utils.stdio_utf8 import ensure_utf8_stdio

# Windows 默认控制台常为 GBK，避免 print 含 emoji 时生成中断
ensure_utf8_stdio()

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description="功能测试用例生成器")
    parser.add_argument(
        "input_file",
        nargs="?",
        default=None,
        help="需求/PRD 文档路径（.doc/.docx/.md/.txt）；--api 模式下可不传",
    )
    parser.add_argument("--output", "-o", help="输出文件路径（默认自动生成；启用 output_versioned 时自动追加时间戳不覆盖）")
    parser.add_argument("--category", help="产品类别（仅在 --use-kb 时用于知识库检索）")
    parser.add_argument("--prd-path", help="历史PRD知识库路径（默认不使用）")
    parser.add_argument("--usecase-path", help="历史功能测试用例知识库路径（默认不使用）")
    parser.add_argument("--use-kb", action="store_true", help="启用知识库检索（默认关闭，仅基于上传/本地文档生成）")
    parser.add_argument("--api", action="store_true", help="启动 API 服务（支持上传需求/PRD）")
    parser.add_argument("--port", type=int, default=8000, help="API 服务端口（默认 8000）")
    args = parser.parse_args()

    if args.api:
        start_api(args.port)
        return

    if not args.input_file:
        parser.error("非 --api 模式时必须提供 input_file")

    # 读取文档
    file_ext = os.path.splitext(args.input_file)[1].lower()
    if file_ext in ['.doc', '.docx']:
        doc_content = read_doc_file(args.input_file)
        if not doc_content:
            print("文档内容读取失败")
            return
        md_content = extract_requirement_sections(doc_content)
        settings = load_settings()
        if settings.get('prd_docx', {}).get('extract_images_for_vl', False):
            md_content = enrich_md_with_docx_vl(md_content, args.input_file, settings)
    elif file_ext in ['.md', '.txt', '.markdown']:
        with open(args.input_file, 'r', encoding='utf-8') as f:
            md_content = f.read()
    else:
        print(f"不支持的文件格式: {file_ext}")
        return

    if not md_content:
        print("文档内容为空")
        return

    # 保存中间 Markdown
    md_filepath = os.path.splitext(args.input_file)[0] + '.md'
    with open(md_filepath, 'w', encoding='utf-8') as f:
        f.write(md_content)

    # 生成输出路径（默认追加时间戳，不覆盖历史用例）
    gen_cfg = load_settings().get("test_case_generation", {})
    if args.output:
        dest_file = args.output
    else:
        dest_file = os.path.splitext(args.input_file)[0] + '_test_cases.xmind'
    if gen_cfg.get("output_versioned", True):
        dest_file = resolve_versioned_output_path(dest_file)
        print(f"📝 输出路径：{dest_file}（不覆盖历史文件）")

    # 生成测试用例
    agent = SuperTestAgent()
    try:
        result = generate_test_cases(
            agent, md_filepath, str(PROJECT_ROOT), dest_file,
            category=args.category,
            prd_path=args.prd_path,
            usecase_path=args.usecase_path,
            use_knowledge_base=bool(args.use_kb),
        )
        out = result.get("dest_file", dest_file) if isinstance(result, dict) else dest_file
        print(f"\n测试用例已生成: {out}")
    finally:
        agent.close()


def start_api(port: int = 8000):
    """启动 API 服务"""
    import uvicorn

    ensure_utf8_stdio()
    reload = os.getenv("API_RELOAD", "").lower() in ("1", "true", "yes")
    uvicorn.run("src.api.main:app", host="0.0.0.0", port=port, reload=reload)


if __name__ == "__main__":
    main()

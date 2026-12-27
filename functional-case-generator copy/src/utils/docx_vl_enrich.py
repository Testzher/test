"""
DOCX 内嵌图片多模态摘要，并按原文锚点尽量插回 Markdown 上下文。
"""

from __future__ import annotations

import hashlib
import logging
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.utils.config import load_settings, resolve_config_value
from src.utils.llm_adapter import LLMAdapter, resolve_thinking_payload

logger = logging.getLogger(__name__)

_DEFAULT_VL_PROMPT = """下面是产品需求文档中的一张嵌入图片（可能是界面截图或示意图）。
请用中文列出图中可见、与产品功能相关的要点，尽量逐条写出，例如：
- 界面标题、按钮、提示文案
- 上传/表单的格式、大小、字数、文件名等限制
- 校验规则或注意事项

不要臆测图中看不清的内容。若几乎没有可读文字或无明显需求信息，请只回复：（本图无可用需求文字）"""


def _mime_for_media_name(name: str) -> Optional[str]:
    n = name.lower()
    if n.endswith(".png"):
        return "image/png"
    if n.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if n.endswith(".gif"):
        return "image/gif"
    if n.endswith(".webp"):
        return "image/webp"
    if n.endswith(".bmp"):
        return "image/bmp"
    return None


def _natural_media_sort_key(path: str) -> Tuple[int, str]:
    stem = Path(path).stem.lower()
    m = re.search(r"(\d+)$", stem)
    if m:
        return int(m.group(1)), stem
    return 10**9, stem


def extract_embedded_images_from_docx(
    docx_path: str,
    *,
    min_bytes: int = 2500,
    max_bytes: int = 6_000_000,
    max_count: int = 24,
) -> List[Tuple[str, bytes]]:
    """
    从 docx（OOXML zip）的 word/media 下读取常见位图，按体积过滤并去重。
    返回 (media_name, 原始字节)。
    """
    path = Path(docx_path)
    if not path.is_file() or path.suffix.lower() != ".docx":
        return []

    out: List[Tuple[str, bytes]] = []
    seen_hash: set[str] = set()

    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = sorted(
                (n for n in zf.namelist() if n.startswith("word/media/") and _mime_for_media_name(n)),
                key=_natural_media_sort_key,
            )
            for name in names:
                if len(out) >= max_count:
                    break
                try:
                    data = zf.read(name)
                except Exception as e:
                    logger.warning("读取 docx 内图片失败 %s: %s", name, e)
                    continue
                if len(data) < min_bytes:
                    continue
                if len(data) > max_bytes:
                    logger.info("跳过过大嵌入图 %s (%d bytes)", name, len(data))
                    continue
                h = hashlib.sha256(data).hexdigest()
                if h in seen_hash:
                    continue
                seen_hash.add(h)
                out.append((Path(name).name, data))
    except zipfile.BadZipFile:
        logger.warning("非合法 docx(zip): %s", docx_path)
        return []

    return out


def _extract_docx_image_anchors(docx_path: str) -> List[Tuple[str, str]]:
    """
    提取文档中图片的出现顺序和锚点文本（优先图片所在段落，否则最近上文段落）。
    返回 (media_name, anchor_text) 的有序列表。
    """
    try:
        from docx import Document
        from docx.oxml.ns import qn
    except Exception:
        return []

    try:
        doc = Document(docx_path)
        anchors: List[Tuple[str, str]] = []
        prev_text = ""
        for para in doc.paragraphs:
            text = (para.text or "").strip()
            media_names: List[str] = []
            for run in para.runs:
                try:
                    blips = run._element.xpath(".//a:blip")
                except Exception:
                    blips = []
                for blip in blips:
                    rid = blip.get(qn("r:embed"))
                    if not rid:
                        continue
                    part = doc.part.related_parts.get(rid)
                    if not part:
                        continue
                    media_names.append(Path(str(part.partname)).name)
            if media_names:
                anchor = text or prev_text
                for media in media_names:
                    anchors.append((media, anchor))
            if text:
                prev_text = text
        return anchors
    except Exception as e:
        logger.warning("提取 docx 图片锚点失败: %s", e)
        return []


def _build_vl_adapter(settings: Dict[str, Any], prd_cfg: Dict[str, Any]) -> Optional[LLMAdapter]:
    llm_cfg = settings.get("qwen", {}) or {}
    api_key = resolve_config_value(llm_cfg.get("api_key_env"), llm_cfg.get("api_key"))
    base_url = resolve_config_value(llm_cfg.get("base_url_env"), llm_cfg.get("base_url"))
    model = resolve_config_value(prd_cfg.get("vl_model_env"), prd_cfg.get("vl_model"))
    if not model:
        model = resolve_config_value(llm_cfg.get("model_env"), llm_cfg.get("model"))

    fmt = settings.get("format", {}) or {}
    max_tokens = int(prd_cfg.get("vl_max_tokens", llm_cfg.get("max_tokens", fmt.get("max_tokens", 4096))))
    temperature = float(prd_cfg.get("vl_temperature", llm_cfg.get("temperature", 0.2)))
    timeout = float(prd_cfg.get("vl_timeout", llm_cfg.get("timeout", fmt.get("timeout", 600.0))))
    max_retries = int(prd_cfg.get("vl_max_retries", llm_cfg.get("max_retries", 3)))
    retry_delay = float(prd_cfg.get("vl_retry_delay", llm_cfg.get("retry_delay", 2.0)))

    if not api_key or not base_url or not model:
        logger.warning("prd_docx VL: 缺少 api_key/base_url/model，跳过图片解析")
        return None
    if "chat/completions" not in (base_url or ""):
        logger.warning("prd_docx VL: base_url 非 chat/completions，跳过多模态调用: %s", base_url)
        return None
    thinking = resolve_thinking_payload(llm_cfg, fmt)
    try:
        return LLMAdapter(
            api_key=api_key,
            base_url=base_url,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            max_retries=max_retries,
            retry_delay=retry_delay,
            thinking=thinking,
        )
    except Exception as e:
        logger.warning("prd_docx VL: 初始化适配器失败: %s", e)
        return None


def _insert_after_anchor(md: str, anchor: str, block: str, search_start: int = 0) -> Tuple[str, int, bool]:
    anchor = (anchor or "").strip()
    if len(anchor) < 4:
        return md, search_start, False
    pos = md.find(anchor, search_start)
    if pos < 0:
        pos = md.find(anchor)
    if pos < 0:
        return md, search_start, False
    line_end = md.find("\n", pos)
    if line_end < 0:
        line_end = len(md)
    insert_at = line_end + (1 if line_end < len(md) else 0)
    injected = "\n" + block.rstrip() + "\n"
    new_md = md[:insert_at] + injected + md[insert_at:]
    return new_md, insert_at + len(injected), True


def enrich_md_with_docx_vl(md_content: str, docx_path: str, settings: Optional[Dict[str, Any]] = None) -> str:
    """
    为 docx 生成图片摘要，并尽量按原始锚点插回 md_content。
    匹配失败的摘要回退到文末附录。
    """
    if settings is None:
        settings = load_settings()
    prd_cfg: Dict[str, Any] = settings.get("prd_docx") or {}
    if not prd_cfg.get("extract_images_for_vl"):
        return md_content
    if not docx_path.lower().endswith(".docx"):
        return md_content

    images = extract_embedded_images_from_docx(
        docx_path,
        min_bytes=int(prd_cfg.get("min_image_bytes", 2500)),
        max_bytes=int(prd_cfg.get("max_image_bytes", 6_000_000)),
        max_count=int(prd_cfg.get("max_images", 24)),
    )
    if not images:
        return md_content

    anchor_list = _extract_docx_image_anchors(docx_path)
    anchor_by_media: Dict[str, str] = {}
    media_order: List[str] = []
    for media, anchor in anchor_list:
        if media not in anchor_by_media:
            anchor_by_media[media] = anchor
        if media not in media_order:
            media_order.append(media)

    image_map = {name: raw for name, raw in images}
    ordered_names = [m for m in media_order if m in image_map]
    ordered_names.extend([m for m, _ in images if m not in set(ordered_names)])
    ordered_images = [(m, image_map[m]) for m in ordered_names]

    adapter = _build_vl_adapter(settings, prd_cfg)
    if adapter is None:
        return md_content

    prompt = prd_cfg.get("vl_prompt") or _DEFAULT_VL_PROMPT

    blocks: List[Tuple[str, str]] = []
    for idx, (media_name, raw) in enumerate(ordered_images, start=1):
        mime = _mime_for_media_name(media_name)
        if not mime:
            continue
        try:
            user_text = f"{prompt}\n\n（文档内资源：{media_name}）"
            summary = adapter.chat_with_images(user_text, [(raw, mime)], system_prompt="")
        except Exception as e:
            logger.warning("prd_docx VL: 第 %d 张图解析失败 (%s): %s", idx, media_name, e)
            continue
        if not summary.strip():
            continue
        if "无可用需求文字" in summary and len(summary) < 80:
            continue
        block = f"### 嵌入图 {idx}（{media_name}）\n{summary.strip()}"
        blocks.append((media_name, block))

    if not blocks:
        return md_content

    enriched = md_content.rstrip()
    cursor = 0
    unresolved: List[str] = []
    inserted_media: set[str] = set()
    for media_name, block in blocks:
        if media_name in inserted_media:
            continue
        anchor = anchor_by_media.get(media_name, "")
        enriched, cursor, ok = _insert_after_anchor(enriched, anchor, block, cursor)
        if ok:
            inserted_media.add(media_name)
        else:
            unresolved.append(block)

    if unresolved:
        appendix = (
            "\n\n---\n\n## 【文档内嵌图片识别摘要（未定位到原文锚点）】\n\n"
            + "\n\n".join(unresolved)
        )
        enriched += appendix

    logger.info(
        "prd_docx VL: 图片摘要完成，共 %d 条，按锚点插入 %d 条，回退附录 %d 条",
        len(blocks),
        len(blocks) - len(unresolved),
        len(unresolved),
    )
    return enriched


__all__ = [
    "extract_embedded_images_from_docx",
    "enrich_md_with_docx_vl",
]

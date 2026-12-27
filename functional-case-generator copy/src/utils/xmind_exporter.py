"""将功能用例 Markdown 导出为 XMind Zen（.xmind）格式。"""

from __future__ import annotations

import json
import re
import uuid
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

_CASE_ID_RE = re.compile(
    r"^#{4,6}\s*(?:用例ID|用例编号)\s*[：:]\s*(.+)$",
    re.IGNORECASE,
)
_FIELD_RE = re.compile(
    r"^#{4,6}\s*(用例ID|用例编号|功能点|优先级|用例依赖|前置条件|操作步骤|预期结果)\s*[：:]?\s*(.*)$",
    re.IGNORECASE,
)
_CASE_ID_VALUE_RE = re.compile(
    r"(?:用例ID|用例编号)\s*[：:]\s*([^\n]+)",
    re.IGNORECASE,
)
_MULTILINE_FIELDS = {"操作步骤", "预期结果"}


def _new_id() -> str:
    return uuid.uuid4().hex[:26]


def count_case_ids(text: str) -> int:
    return len(_CASE_ID_VALUE_RE.findall(text or ""))


def _parse_case_block(block: str) -> Optional[Dict[str, Any]]:
    lines = [ln.rstrip() for ln in (block or "").replace("\r\n", "\n").split("\n")]
    case_title: Optional[str] = None
    fields: List[Dict[str, Any]] = []
    current_field: Optional[str] = None
    current_value_lines: List[str] = []
    current_children: List[str] = []

    def flush_field() -> None:
        nonlocal current_field, current_value_lines, current_children
        if not current_field:
            return
        node: Dict[str, Any] = {"title": current_field, "children": []}
        inline = " ".join(s.strip() for s in current_value_lines if s.strip()).strip()
        if current_field in _MULTILINE_FIELDS:
            if current_children:
                node["children"] = [{"title": c, "children": []} for c in current_children]
            elif inline:
                node["title"] = f"{current_field}：{inline}"
        else:
            if inline:
                node["title"] = f"{current_field}：{inline}"
            elif current_children:
                node["children"] = [{"title": c, "children": []} for c in current_children]
        fields.append(node)
        current_field = None
        current_value_lines = []
        current_children = []

    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue

        id_m = _CASE_ID_RE.match(stripped)
        if id_m:
            flush_field()
            case_title = id_m.group(1).strip()
            fields.append({"title": f"用例ID：{case_title}", "children": []})
            continue

        field_m = _FIELD_RE.match(stripped)
        if field_m:
            flush_field()
            name = field_m.group(1).strip()
            rest = (field_m.group(2) or "").strip()
            if name in ("用例ID", "用例编号"):
                case_title = rest or case_title
                fields.append({"title": f"用例ID：{case_title or rest}", "children": []})
                current_field = None
                continue
            current_field = name
            current_value_lines = [rest] if rest else []
            current_children = []
            continue

        if re.match(r"^#{1,3}\s+", stripped) and not stripped.startswith("####"):
            if stripped.startswith("### "):
                case_title = stripped[4:].strip() or case_title
            continue

        if current_field in _MULTILINE_FIELDS:
            current_children.append(stripped)
        elif current_field:
            current_value_lines.append(stripped)

    flush_field()
    if not case_title and not fields:
        return None
    return {
        "title": case_title or "未命名用例",
        "children": fields,
    }


def _split_case_chunks(body: str) -> List[str]:
    chunks: List[str] = []
    cur: List[str] = []
    started = False
    for ln in body.split("\n"):
        if _CASE_ID_RE.match(ln.strip()):
            if started and cur:
                chunks.append("\n".join(cur).strip())
            cur = [ln]
            started = True
        else:
            cur.append(ln)
    if started and cur:
        chunks.append("\n".join(cur).strip())
    elif not started and body.strip():
        chunks = [body]
    return chunks


def markdown_to_topic_tree(md_text: str, root_title: str = "功能测试用例") -> Dict[str, Any]:
    """将功能用例 Markdown 解析为导图树，支持 章节→字段/测试点→用例。"""
    text = (md_text or "").replace("\r\n", "\n").strip()
    root: Dict[str, Any] = {"title": root_title or "功能测试用例", "children": []}
    if not text:
        return root

    lines = text.split("\n")
    modules: List[Dict[str, Any]] = []
    current_module: Optional[Dict[str, Any]] = None
    current_l2: Optional[Dict[str, Any]] = None
    current_l3: Optional[Dict[str, Any]] = None
    buffer: List[str] = []

    def _ensure_module(title: str) -> Dict[str, Any]:
        nonlocal current_module, current_l2, current_l3
        node = {"title": title, "children": []}
        modules.append(node)
        current_module = node
        current_l2 = None
        current_l3 = None
        return node

    def _case_parent() -> Optional[Dict[str, Any]]:
        if current_l3 is not None:
            return current_l3
        if current_l2 is not None:
            return current_l2
        return current_module

    def flush_buffer() -> None:
        nonlocal buffer
        parent = _case_parent()
        body = "\n".join(buffer).strip()
        buffer = []
        if not parent or not body:
            return
        for chunk in _split_case_chunks(body):
            case = _parse_case_block(chunk)
            if case:
                parent["children"].append(case)

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# ") and not stripped.startswith("## "):
            continue

        if stripped.startswith("## ") and not stripped.startswith("### "):
            flush_buffer()
            _ensure_module(stripped[3:].strip())
            continue

        if stripped.startswith("### ") and not stripped.startswith("#### "):
            flush_buffer()
            if current_module is None:
                _ensure_module("未归类用例")
            node = {"title": stripped[4:].strip(), "children": []}
            assert current_module is not None
            current_module["children"].append(node)
            current_l2 = node
            current_l3 = None
            continue

        if stripped.startswith("#### ") and not stripped.startswith("##### "):
            title = stripped[5:].strip()
            # #### 用例ID：… 视为用例块开始，不作为测试点节点
            if _CASE_ID_RE.match(stripped) or re.match(
                r"^用例ID|用例编号", title, re.I
            ):
                buffer.append(line)
                continue
            flush_buffer()
            if current_module is None:
                _ensure_module("未归类用例")
            node = {"title": title, "children": []}
            if current_l2 is not None:
                current_l2["children"].append(node)
            else:
                assert current_module is not None
                current_module["children"].append(node)
            current_l3 = node
            continue

        buffer.append(line)

    flush_buffer()

    # 去掉空模块
    modules = [m for m in modules if m.get("children")]

    if not modules:
        orphan = {"title": "用例", "children": []}
        current_module = orphan
        current_l2 = current_l3 = None
        buffer = [
            ln
            for ln in lines
            if not (ln.strip().startswith("# ") and not ln.strip().startswith("## "))
        ]
        flush_buffer()
        if orphan["children"]:
            modules.append(orphan)

    root["children"] = modules
    return root


def _topic_node(title: str, children: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    node: Dict[str, Any] = {
        "id": _new_id(),
        "class": "topic",
        "title": title,
    }
    kids = children or []
    if kids:
        node["children"] = {
            "attached": [_topic_node(c["title"], c.get("children") or []) for c in kids]
        }
    return node


def tree_to_content_json(tree: Dict[str, Any]) -> List[Dict[str, Any]]:
    root = _topic_node(tree.get("title") or "功能测试用例", tree.get("children") or [])
    root["structureClass"] = "org.xmind.ui.map.unbalanced"
    sheet = {
        "id": _new_id(),
        "revisionId": _new_id(),
        "class": "sheet",
        "title": "Sheet 1",
        "rootTopic": root,
    }
    return [sheet]


def write_xmind_bytes(md_text: str, root_title: str = "功能测试用例") -> bytes:
    """将 Markdown 用例写成 XMind Zen 字节流；无用例时抛 ValueError。"""
    if count_case_ids(md_text) <= 0:
        raise ValueError("生成结果为空，未产生任何用例")

    tree = markdown_to_topic_tree(md_text, root_title=root_title)
    if not tree.get("children"):
        raise ValueError("生成结果为空，未能构建导图结构")

    content = tree_to_content_json(tree)
    metadata = {
        "creator": {
            "name": "functional-case-generator",
            "version": "1.0.0",
        }
    }
    manifest = {
        "file-entries": {
            "content.json": {},
            "metadata.json": {},
        }
    }

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.json", json.dumps(content, ensure_ascii=False))
        zf.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False))
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
    return buf.getvalue()


def write_xmind_file(md_text: str, dest_path: str, root_title: str = "功能测试用例") -> str:
    """写出 .xmind 文件并返回路径。"""
    data = write_xmind_bytes(md_text, root_title=root_title)
    path = dest_path
    if not path.lower().endswith(".xmind"):
        path = f"{path}.xmind"
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(data)
    return path

"""解析 OpenAPI / Postman / YAML / JSON 接口文档，产出统一端点目录。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Endpoint:
    method: str
    path: str
    summary: str = ""
    description: str = ""
    auth: bool = False
    path_params: list[str] = field(default_factory=list)
    query_params: list[str] = field(default_factory=list)
    body_fields: list[str] = field(default_factory=list)
    required_body: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ApiCatalog:
    title: str
    version: str
    endpoints: list[Endpoint]
    source_format: str

    def index(self) -> dict[tuple[str, str], Endpoint]:
        return {(e.method.upper(), _norm_path(e.path)): e for e in self.endpoints}

    def find(self, method: str, path: str) -> Endpoint | None:
        idx = self.index()
        raw = _norm_path(path.split("?", 1)[0])
        # 短路径优先补全为前台 /api/v1，避免被 manage-api 模板误吸
        candidates = [raw]
        if not raw.startswith("/api/") and not raw.startswith("/manage-api/"):
            candidates.insert(0, _norm_path("/api/v1" + (raw if raw.startswith("/") else "/" + raw)))

        for cand in candidates:
            key = (method.upper(), cand)
            if key in idx:
                return idx[key]

        matches: list[Endpoint] = []
        for cand in candidates:
            for (m, p), ep in idx.items():
                if m != method.upper():
                    continue
                if not _fuzzy_path_compatible(p, cand):
                    continue
                matches.append(ep)
        if not matches:
            return None
        # 同分时优先前台 /api/v1，再精确段数
        matches.sort(
            key=lambda e: (
                0 if e.path.startswith("/api/") else 1,
                abs(len(_path_segments(e.path)) - len(_path_segments(candidates[0]))),
                len(e.path),
            )
        )
        return matches[0]


def _norm_path(path: str) -> str:
    p = (path or "").strip()
    if not p:
        return "/"
    if not p.startswith("/"):
        p = "/" + p
    # 去掉 query
    p = p.split("?", 1)[0]
    return re.sub(r"/+", "/", p.rstrip("/") or "/")


def _path_segments(path: str) -> list[str]:
    return [x for x in _norm_path(path).split("/") if x]


def _norm_seg(seg: str) -> str:
    if seg.startswith("{") and seg.endswith("}"):
        return "{}"
    if seg.startswith(":"):
        return "{}"
    return seg


def _path_template_equal(a: str, b: str) -> bool:
    pa, pb = _path_segments(a), _path_segments(b)
    # 禁止「单段短路径」对齐到「以 {id} 结尾的长路径」——会把 /index-infos 吸到 /carousels/{id}
    if abs(len(pa) - len(pb)) > 2:
        return False
    if len(pa) != len(pb):
        if len(pa) < len(pb):
            pb = pb[-len(pa) :]
        else:
            pa = pa[-len(pb) :]
    if len(pa) != len(pb) or not pa:
        return False
    # 后缀匹配时至少要有一个非模板字面量相同，避免任意单段命中 {id}
    literal_hit = False
    for x, y in zip(pa, pb):
        nx, ny = _norm_seg(x), _norm_seg(y)
        if nx == "{}" or ny == "{}":
            continue
        if nx != ny:
            return False
        literal_hit = True
    return literal_hit


def _fuzzy_path_compatible(catalog_path: str, query_path: str) -> bool:
    """模糊匹配：允许前缀差异，但字面量段必须对齐，且不得仅靠 {param} 吞掉无关短路径。"""
    cp, qp = _norm_path(catalog_path), _norm_path(query_path)
    if cp == qp:
        return True
    # endswith 仅当右侧是完整后缀且含字面量
    if cp.endswith(qp) and len(_path_segments(qp)) >= 2:
        return True
    if qp.endswith(cp) and len(_path_segments(cp)) >= 2:
        return True
    if _path_template_equal(cp, qp):
        return True
    ck, qk = _path_key(cp), _path_key(qp)
    if ck.endswith(qk) or qk.endswith(ck):
        # 同样要求至少 2 段，避免 /shop-cart vs /.../carousels/{}
        if min(len(_path_segments(ck)), len(_path_segments(qk))) >= 2:
            return _path_template_equal(cp, qp) or any(
                _norm_seg(a) == _norm_seg(b) and _norm_seg(a) != "{}"
                for a, b in zip(_path_segments(cp)[-2:], _path_segments(qp)[-2:])
            )
    return False


def _path_key(path: str) -> str:
    """将 path 参数统一成 {}，便于索引模糊匹配。"""
    p = _norm_path(path)
    return re.sub(r"\{[^}]+\}", "{}", p)


def load_raw(content_or_path: str, base_dirs: list[Path] | None = None) -> tuple[Any, str]:
    """返回 (parsed_obj_or_text, format_hint)。"""
    text = _resolve_text(content_or_path, base_dirs)
    stripped = text.strip()
    if not stripped:
        raise ValueError("接口文档内容为空")

    # JSON
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            return json.loads(stripped), "json"
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON 解析失败: {exc}") from exc

    # YAML / OpenAPI YAML
    try:
        data = yaml.safe_load(stripped)
        if isinstance(data, (dict, list)):
            return data, "yaml"
    except yaml.YAMLError:
        pass

    return stripped, "text"


def _resolve_text(content_or_path: str, base_dirs: list[Path] | None = None) -> str:
    raw = (content_or_path or "").strip()
    if not raw:
        return ""

    # 多行内容直接当正文
    if "\n" in raw or len(raw) > 260:
        return raw

    candidates: list[Path] = [Path(raw)]
    if base_dirs:
        for base in base_dirs:
            candidates.append(base / raw)
            candidates.append((base / raw).resolve())

    for path in candidates:
        try:
            if path.is_file():
                return path.read_text(encoding="utf-8")
        except OSError:
            continue
    return raw


def parse_api_doc(content_or_path: str, base_dirs: list[Path] | None = None) -> ApiCatalog:
    data, fmt = load_raw(content_or_path, base_dirs)

    if isinstance(data, dict):
        if data.get("openapi") or data.get("swagger"):
            return _parse_openapi(data)
        if data.get("info", {}).get("schema") == "https://schema.getpostman.com/json/collection/v2.1.0/collection.json" or (
            "item" in data and "info" in data and "paths" not in data
        ):
            return _parse_postman(data)
        if "paths" in data:
            return _parse_openapi(data)
        if "item" in data:
            return _parse_postman(data)

    if isinstance(data, str):
        raise ValueError(
            "无法识别接口文档格式，请提供 OpenAPI(JSON/YAML) 或 Postman Collection(JSON)"
        )

    raise ValueError(f"不支持的接口文档结构（检测到格式: {fmt}）")


def _parse_openapi(doc: dict[str, Any]) -> ApiCatalog:
    info = doc.get("info") or {}
    schemas = (doc.get("components") or {}).get("schemas") or {}
    endpoints: list[Endpoint] = []

    for path, methods in (doc.get("paths") or {}).items():
        if not isinstance(methods, dict):
            continue
        for method, op in methods.items():
            if method.lower() not in {"get", "post", "put", "delete", "patch"}:
                continue
            if not isinstance(op, dict):
                continue
            params = list(op.get("parameters") or [])
            path_params = [p["name"] for p in params if isinstance(p, dict) and p.get("in") == "path"]
            query_params = [p["name"] for p in params if isinstance(p, dict) and p.get("in") == "query"]
            # path 模板中的 {var}
            path_params = list(dict.fromkeys(path_params + re.findall(r"\{(\w+)\}", path)))

            auth = False
            for p in params:
                if isinstance(p, dict) and p.get("in") == "header" and str(p.get("name", "")).lower() == "token":
                    # OpenAPI 里 token 常标为 optional，结合 description / 标签判断
                    desc = (op.get("description") or "") + (op.get("summary") or "")
                    auth = True
                    if "无需" in desc or "不需要登录" in desc:
                        auth = False
                    break
            # 安全方案
            if op.get("security"):
                auth = True

            body_fields, required_body = _extract_body_fields(op, schemas)
            endpoints.append(
                Endpoint(
                    method=method.upper(),
                    path=_norm_path(path),
                    summary=str(op.get("summary") or ""),
                    description=str(op.get("description") or ""),
                    auth=auth,
                    path_params=path_params,
                    query_params=query_params,
                    body_fields=body_fields,
                    required_body=required_body,
                    tags=list(op.get("tags") or []),
                    raw=op,
                )
            )

    return ApiCatalog(
        title=str(info.get("title") or "API"),
        version=str(info.get("version") or ""),
        endpoints=endpoints,
        source_format="openapi",
    )


def _extract_body_fields(
    op: dict[str, Any], schemas: dict[str, Any]
) -> tuple[list[str], list[str]]:
    body = op.get("requestBody") or {}
    content = body.get("content") or {}
    schema: dict[str, Any] | None = None
    for _ctype, meta in content.items():
        if isinstance(meta, dict) and isinstance(meta.get("schema"), dict):
            schema = meta["schema"]
            break
    if not schema:
        return [], []

    resolved = _resolve_schema(schema, schemas)
    props = list((resolved.get("properties") or {}).keys())
    required = list(resolved.get("required") or [])
    return props, required


def _resolve_schema(schema: dict[str, Any], schemas: dict[str, Any], depth: int = 0) -> dict[str, Any]:
    if depth > 8:
        return schema
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
        name = ref.rsplit("/", 1)[-1]
        target = schemas.get(name)
        if isinstance(target, dict):
            return _resolve_schema(target, schemas, depth + 1)
    return schema


def _parse_postman(doc: dict[str, Any]) -> ApiCatalog:
    info = doc.get("info") or {}
    endpoints: list[Endpoint] = []

    def walk(items: list[Any], prefix: str = "") -> None:
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if "item" in item:
                walk(item["item"], prefix=str(item.get("name") or prefix))
                continue
            req = item.get("request")
            if not isinstance(req, dict):
                continue
            method = str(req.get("method") or "GET").upper()
            url = req.get("url")
            path = _postman_path(url)
            headers = req.get("header") or []
            auth = any(
                isinstance(h, dict) and str(h.get("key", "")).lower() == "token"
                for h in headers
            )
            body_fields: list[str] = []
            body = req.get("body") or {}
            if isinstance(body, dict) and body.get("mode") == "raw":
                raw = body.get("raw") or ""
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        body_fields = list(parsed.keys())
                except (json.JSONDecodeError, TypeError):
                    pass
            endpoints.append(
                Endpoint(
                    method=method,
                    path=_norm_path(path),
                    summary=str(item.get("name") or ""),
                    description=str(item.get("description") or ""),
                    auth=auth,
                    path_params=re.findall(r"\{(\w+)\}|:(\w+)", path) and [
                        a or b for a, b in re.findall(r"\{(\w+)\}|:(\w+)", path)
                    ],
                    query_params=_postman_query(url),
                    body_fields=body_fields,
                    required_body=list(body_fields),
                    tags=[prefix] if prefix else [],
                    raw=item,
                )
            )

    walk(doc.get("item") or [])
    return ApiCatalog(
        title=str(info.get("name") or "Postman Collection"),
        version=str(info.get("version") or ""),
        endpoints=endpoints,
        source_format="postman",
    )


def _postman_path(url: Any) -> str:
    if isinstance(url, str):
        # https://host/api/v1/x → /api/v1/x
        m = re.search(r"https?://[^/]+(/.*)", url)
        if m:
            return m.group(1).split("?")[0]
        if url.startswith("/"):
            return url.split("?")[0]
        return "/" + url.split("?")[0]
    if isinstance(url, dict):
        parts = url.get("path") or []
        if isinstance(parts, list):
            return "/" + "/".join(str(p).lstrip("/") for p in parts)
        raw = url.get("raw")
        if isinstance(raw, str):
            return _postman_path(raw)
    return "/"


def _postman_query(url: Any) -> list[str]:
    if not isinstance(url, dict):
        return []
    out: list[str] = []
    for q in url.get("query") or []:
        if isinstance(q, dict) and q.get("key"):
            out.append(str(q["key"]))
    return out

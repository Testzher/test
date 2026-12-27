"""根据接口文档 + 链路文档生成符合 flow_schema 的 Flow YAML。"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from tools.api_doc_parser import ApiCatalog, Endpoint, parse_api_doc
from tools.chain_doc_parser import ChainScenario, ChainStep, parse_chain_doc

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = ROOT / "generated" / "flows"
WORKSPACE_ROOT = ROOT.parent

# 常见变量产出路径
EXTRACT_FROM: dict[str, str] = {
    "token": "response.data",
    "loginName": "request.body.loginName",
    "orderNo": "response.data",
    "goodsId": "index.goodsId",
    "cartItemId": "cart.match.cartItemId",
    "addressId": "address.match.addressId",
    "sellingPrice": "response.data.sellingPrice",
    "stockNum": "response.data.stockNum",
    "goodsName": "response.data.goodsName",
}

FALLBACK_STATIC: dict[str, Any] = {
    "goodsCount": {"source": "fallback", "fallback_ref": "fallbacks.goods_count"},
    "payType": {"source": "fallback", "fallback_ref": "fallbacks.pay_type"},
    "keyword": {"source": "fallback", "fallback_ref": "fallbacks.keyword"},
    "nickName": {"source": "fallback", "fallback_ref": "fallbacks.nick_name"},
    "introduceSign": {"source": "fallback", "fallback_ref": "fallbacks.introduce_sign"},
    "password": {
        "source": "derived",
        "from": "plaintext_password",
        "transform": "md5",
    },
    "passwordMd5": {
        "source": "derived",
        "from": "plaintext_password",
        "transform": "md5",
    },
    "originalPassword": {
        "source": "derived",
        "from": "plaintext_password",
        "transform": "md5",
    },
    "newPassword": {
        "source": "derived",
        "from": "new_password",
        "transform": "md5",
    },
}

ADDRESS_FIELDS = {
    "userName",
    "userPhone",
    "defaultFlag",
    "provinceName",
    "cityName",
    "regionName",
    "detailAddress",
}


class GenerateFlowError(ValueError):
    """可预期的生成失败。"""


def generate_flow(
    api_doc: str,
    chain_doc: str,
    *,
    prompt: str | None = None,
    project_name: str | None = None,
    version: str | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """
    生成 Flow YAML 并落盘。

    返回：
      flow_file_path, flow_file_name, project_name, version, created_at,
      scenario_ids, warnings
    """
    if not (api_doc or "").strip():
        raise GenerateFlowError("api_doc 为必填参数")
    if not (chain_doc or "").strip():
        raise GenerateFlowError("chain_doc 为必填参数")

    base_dirs = [ROOT, WORKSPACE_ROOT, Path.cwd()]
    try:
        catalog = parse_api_doc(api_doc, base_dirs)
    except ValueError as exc:
        raise GenerateFlowError(f"接口文档解析失败: {exc}") from exc

    try:
        scenarios = parse_chain_doc(chain_doc, base_dirs)
    except ValueError as exc:
        raise GenerateFlowError(f"链路文档解析失败: {exc}") from exc

    if not scenarios:
        raise GenerateFlowError("链路文档未解析到任何场景")

    warnings: list[str] = []
    flow_docs: list[dict[str, Any]] = []
    for sc in scenarios:
        doc, warns = _build_scenario_flow(sc, catalog, prompt=prompt)
        flow_docs.append(doc)
        warnings.extend(f"[{sc.scenario_id}] {w}" for w in warns)

    project = (project_name or catalog.title or "api-flow").strip()
    project_slug = _slug(project) or "api-flow"
    ver = (version or catalog.version or datetime.now().strftime("%Y%m%d%H%M%S")).strip()
    created_at = datetime.now().isoformat(timespec="seconds")

    out = out_dir or DEFAULT_OUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    if len(flow_docs) == 1:
        payload: dict[str, Any] = flow_docs[0]
        fname = f"{project_slug}-{ver}-{flow_docs[0]['scenario_id']}.yaml"
    else:
        payload = {
            "project": project,
            "version": ver,
            "generated_at": created_at,
            "prompt": prompt or "",
            "scenarios": flow_docs,
        }
        fname = f"{project_slug}-{ver}-flows.yaml"

    path = out / fname
    path.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, width=100),
        encoding="utf-8",
    )

    # 轻量 schema 校验（单场景；合集逐个校验）
    validate_warnings = _validate_payload(payload)
    warnings.extend(validate_warnings)

    return {
        "flow_file_path": str(path.resolve()),
        "flow_file_name": fname,
        "project_name": project,
        "version": ver,
        "created_at": created_at,
        "scenario_ids": [d["scenario_id"] for d in flow_docs],
        "scenario_count": len(flow_docs),
        "api_format": catalog.source_format,
        "warnings": warnings,
    }


def _build_scenario_flow(
    sc: ChainScenario,
    catalog: ApiCatalog,
    *,
    prompt: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    produced: dict[str, int] = {}  # var -> producer step
    steps_out: list[dict[str, Any]] = []

    for cs in sc.steps:
        # 先补全短路径再查找，避免 /index-infos 被 manage-api/{id} 误匹配
        lookup_path = _ensure_abs_path(cs.path.split("?", 1)[0])
        ep = catalog.find(cs.method, lookup_path) or catalog.find(cs.method, cs.path)
        if ep is None:
            warnings.append(f"步骤{cs.step} 在接口文档中未找到: {cs.method} {cs.path}")
            resolved_path = lookup_path
            auth = bool(cs.auth_hint) if cs.auth_hint is not None else _guess_auth(cs)
            endpoint_meta = Endpoint(
                method=cs.method,
                path=resolved_path,
                summary=cs.name,
                auth=auth,
                path_params=re.findall(r"\{(\w+)\}", resolved_path),
                query_params=re.findall(r"[?&](\w+)=", cs.path),
            )
        else:
            resolved_path = ep.path
            endpoint_meta = ep
            if cs.auth_hint is not None:
                endpoint_meta.auth = cs.auth_hint

        step_doc = _build_step(cs, endpoint_meta, produced, resolved_path)
        steps_out.append(step_doc)

        for ext in step_doc.get("extracts") or []:
            name = ext.get("name")
            if name:
                produced[name] = cs.step

    dependencies = _build_dependencies(steps_out, produced, sc)
    desc = sc.description or f"{sc.name}（由 generate-flow 自动生成）"
    if prompt:
        desc = f"{desc}\n额外提示: {prompt}"

    preconditions = ["BASE_URL 可达"]
    if sc.includes:
        preconditions.append(f"已具备前置场景: {', '.join(sc.includes)}")
    if any(s.get("auth") for s in steps_out) and "P0" not in sc.includes and sc.scenario_id != "P0":
        preconditions.append("需有效 token（登录态）")

    doc: dict[str, Any] = {
        "scenario_id": sc.scenario_id,
        "name": sc.name,
        "description": desc,
        "preconditions": preconditions,
        "tags": sc.tags or ["generated"],
        "steps": steps_out,
        "dependencies": dependencies,
    }
    if sc.includes:
        doc["includes"] = list(sc.includes)
    elif sc.scenario_id != "P0" and any(s.get("auth") for s in steps_out):
        # 需登录但未声明 includes、且场景内无自带注册登录 → 自动挂 P0
        has_own_auth = any(
            str(s.get("path") or "").rstrip("/").endswith(suf)
            for s in steps_out
            for suf in ("/user/login", "/user/register")
        )
        if not has_own_auth:
            doc["includes"] = ["P0"]
            if "已具备前置场景: P0" not in preconditions:
                preconditions.append("已具备前置场景: P0")
    return doc, warnings


def _build_step(
    cs: ChainStep,
    ep: Endpoint,
    produced: dict[str, int],
    path: str,
) -> dict[str, Any]:
    name = cs.name or ep.summary or f"{cs.method} {path}"
    auth = ep.auth if cs.auth_hint is None else cs.auth_hint
    # 注册/登录等公开接口强制无鉴权（OpenAPI 常误标 token header）
    if _is_public_path(path, cs.method):
        auth = False
    elif cs.auth_hint is None:
        auth = _guess_auth(cs) if not ep.summary else auth

    request: dict[str, Any] = {}
    path_params = {p: _value_ref(p, produced) for p in (ep.path_params or re.findall(r"\{(\w+)\}", path))}
    if path_params:
        request["path_params"] = path_params

    query: dict[str, Any] = {}
    for q in ep.query_params:
        if q.lower() == "token":
            continue
        query[q] = _value_ref(q, produced)
    # 路径上带的 query（如 settle?cartItemIds=）
    for q in re.findall(r"[?&](\w+)=", cs.path):
        query.setdefault(q, _value_ref(q, produced))
    if query:
        request["query"] = query

    body: dict[str, Any] = {}
    fields = ep.required_body or ep.body_fields
    if not fields and cs.method in {"POST", "PUT", "PATCH"}:
        # 启发式：从路径推断
        fields = _heuristic_body_fields(path)
    for f in fields:
        if f.lower() == "token":
            continue
        ref = _value_ref(f, produced, path=path)
        # 跳过未解析占位，避免把 <userId> 等字面量打进请求导致服务端 5000
        if (
            isinstance(ref, dict)
            and ref.get("source") == "static"
            and isinstance(ref.get("value"), str)
            and ref["value"].startswith("<")
            and ref["value"].endswith(">")
        ):
            continue
        body[f] = ref
    if body:
        request["body"] = body

    extracts = []
    for var in cs.extracts:
        # POST /address 的 data 常为 null，「回查 addressId」应在 GET 列表完成
        if (
            var == "addressId"
            and cs.method.upper() == "POST"
            and path.rstrip("/").endswith("/address")
        ):
            continue
        item: dict[str, Any] = {
            "name": var,
            "from": EXTRACT_FROM.get(var, f"response.data.{var}"),
        }
        if var in {"token", "orderNo", "loginName"}:
            item["transform"] = "str"
        elif var.endswith("Id") or var in {"stockNum", "goodsCount"}:
            item["transform"] = "int"
        extracts.append(item)
    # 登录接口默认提取 token
    if not extracts and path.rstrip("/").endswith("/login") and cs.method == "POST":
        extracts.append({"name": "token", "from": "response.data", "transform": "str"})
    # 注册默认提取 loginName，供地址 userPhone 等动态引用
    if path.rstrip("/").endswith("/user/register") and cs.method == "POST":
        if not any(e.get("name") == "loginName" for e in extracts):
            extracts.append({"name": "loginName", "from": "request.body.loginName", "transform": "str"})
    # GET 地址列表默认提取 addressId
    if (
        cs.method.upper() == "GET"
        and path.rstrip("/").endswith("/address")
        and "{addressId}" not in path
        and not any(e.get("name") == "addressId" for e in extracts)
    ):
        extracts.append({"name": "addressId", "from": "address.match.addressId", "transform": "int"})
    # GET 购物车列表：默认提取 cartItemId（链路常把「回查」写在 POST 行）
    if (
        cs.method.upper() == "GET"
        and "/shop-cart" in path
        and "settle" not in path
        and "{" not in path
        and not any(e.get("name") == "cartItemId" for e in extracts)
    ):
        extracts.append({"name": "cartItemId", "from": "cart.match.cartItemId", "transform": "int"})
    # POST 加购若误带 cartItemId 提取（回查语义），去掉——匹配需列表响应
    if cs.method.upper() == "POST" and path.rstrip("/").endswith("/shop-cart"):
        extracts = [e for e in extracts if e.get("name") != "cartItemId"]

    assertions: list[dict[str, Any]] = [
        {"type": "status_code", "expected": 200},
        {"type": "result_code", "expected": 2000},
    ]
    if any(e["name"] == "token" for e in extracts):
        assertions.append({"type": "field_length", "path": "data", "expected": 32})
    if "shop-cart" in path and cs.method == "GET" and "settle" not in path:
        assertions.append({"type": "list_not_empty", "path": "data"})

    step: dict[str, Any] = {
        "step": cs.step,
        "name": name,
        "method": cs.method.upper(),
        "path": path if path.startswith("/") else f"/{path}",
        "auth": bool(auth),
        "assertions": assertions,
        "fallback": None,
    }
    if request:
        step["request"] = request
    if extracts:
        # 去掉空 transform
        cleaned = []
        for e in extracts:
            item = {k: v for k, v in e.items() if v is not None and v != {}}
            cleaned.append(item)
        step["extracts"] = cleaned

    # 确认收货等后台依赖
    if "finish" in path and cs.method == "PUT":
        step["tags"] = ["need_admin"]
        step["skip_if"] = "need_admin"

    return step


def _value_ref(field: str, produced: dict[str, int], path: str = "") -> dict[str, Any]:
    # loginName 必须优先派生唯一手机号（不可被跨场景 dynamic 抢先）
    if field == "loginName":
        return {"source": "derived", "from": "unique_mobile", "transform": "unique_mobile"}
    # 购物项 id 别名
    if field in {"newBeeMallShoppingCartItemId", "cartItemIds"}:
        if "cartItemId" in produced or "cartItemId" in _CROSS_SCENARIO_VARS:
            return {"source": "dynamic", "from": "cartItemId"}
    # 动态依赖（含跨场景共享 ctx）
    if field in produced or field in _CROSS_SCENARIO_VARS:
        return {"source": "dynamic", "from": field}
    if field in FALLBACK_STATIC:
        return dict(FALLBACK_STATIC[field])
    if field in ADDRESS_FIELDS:
        if field == "userPhone":
            return {"source": "dynamic", "from": "loginName"}
        return {"source": "fallback", "fallback_ref": f"fallbacks.address.{field}"}
    if field == "type" and "index-infos/list" in path:
        return {"source": "static", "value": 3}
    if field in {"pageNumber"}:
        return {"source": "static", "value": 1}
    if field in {"pageSize"}:
        return {"source": "static", "value": 10}
    # 未知字段：静态占位，便于人工补全
    return {"source": "static", "value": f"<{field}>"}


# 跨场景可复用的动态变量（共享 FlowContext）；不含 loginName（注册需 unique_mobile）
_CROSS_SCENARIO_VARS = {
    "goodsId",
    "cartItemId",
    "addressId",
    "orderNo",
    "token",
    "newBeeMallShoppingCartItemId",
}


def _is_public_path(path: str, method: str = "GET") -> bool:
    p = path.lower().rstrip("/")
    m = (method or "GET").upper()
    if m == "POST" and p.endswith("/user/register"):
        return True
    if m == "POST" and p.endswith("/user/login"):
        return True
    if any(
        p.endswith(x) or f"{x}?" in path.lower()
        for x in ("/index-infos", "/categories", "/categories/all", "/paysuccess")
    ):
        return True
    return False


def _heuristic_body_fields(path: str) -> list[str]:
    p = path.lower()
    if "register" in p:
        return ["loginName", "password"]
    if "login" in p:
        return ["loginName", "passwordMd5"]
    if "shop-cart" in p and "settle" not in p:
        return ["goodsId", "goodsCount"]
    if "address" in p:
        return list(ADDRESS_FIELDS)
    if "saveorder" in p.replace("_", "").lower() or p.endswith("/saveorder"):
        return ["addressId", "cartItemIds"]
    if "password" in p:
        return ["originalPassword", "newPassword"]
    return []


def _build_dependencies(
    steps: list[dict[str, Any]],
    produced: dict[str, int],
    sc: ChainScenario,
) -> list[dict[str, Any]]:
    consumers: dict[str, list[int]] = {k: [] for k in produced}
    for step in steps:
        num = step["step"]
        req = step.get("request") or {}
        for section in ("path_params", "query", "body"):
            for field, ref in (req.get(section) or {}).items():
                if not isinstance(ref, dict):
                    continue
                if ref.get("source") == "dynamic":
                    src = ref.get("from")
                    if src in consumers and num not in consumers[src]:
                        consumers[src].append(num)
                # cartItemIds ← cartItemId
                if field == "cartItemIds" and "cartItemId" in consumers and num not in consumers["cartItemId"]:
                    consumers["cartItemId"].append(num)

    deps: list[dict[str, Any]] = []
    for param, producer in produced.items():
        deps.append(
            {
                "param": param,
                "producer_step": producer,
                "producer_path": EXTRACT_FROM.get(param, f"response.data.{param}"),
                "consumers": sorted(consumers.get(param) or []),
            }
        )

    # includes P0 时声明 token
    if "P0" in sc.includes or (sc.scenario_id != "P0" and any(s.get("auth") for s in steps)):
        auth_steps = [s["step"] for s in steps if s.get("auth")]
        if auth_steps and "token" not in produced:
            deps.insert(
                0,
                {
                    "param": "token",
                    "producer_step": 0,
                    "producer_path": "response.data",
                    "consumers": auth_steps,
                    "note": "由 includes P0 / 外部登录产出",
                },
            )
    return deps


def _ensure_abs_path(path: str) -> str:
    p = path.split("?", 1)[0]
    if not p.startswith("/"):
        p = "/" + p
    if p.startswith("/api/") or p.startswith("/manage-api/"):
        return p
    # 短路径默认补 /api/v1
    return "/api/v1" + p


def _guess_auth(cs: ChainStep) -> bool:
    if cs.auth_hint is not None:
        return cs.auth_hint
    if _is_public_path(cs.path, cs.method):
        return False
    p = cs.path.lower()
    if any(x in p for x in ("/register", "/login", "/index-infos", "/categories", "/paysuccess")):
        if "login" in p and "logout" not in p:
            return False
        if any(x in p for x in ("/register", "/index-infos", "/categories", "/paysuccess")):
            return False
    return True


def _slug(text: str) -> str:
    """生成仅含 ASCII 的安全文件名片段，避免中文文件名导致浏览器下载失败。"""
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", text.strip())
    s = re.sub(r"-{2,}", "-", s).strip(".-_")
    return s[:64] or "api-flow"


def _validate_payload(payload: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    try:
        from tools.validate_flow import _load_schema, _validate_with_jsonschema, _validate_business
    except Exception:
        return warnings

    schema = _load_schema()
    docs = payload.get("scenarios") if "scenarios" in payload else [payload]
    for doc in docs or []:
        if not isinstance(doc, dict):
            continue
        errs = _validate_with_jsonschema(doc, schema) + _validate_business(doc)
        for e in errs:
            warnings.append(f"schema校验: {doc.get('scenario_id')}: {e}")
    return warnings

"""按 Flow YAML 执行场景化接口链路。"""

from __future__ import annotations

import copy
import hashlib
import time
from pathlib import Path
from typing import Any, Optional

import yaml

from utils.assertions import (
    assert_field_equals,
    assert_json_keys,
    assert_result_code,
    assert_status_code,
)
from utils.logger import get_logger

ROOT = Path(__file__).resolve().parent.parent
FALLBACKS_PATH = ROOT / "generated" / "data" / "fallbacks.json"
logger = get_logger("flow_runner")


_SHARED_CTX: Optional["FlowContext"] = None


def md5_hex(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def unique_mobile() -> str:
    tail = int(time.time() * 1000) % 100_000_000
    return f"138{tail:08d}"


def get_shared_flow_context() -> "FlowContext":
    """会话级共享 FlowContext（注册一次、后续场景复用账号）。"""
    global _SHARED_CTX
    if _SHARED_CTX is None:
        _SHARED_CTX = FlowContext()
    return _SHARED_CTX


def reset_shared_flow_context() -> None:
    global _SHARED_CTX
    _SHARED_CTX = None


def dig(data: Any, path: str) -> Any:
    """支持 a.b.c 与 a.0.b 简单路径。"""
    cur = data
    for part in path.split("."):
        if cur is None:
            raise KeyError(path)
        if isinstance(cur, dict):
            cur = cur[part]
        elif isinstance(cur, list):
            cur = cur[int(part)]
        else:
            raise KeyError(path)
    return cur


def load_fallbacks() -> dict[str, Any]:
    import json

    if not FALLBACKS_PATH.exists():
        return {}
    return json.loads(FALLBACKS_PATH.read_text(encoding="utf-8"))


def load_flow(path: Path, scenario_id: str | None = None) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"Flow 根节点必须为对象: {path}")
    if "scenarios" in doc:
        if scenario_id is None:
            raise ValueError(f"合集 Flow 需要 scenario_id: {path}")
        for sc in doc.get("scenarios") or []:
            if isinstance(sc, dict) and sc.get("scenario_id") == scenario_id:
                return sc
        raise KeyError(f"{path} 中未找到 scenario_id={scenario_id}")
    return doc


def run_flow_file(
    api_client,
    flow_path: Path,
    scenario_id: str | None = None,
    *,
    ctx: Optional["FlowContext"] = None,
    reuse_shared: bool = True,
) -> FlowContext:
    """
    执行 Flow。默认复用会话共享 ctx（注册一次）。
    合集场景若声明 includes，会在无 token 时自动先跑前置场景（如 P0）。
    """
    doc = yaml.safe_load(Path(flow_path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"Flow 根节点必须为对象: {flow_path}")
    flow = load_flow(flow_path, scenario_id=scenario_id)
    shared = ctx if ctx is not None else (get_shared_flow_context() if reuse_shared else FlowContext())
    bundle_doc = doc if "scenarios" in doc else None
    runner = FlowRunner(api_client, ctx=shared, bundle_doc=bundle_doc, flow_path=Path(flow_path))
    return runner.run(flow)


class FlowContext:
    def __init__(self, fallbacks: Optional[dict[str, Any]] = None):
        self.vars: dict[str, Any] = {}
        self.fallbacks = fallbacks if fallbacks is not None else load_fallbacks()
        self.last_response = None
        self.last_json: Any = None

    def set(self, name: str, value: Any) -> None:
        self.vars[name] = value

    def get(self, name: str, default: Any = None) -> Any:
        return self.vars.get(name, default)

    def resolve_fallback(self, ref: str) -> Any:
        cur: Any = self.fallbacks
        for part in ref.split("."):
            if part == "fallbacks":
                continue
            if isinstance(cur, dict):
                cur = cur[part]
            else:
                raise KeyError(ref)
        return copy.deepcopy(cur)


class FlowRunner:
    def __init__(
        self,
        api_client,
        ctx: Optional[FlowContext] = None,
        bundle_doc: Optional[dict[str, Any]] = None,
        flow_path: Optional[Path] = None,
    ):
        self.client = api_client
        self.ctx = ctx or FlowContext()
        self.bundle_doc = bundle_doc
        self.flow_path = flow_path
        self._force_new_mobile = False

    def resolve_value(self, ref: dict[str, Any]) -> Any:
        source = ref["source"]
        if source == "static":
            return ref.get("value")
        if source == "context":
            return self.ctx.get(ref["from"])
        if source == "dynamic":
            key = ref["from"]
            if key not in self.ctx.vars:
                fb = ref.get("fallback_ref")
                if fb:
                    return self._materialize_fallback(fb)
                raise AssertionError(f"缺少动态变量: {key}")
            return self.ctx.vars[key]
        if source == "derived":
            raw = self.ctx.get(ref["from"])
            if raw is None and ref.get("from") == "plaintext_password":
                raw = self.ctx.resolve_fallback("password")
                self.ctx.set("plaintext_password", raw)
            transform = ref.get("transform")
            if transform == "md5":
                return md5_hex(str(raw))
            if transform == "unique_mobile":
                # 同一 FlowContext 内注册+登录复用同一手机号；
                # 但若已登出（无 token）再跑注册，必须换新号，避免 4002
                force_new = bool(getattr(self, "_force_new_mobile", False))
                existing = None if force_new else (
                    raw
                    or self.ctx.get("loginName")
                    or self.ctx.get("unique_mobile")
                )
                if existing:
                    return str(existing)
                mobile = unique_mobile()
                self.ctx.set("unique_mobile", mobile)
                # 只强制一次：注册换新号后，同场景登录须复用
                self._force_new_mobile = False
                return mobile
            if transform == "str":
                return str(raw)
            if transform == "int":
                return int(raw)
            return raw
        if source == "fallback":
            return self._materialize_fallback(ref["fallback_ref"])
        raise ValueError(f"未知 source: {source}")

    def _materialize_fallback(self, ref: str) -> Any:
        data = self.ctx.resolve_fallback(ref.replace("fallbacks.", ""))
        if isinstance(data, dict) and data.get("userPhone") is None:
            phone = self.ctx.get("loginName") or unique_mobile()
            data = dict(data)
            data["userPhone"] = phone
        # 标量 fallbacks.address.userPhone = null
        if data is None and ref.rstrip("/").endswith("userPhone"):
            return self.ctx.get("loginName") or self.ctx.get("userPhone") or unique_mobile()
        return data

    def build_mapping(self, section: Optional[dict[str, Any]]) -> dict[str, Any]:
        if not section:
            return {}
        out: dict[str, Any] = {}
        for k, v in section.items():
            try:
                out[k] = self.resolve_value(v)
            except AssertionError:
                if k == "goodsId" and isinstance(v, dict) and v.get("source") == "dynamic":
                    out[k] = self._ensure_goods_id()
                elif k in {"userPhone", "loginName"} and isinstance(v, dict):
                    phone = self.ctx.get("loginName") or self.ctx.get("userPhone") or unique_mobile()
                    self.ctx.set("loginName", phone)
                    out[k] = phone
                else:
                    raise
        return out

    def _ensure_goods_id(self) -> int:
        existing = self.ctx.get("goodsId")
        if existing is not None:
            return int(existing)
        resp = self.client.request("GET", "/api/v1/index-infos")
        body = resp.json() if hasattr(resp, "json") else {}
        data = body.get("data") or {}
        for key in ("hotGoodses", "newGoodses", "recommendGoodses"):
            items = data.get(key) or []
            if items:
                gid = int(items[0]["goodsId"])
                self.ctx.set("goodsId", gid)
                return gid
        raise AssertionError("首页无可用商品，无法解析 goodsId")

    def format_path(self, path: str, path_params: dict[str, Any]) -> str:
        out = path
        for k, v in path_params.items():
            out = out.replace("{" + k + "}", str(v))
        return out

    def extract(self, extract_spec: dict[str, Any]) -> Any:
        frm = extract_spec["from"]
        if frm.startswith("request.body."):
            # 由调用方在发请求前写入 ctx
            key = frm.split(".", 2)[-1]
            return self.ctx.get(key)
        if frm.startswith("response."):
            path = frm[len("response.") :]
            data = self.ctx.last_json
            if path.startswith("data") and extract_spec.get("match_by"):
                return self._extract_from_list(path, extract_spec)
            value = dig(data, path) if path != "" else data
            return self._transform(value, extract_spec.get("transform"))
        # 特殊：首页选品
        if frm == "index.goodsId":
            data = dig(self.ctx.last_json, "data")
            for key in ("hotGoodses", "newGoodses", "recommendGoodses"):
                items = data.get(key) or []
                if items:
                    return int(items[0]["goodsId"])
            raise AssertionError("首页无可用商品")
        if frm == "cart.match.cartItemId":
            goods_id = int(self.ctx.get("goodsId"))
            items = dig(self.ctx.last_json, "data") or []
            matched = [i for i in items if int(i.get("goodsId")) == goods_id]
            assert matched, f"购物车未找到 goodsId={goods_id}"
            return int(matched[0]["cartItemId"])
        if frm == "address.match.addressId":
            phone = self.ctx.get("userPhone") or self.ctx.get("loginName")
            detail = self.ctx.get("detailAddress")
            items = dig(self.ctx.last_json, "data")
            if not isinstance(items, list) or not items:
                # POST /address 常返回 data=null：自动回查列表
                resp = self.client.request("GET", "/api/v1/address")
                try:
                    payload = resp.json()
                except Exception:  # noqa: BLE001
                    payload = {}
                self.ctx.last_response = resp
                self.ctx.last_json = payload
                items = dig(payload, "data") or []
            matched = [
                a
                for a in items
                if a.get("userPhone") == phone
                and (detail is None or a.get("detailAddress") == detail)
            ]
            if not matched and items:
                matched = items
            assert matched, "地址列表为空或未匹配"
            return int(matched[0]["addressId"])
        if frm == "category.third.goodsCategoryId":
            tree = dig(self.ctx.last_json, "data") or []
            for first in tree:
                for second in first.get("secondLevelCategoryVOS") or []:
                    thirds = second.get("thirdLevelCategoryVOS") or []
                    if thirds:
                        # 同步产出一级分类，供 /goods/list?firstCategoryId= 使用
                        # （首个三级分类可能无商品，一级过滤更稳）
                        self.ctx.set("firstCategoryId", int(first["categoryId"]))
                        return int(thirds[0]["categoryId"])
            raise AssertionError("分类树无三级分类")
        if frm == "list.first.goodsId":
            data = dig(self.ctx.last_json, "data")
            lst = data.get("list") if isinstance(data, dict) else data
            assert lst, "列表为空，无法提取 goodsId"
            return int(lst[0]["goodsId"])
        raise AssertionError(f"不支持的 extract.from: {frm}")

    def _extract_from_list(self, path: str, extract_spec: dict[str, Any]) -> Any:
        # response.data[*].addressId with match_by
        data = dig(self.ctx.last_json, "data")
        if not isinstance(data, list):
            return self._transform(dig(self.ctx.last_json, path), extract_spec.get("transform"))
        match_by = extract_spec.get("match_by") or []
        for item in data:
            ok = True
            for field in match_by:
                expected = self.ctx.get(field)
                if expected is not None and item.get(field) != expected:
                    ok = False
                    break
            if ok:
                field_name = extract_spec["name"]
                # path like data[].addressId → use name
                return self._transform(item.get(field_name), extract_spec.get("transform"))
        if data:
            return self._transform(data[0].get(extract_spec["name"]), extract_spec.get("transform"))
        raise AssertionError("列表为空，无法 extract")

    def _transform(self, value: Any, transform: Optional[str]) -> Any:
        if transform == "int":
            return int(value)
        if transform == "str":
            return str(value)
        if transform == "float":
            return float(value)
        return value

    def run_assertions(self, resp, assertions: list[dict[str, Any]]) -> None:
        for a in assertions:
            t = a["type"]
            if t == "status_code":
                assert_status_code(resp, a.get("expected", 200))
            elif t == "result_code":
                assert_result_code(resp, a.get("expected", 2000))
            elif t == "json_keys":
                assert_json_keys(resp, a.get("keys") or ["resultCode", "message", "data"])
            elif t == "field_equals":
                expected = a["expected"]
                if isinstance(expected, str) and expected.startswith("$"):
                    expected = self.ctx.get(expected[1:])
                actual = dig(self.ctx.last_json, a["path"])
                # 数值类宽松比较（JSON 可能是 int / str）
                try:
                    if expected is not None and str(actual) == str(expected):
                        continue
                    if float(actual) == float(expected):
                        continue
                except (TypeError, ValueError):
                    pass
                assert_field_equals(resp, a["path"], expected)
            elif t == "field_not_empty":
                path = a.get("path", "data")
                if path in self.ctx.vars:
                    assert self.ctx.vars[path] not in (None, "", []), f"{path} 应非空"
                else:
                    val = dig(self.ctx.last_json, path)
                    assert val not in (None, "", []), f"{path} 应非空"
            elif t == "field_length":
                path = a.get("path", "data")
                val = (
                    self.ctx.vars[path]
                    if path in self.ctx.vars
                    else dig(self.ctx.last_json, path)
                )
                length = len(str(val))
                if a.get("expected") is not None:
                    assert length == int(a["expected"]), (
                        f"{path} 长度期望 {a['expected']} 实际 {length}"
                    )
                elif a.get("min_length") is not None:
                    assert length >= int(a["min_length"]), (
                        f"{path} 长度应 >= {a['min_length']} 实际 {length}"
                    )
                else:
                    raise AssertionError("field_length 需要 expected 或 min_length")
            elif t == "field_gte":
                path = a["path"]
                val = dig(self.ctx.last_json, path)
                expected = a["expected"]
                if isinstance(expected, str) and expected.startswith("$"):
                    expected = self.ctx.get(expected[1:])
                assert float(val) >= float(expected), f"{path}={val} < {expected}"
            elif t == "list_not_empty":
                path = a.get("path", "data")
                val = dig(self.ctx.last_json, path)
                assert isinstance(val, list) and len(val) > 0, f"{path} 应非空列表"
            elif t == "contains_goods_id":
                path = a.get("path", "data")
                items = dig(self.ctx.last_json, path) or []
                goods_id = int(self.ctx.get("goodsId"))
                assert any(int(i.get("goodsId")) == goods_id for i in items), (
                    f"未找到 goodsId={goods_id}"
                )
            elif t == "order_status":
                status = dig(self.ctx.last_json, a.get("path", "data.orderStatus"))
                assert int(status) == int(a["expected"]), (
                    f"orderStatus 期望 {a['expected']} 实际 {status}"
                )
            else:
                raise AssertionError(f"未知断言类型: {t}")

    def run_step(self, step: dict[str, Any], steps_by_num: dict[int, dict[str, Any]]) -> None:
        tags = step.get("tags") or []
        skip_if = step.get("skip_if")
        # 单步跳过：need_admin（后台）/ manual（人工暂不跑，如删除地址）
        if (
            skip_if in ("need_admin", "manual")
            or "need_admin" in tags
            or "skip" in tags
        ):
            logger.info("skip step %s (%s) skip_if=%s", step.get("step"), step.get("name"), skip_if)
            return

        req = step.get("request") or {}
        path_params = self.build_mapping(req.get("path_params"))
        query = self.build_mapping(req.get("query"))
        body = self.build_mapping(req.get("body"))

        if "cartItemIds" in body and not isinstance(body["cartItemIds"], list):
            body["cartItemIds"] = [body["cartItemIds"]]

        # 注册/地址等：把关键 body 字段同步进 ctx 便于 extract/match
        for k, v in body.items():
            self.ctx.set(k, v)
        if "loginName" in body:
            self.ctx.set("loginName", body["loginName"])
        if "detailAddress" in body:
            self.ctx.set("detailAddress", body["detailAddress"])
        if "userPhone" in body:
            self.ctx.set("userPhone", body["userPhone"])

        path = self.format_path(step["path"], path_params)
        method = step["method"].upper()

        # 派生：注册前准备明文密码
        if "plaintext_password" not in self.ctx.vars:
            self.ctx.set("plaintext_password", self.ctx.resolve_fallback("password"))

        kwargs: dict[str, Any] = {}
        if query:
            # cartItemIds 可能需要 list 形式
            if "cartItemIds" in query and not isinstance(query["cartItemIds"], list):
                kwargs["params"] = [("cartItemIds", query["cartItemIds"])]
            else:
                kwargs["params"] = query
        if body:
            kwargs["json"] = body

        if path.rstrip("/").endswith("/user/register") and body.get("loginName"):
            logger.info("register user=%s", body["loginName"])

        resp = self.client.request(method, path, **kwargs)
        self.ctx.last_response = resp
        try:
            self.ctx.last_json = resp.json()
        except Exception:  # noqa: BLE001
            self.ctx.last_json = {}

        # 登录成功写入 token
        if path.endswith("/user/login") and resp.status_code == 200:
            data = self.ctx.last_json.get("data")
            if isinstance(data, str) and len(data) == 32:
                self.client.set_token(data)
                self.ctx.set("token", data)

        # 改密成功后同步共享密码，便于同账号后续登录
        if path.endswith("/user/password") and resp.status_code == 200:
            new_pwd = self.ctx.get("new_password") or self.ctx.resolve_fallback("new_password")
            if new_pwd:
                self.ctx.set("plaintext_password", new_pwd)

        if path.endswith("/user/logout") and resp.status_code == 200:
            self.ctx.set("token", None)
            if hasattr(self.client, "clear_auth"):
                self.client.clear_auth()

        self.run_assertions(resp, step.get("assertions") or [])

        for ext in step.get("extracts") or []:
            try:
                value = self.extract(ext)
                self.ctx.set(ext["name"], value)
            except Exception as exc:  # noqa: BLE001
                fb = step.get("fallback")
                if not isinstance(fb, dict):
                    raise
                self._apply_fallback(step, fb, steps_by_num, exc)

        # 步骤定义了 fallback 且关键 extracts 为空时，也可在断言后检查依赖
        if isinstance(step.get("fallback"), dict) and not step.get("extracts"):
            pass

    def _apply_fallback(
        self,
        step: dict[str, Any],
        fb: dict[str, Any],
        steps_by_num: dict[int, dict[str, Any]],
        exc: Exception,
    ) -> None:
        strategy = fb.get("strategy")
        data_ref = fb["data_ref"].replace("fallbacks.", "")
        data = self._materialize_fallback(data_ref)
        if strategy == "use_data":
            if isinstance(data, dict):
                for k, v in data.items():
                    self.ctx.set(k, v)
            else:
                self.ctx.set(step.get("extracts", [{}])[0].get("name", "fallback"), data)
            return
        if strategy == "create_then_retry":
            compensate = fb.get("compensate_step")
            if compensate and compensate in steps_by_num:
                # 将兜底地址写入 ctx 后执行补偿步骤
                if isinstance(data, dict):
                    for k, v in data.items():
                        self.ctx.set(k, v)
                self.run_step(steps_by_num[compensate], steps_by_num)
                # 再执行当前步骤
                self.run_step({**step, "fallback": None}, steps_by_num)
                return
            raise AssertionError(f"fallback 失败且无法补偿: {exc}") from exc
        raise AssertionError(f"未知 fallback.strategy: {strategy}") from exc

    def _apply_token_to_client(self) -> None:
        token = self.ctx.get("token")
        if token and hasattr(self.client, "set_token"):
            self.client.set_token(token)

    def _resolve_includes(self, flow: dict[str, Any]) -> None:
        includes = flow.get("includes") or []
        if not includes:
            return
        if self.ctx.get("token") and self.ctx.get("loginName"):
            self._apply_token_to_client()
            return
        for sid in includes:
            if self.ctx.get("token") and self.ctx.get("loginName"):
                break
            inc = self._load_included_scenario(sid)
            self.run(inc)

    def _load_included_scenario(self, scenario_id: str) -> dict[str, Any]:
        if self.bundle_doc is not None:
            return load_flow_from_doc(self.bundle_doc, scenario_id)
        # 单场景文件：尝试同目录合集或 P0 拆分文件
        if self.flow_path is not None:
            bundle = self.flow_path.parent / "all-mall-flows.yaml"
            if bundle.exists():
                doc = yaml.safe_load(bundle.read_text(encoding="utf-8"))
                return load_flow_from_doc(doc, scenario_id)
            if scenario_id == "P0":
                p0 = self.flow_path.parent / "P0-register-login.yaml"
                if p0.exists():
                    return yaml.safe_load(p0.read_text(encoding="utf-8"))
        raise AssertionError(
            f"场景声明 includes=[{scenario_id}]，无法加载前置 Flow（需合集或 P0 YAML）"
        )

    def run(self, flow: dict[str, Any]) -> FlowContext:
        # 初始化静态兜底（已有值则保留，避免 F6 改密后被覆盖）
        defaults = {
            "plaintext_password": "password",
            "new_password": "new_password",
            "goods_count": "goods_count",
            "pay_type": "pay_type",
            "keyword": "keyword",
            "nickName": "nick_name",
            "introduceSign": "introduce_sign",
        }
        for ctx_key, fb_key in defaults.items():
            if ctx_key in self.ctx.vars:
                continue
            try:
                self.ctx.set(ctx_key, self.ctx.resolve_fallback(fb_key))
            except KeyError:
                if ctx_key == "plaintext_password":
                    self.ctx.set(ctx_key, "123456")
                elif ctx_key == "new_password":
                    self.ctx.set(ctx_key, "654321")

        # P0 幂等：共享账号已就绪则不再注册
        if (
            flow.get("scenario_id") == "P0"
            and self.ctx.get("token")
            and self.ctx.get("loginName")
        ):
            logger.info(
                "skip P0 (already registered) loginName=%s", self.ctx.get("loginName")
            )
            self._apply_token_to_client()
            return self.ctx

        # 已登出或改密后残留 loginName：重新跑含注册的场景时换新号，并恢复默认密码
        has_register = any(
            str(s.get("path") or "").rstrip("/").endswith("/user/register")
            for s in (flow.get("steps") or [])
        )
        if has_register and self.ctx.get("loginName") and not self.ctx.get("token"):
            logger.info(
                "stale loginName=%s without token; mint new mobile for register",
                self.ctx.get("loginName"),
            )
            self.ctx.vars.pop("loginName", None)
            self.ctx.vars.pop("unique_mobile", None)
            try:
                self.ctx.set("plaintext_password", self.ctx.resolve_fallback("password"))
            except KeyError:
                self.ctx.set("plaintext_password", "123456")
            self._force_new_mobile = True

        self._resolve_includes(flow)
        self._apply_token_to_client()

        steps = flow["steps"]
        steps_by_num = {s["step"]: s for s in steps}
        for step in steps:
            self.run_step(step, steps_by_num)
        self._force_new_mobile = False
        return self.ctx


def load_flow_from_doc(doc: dict[str, Any], scenario_id: str) -> dict[str, Any]:
    if "scenarios" in doc:
        for sc in doc.get("scenarios") or []:
            if isinstance(sc, dict) and sc.get("scenario_id") == scenario_id:
                return sc
        raise KeyError(f"合集中未找到 scenario_id={scenario_id}")
    if doc.get("scenario_id") == scenario_id:
        return doc
    raise KeyError(f"文档中未找到 scenario_id={scenario_id}")

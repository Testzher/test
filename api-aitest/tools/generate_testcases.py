"""基于 Flow YAML 生成可执行 pytest 用例（正向 / 反向 / 边界）。

复用：
- tools.codegen_pytest：多场景 Happy Path 薄封装
- tests/test_search.py 策略：参数缺失 / 类型错误 / 边界参数化

说明：pytest 文件为薄封装；完整用例明细写入 catalog JSON/MD，
下载默认指向「完整清单」与「产物 ZIP」，避免只下到几行驱动脚本。
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from tools import codegen_pytest
from tools.flow_bundle import is_bundle, iter_scenarios_in_doc
from tools.validate_flow import _load_schema, validate_file

ROOT = Path(__file__).resolve().parent.parent
FLOWS_DIR = ROOT / "generated" / "flows"
TESTS_DIR = ROOT / "generated" / "tests"
DATA_DIR = ROOT / "generated" / "data"
FALLBACKS_PATH = DATA_DIR / "fallbacks.json"

# 字段名启发式：偏数值 / 偏字符串
_NUMERIC_HINTS = re.compile(
    r"(id|count|num|number|page|size|price|amount|qty|quantity|type|flag)$",
    re.I,
)
_STRING_HINTS = re.compile(
    r"(name|phone|address|keyword|intro|password|token|sign|msg|title|desc)",
    re.I,
)


class GenerateTestcasesError(ValueError):
    """可预期的用例生成失败。"""


def _load_fallbacks() -> dict[str, Any]:
    if not FALLBACKS_PATH.exists():
        return {}
    return json.loads(FALLBACKS_PATH.read_text(encoding="utf-8"))


def resolve_flow_path(flow_file: str) -> Path:
    """解析 flow_file 路径，限制在项目内，优先 generated/flows。"""
    raw = (flow_file or "").strip()
    if not raw:
        raise GenerateTestcasesError("flow_file 为必填参数")

    candidates: list[Path] = []
    p = Path(raw)
    if p.is_absolute():
        candidates.append(p)
    else:
        candidates.extend(
            [
                FLOWS_DIR / raw,
                FLOWS_DIR / Path(raw).name,
                ROOT / raw,
                Path.cwd() / raw,
            ]
        )

    for cand in candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved.is_file():
            _assert_under_root(resolved)
            if resolved.suffix.lower() not in {".yaml", ".yml", ".json"}:
                raise GenerateTestcasesError("flow_file 仅支持 yaml/yml/json")
            return resolved

    raise GenerateTestcasesError(f"找不到 flow 文件: {flow_file}")


def _assert_under_root(path: Path) -> None:
    try:
        path.resolve().relative_to(ROOT.resolve())
    except ValueError as exc:
        raise GenerateTestcasesError("flow_file 必须位于 api-aitest 项目目录内") from exc


def _field_names(step: dict[str, Any]) -> list[tuple[str, str]]:
    """返回 [(section, field_name), ...]，section 为 body|query|path_params。"""
    req = step.get("request") or {}
    out: list[tuple[str, str]] = []
    for section in ("body", "query", "path_params"):
        block = req.get(section) or {}
        if isinstance(block, dict):
            for key in block:
                out.append((section, str(key)))
    return out


def _static_sample(field: str, fallbacks: dict[str, Any]) -> Any:
    """为字段构造可用于单接口请求的静态样例值。"""
    key = field.lower()
    addr = fallbacks.get("address") or {}
    plain = str(fallbacks.get("password", "123456"))
    pwd_md5 = hashlib.md5(plain.encode("utf-8")).hexdigest()
    mapping = {
        "loginname": f"138{int(datetime.now().timestamp()) % 100000000:08d}",
        "password": pwd_md5,
        "passwordmd5": pwd_md5,
        "originalpassword": pwd_md5,
        "newpassword": "c33367701511b4f6020ec61ded352059",  # md5(654321)
        "keyword": fallbacks.get("keyword", "手机"),
        "goodscount": fallbacks.get("goods_count", 1),
        "paytype": fallbacks.get("pay_type", 1),
        "nickname": fallbacks.get("nick_name", "自动化用户"),
        "introducesign": fallbacks.get("introduce_sign", "自动化签名"),
        "username": addr.get("userName") or "测试收件人",
        "userphone": addr.get("userPhone") or "13800138000",
        "defaultflag": addr.get("defaultFlag") or "0",
        "provincename": addr.get("provinceName") or "浙江省",
        "cityname": addr.get("cityName") or "杭州市",
        "regionname": addr.get("regionName") or "西湖区",
        "detailaddress": addr.get("detailAddress") or "文三路测试地址1号",
        "pagenumber": 1,
        "pagesize": 10,
    }
    if key in mapping:
        return mapping[key]
    if _NUMERIC_HINTS.search(field):
        return 1
    if _STRING_HINTS.search(field):
        return "test"
    return "1"


_PUBLIC_NO_TOKEN_PATH_MARKERS = (
    "/user/register",
    "/user/login",
    "/index-infos",
    "/categories",
    "/paysuccess",
)


def _is_public_auth_step(path: str, method: str = "GET") -> bool:
    """公开接口：清除 token 无意义，不应生成 no_token 负向用例。"""
    p = (path or "").lower().rstrip("/")
    m = (method or "GET").upper()
    if m == "POST" and p.endswith("/user/register"):
        return True
    if m == "POST" and p.endswith("/user/login"):
        return True
    return any(x in p for x in _PUBLIC_NO_TOKEN_PATH_MARKERS if x not in ("/user/register", "/user/login"))


def _build_base_payload(
    step: dict[str, Any], fallbacks: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """按 section 构造基线请求体（全部用静态样例，便于反向/边界变异）。"""
    base: dict[str, dict[str, Any]] = {"body": {}, "query": {}, "path_params": {}}
    for section, name in _field_names(step):
        base[section][name] = _static_sample(name, fallbacks)
    return base


def _is_numeric_field(name: str) -> bool:
    return bool(_NUMERIC_HINTS.search(name))


def _build_variant_cases(
    scenario: dict[str, Any],
    *,
    prompt: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """
    基于场景 steps 生成三类用例数据：
    - happy：场景级正向（由 codegen 执行；此处仅记元数据计入数量）
    - negative：缺参 / 空值 / 类型错误 / 未登录
    - boundary：数值与字符串边界
    """
    fallbacks = _load_fallbacks()
    sid = scenario.get("scenario_id") or "SC"
    happy: list[dict[str, Any]] = [
        {
            "case_id": f"{sid}-H01",
            "case_type": "happy",
            "scenario_id": sid,
            "name": scenario.get("name") or sid,
            "description": (scenario.get("description") or "").strip(),
            "prompt_note": (prompt or "").strip() or None,
        }
    ]
    negative: list[dict[str, Any]] = []
    boundary: list[dict[str, Any]] = []

    for step in scenario.get("steps") or []:
        if not isinstance(step, dict):
            continue
        step_no = step.get("step")
        method = str(step.get("method") or "GET").upper()
        path = str(step.get("path") or "")
        auth = bool(step.get("auth"))
        fields = _field_names(step)
        base = _build_base_payload(step, fallbacks)
        step_tag = f"s{step_no}"

        # 鉴权反向：需要登录的步骤，未带 token（公开接口跳过）
        if auth and not _is_public_auth_step(path, method):
            negative.append(
                {
                    "case_id": f"{sid}-N-{step_tag}-no_token",
                    "case_type": "negative",
                    "scenario_id": sid,
                    "step": step_no,
                    "name": f"{step.get('name')}未登录",
                    "method": method,
                    "path": path,
                    "need_auth": False,
                    "clear_auth": True,
                    "json": base["body"] or None,
                    "params": base["query"] or None,
                    "expected_http_status": 200,
                    "expected_result_codes": [416, 4100, 5000],
                }
            )

        # 仅对带请求字段的步骤做参数反向/边界
        mutate_sections = [
            (sec, name)
            for sec, name in fields
            if sec in ("body", "query")
        ]
        if not mutate_sections:
            continue

        # 期望码集合：业务侧常见 4000 参数错误、4400 资源不存在也纳入
        _NEG_CODES = [5000, 5001, 416, 4100, 4000, 4400]
        _EMPTY_CODES = [5000, 5001, 416, 4100, 2000, 4000, 4400]
        _BOUND_CODES = [2000, 5000, 5001, 416, 4100, 4000, 4400]
        # 缺参
        for sec, name in mutate_sections:
            mutated = {
                "body": dict(base["body"]),
                "query": dict(base["query"]),
            }
            mutated[sec].pop(name, None)
            negative.append(
                {
                    "case_id": f"{sid}-N-{step_tag}-missing_{name}",
                    "case_type": "negative",
                    "scenario_id": sid,
                    "step": step_no,
                    "name": f"{step.get('name')}缺失{name}",
                    "method": method,
                    "path": path,
                    "need_auth": auth,
                    "clear_auth": False,
                    "json": mutated["body"] or None,
                    "params": mutated["query"] or None,
                    "expected_http_status": 200,
                    "expected_result_codes": list(_NEG_CODES),
                }
            )

        # 空串 / 错误类型
        for sec, name in mutate_sections:
            empty_payload = {
                "body": dict(base["body"]),
                "query": dict(base["query"]),
            }
            empty_payload[sec][name] = ""
            negative.append(
                {
                    "case_id": f"{sid}-N-{step_tag}-empty_{name}",
                    "case_type": "negative",
                    "scenario_id": sid,
                    "step": step_no,
                    "name": f"{step.get('name')}{name}为空",
                    "method": method,
                    "path": path,
                    "need_auth": auth,
                    "clear_auth": False,
                    "json": empty_payload["body"] or None,
                    "params": empty_payload["query"] or None,
                    "expected_http_status": 200,
                    "expected_result_codes": list(_EMPTY_CODES),
                }
            )

            if _is_numeric_field(name):
                wrong = {
                    "body": dict(base["body"]),
                    "query": dict(base["query"]),
                }
                wrong[sec][name] = "abc"
                negative.append(
                    {
                        "case_id": f"{sid}-N-{step_tag}-wrongtype_{name}",
                        "case_type": "negative",
                        "scenario_id": sid,
                        "step": step_no,
                        "name": f"{step.get('name')}{name}类型错误",
                        "method": method,
                        "path": path,
                        "need_auth": auth,
                        "clear_auth": False,
                        "json": wrong["body"] or None,
                        "params": wrong["query"] or None,
                        "expected_http_status": 200,
                        "expected_result_codes": list(_NEG_CODES),
                    }
                )

        # 边界值
        for sec, name in mutate_sections:
            if _is_numeric_field(name):
                for label, value in (
                    ("zero", 0),
                    ("one", 1),
                    ("huge", 99999),
                    ("negative", -1),
                ):
                    payload = {
                        "body": dict(base["body"]),
                        "query": dict(base["query"]),
                    }
                    payload[sec][name] = value
                    boundary.append(
                        {
                            "case_id": f"{sid}-B-{step_tag}-{name}_{label}",
                            "case_type": "boundary",
                            "scenario_id": sid,
                            "step": step_no,
                            "name": f"{step.get('name')}{name}={value}",
                            "method": method,
                            "path": path,
                            "need_auth": auth,
                            "clear_auth": False,
                            "json": payload["body"] or None,
                            "params": payload["query"] or None,
                            "expected_http_status": 200,
                            "expected_result_codes": list(_BOUND_CODES),
                        }
                    )
            else:
                long_val = "x" * 512
                payload = {
                    "body": dict(base["body"]),
                    "query": dict(base["query"]),
                }
                payload[sec][name] = long_val
                boundary.append(
                    {
                        "case_id": f"{sid}-B-{step_tag}-{name}_too_long",
                        "case_type": "boundary",
                        "scenario_id": sid,
                        "step": step_no,
                        "name": f"{step.get('name')}{name}超长",
                        "method": method,
                        "path": path,
                        "need_auth": auth,
                        "clear_auth": False,
                        "json": payload["body"] or None,
                        "params": payload["query"] or None,
                        "expected_http_status": 200,
                        "expected_result_codes": list(_BOUND_CODES),
                    }
                )

    return happy, negative, boundary


def _safe_stem(scenario_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", scenario_id).lower()


def _render_variants_py(
    *,
    yaml_name: str,
    data_name: str,
    prompt_comment: str,
    class_name: str,
    scenario_id: str,
    has_negative: bool,
    has_boundary: bool,
) -> str:
    lines = [
        '"""',
        "自动生成的场景变体用例（反向 / 边界）— 请勿手工作为唯一源维护。",
        f"权威源：generated/flows/{yaml_name}",
        f"用例数据：generated/data/{data_name}",
        "重新生成：POST /api/generate-testcases 或 python -m tools.generate_testcases",
    ]
    if prompt_comment:
        lines.append(prompt_comment)
    lines.extend(
        [
            '"""',
            "",
            "from __future__ import annotations",
            "",
            "import json",
            "from pathlib import Path",
            "",
            "import pytest",
            "",
            "from utils.assertions import assert_result_code, assert_status_code",
            "",
            f'DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "{data_name}"',
            "",
            "",
            "def _load_cases(key: str):",
            "    doc = json.loads(DATA_PATH.read_text(encoding=\"utf-8\"))",
            "    return doc.get(key) or []",
            "",
            "",
            "def _assert_business_code(resp, case: dict):",
            '    codes = case.get("expected_result_codes")',
            "    if codes:",
            "        body = resp.json()",
            '        actual = body.get("resultCode")',
            "        assert actual in codes, (",
            '            f"resultCode={actual} 不在期望集合 {codes} 中；"',
            '            f"message={body.get(\'message\')}"',
            "        )",
            "        return",
            '    if "expected_result_code" in case:',
            '        assert_result_code(resp, case["expected_result_code"])',
            "",
            "",
            "def _run_case(api_client, auth_client, case: dict):",
            '    client = auth_client if case.get("need_auth") else api_client',
            '    if case.get("clear_auth"):',
            "        client.clear_auth()",
            "    kwargs = {}",
            '    if case.get("json") is not None:',
            '        kwargs["json"] = case["json"]',
            '    if case.get("params") is not None:',
            '        kwargs["params"] = case["params"]',
            '    return client.request(case["method"], case["path"], **kwargs)',
            "",
            "",
            "@pytest.mark.scenario",
            "@pytest.mark.generated",
            f"class {class_name}:",
            f'    """{scenario_id} — 反向 / 边界用例"""',
            "",
        ]
    )

    if has_negative:
        lines.extend(
            [
                "    @pytest.mark.parametrize(",
                '        "case",',
                '        _load_cases("negative"),',
                '        ids=lambda c: c["case_id"],',
                "    )",
                "    def test_negative(self, api_client, auth_client, case):",
                '        """',
                "        用例类型：反向（异常 / 参数校验）",
                "        用例编号：见 case_id",
                '        """',
                "        resp = _run_case(api_client, auth_client, case)",
                '        assert_status_code(resp, case.get("expected_http_status", 200))',
                "        _assert_business_code(resp, case)",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "    def test_negative_placeholder(self):",
                '        """无反向用例（Flow 步骤无可变异参数）。"""',
                '        pytest.skip("no negative cases")',
                "",
            ]
        )

    if has_boundary:
        lines.extend(
            [
                "    @pytest.mark.parametrize(",
                '        "case",',
                '        _load_cases("boundary"),',
                '        ids=lambda c: c["case_id"],',
                "    )",
                "    def test_boundary(self, api_client, auth_client, case):",
                '        """',
                "        用例类型：边界值",
                "        用例编号：见 case_id",
                '        """',
                "        resp = _run_case(api_client, auth_client, case)",
                '        assert_status_code(resp, case.get("expected_http_status", 200))',
                "        _assert_business_code(resp, case)",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "    def test_boundary_placeholder(self):",
                '        """无边界用例（Flow 步骤无可变异参数）。"""',
                '        pytest.skip("no boundary cases")',
                "",
            ]
        )

    return "\n".join(lines) + "\n"


def _write_variants(
    yaml_name: str,
    scenario: dict[str, Any],
    *,
    prompt: str | None = None,
) -> tuple[Path, Path, int, dict[str, Any]]:
    """写入 cases JSON + variants pytest，返回 (py_path, data_path, case_count, payload)。"""
    happy, negative, boundary = _build_variant_cases(scenario, prompt=prompt)
    sid = scenario["scenario_id"]
    stem = _safe_stem(sid)
    data_name = f"cases_{stem}.json"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    data_path = DATA_DIR / data_name
    payload = {
        "scenario_id": sid,
        "name": scenario.get("name"),
        "flow_file": yaml_name,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "prompt": (prompt or "").strip() or None,
        "happy": happy,
        "negative": negative,
        "boundary": boundary,
    }
    data_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    TESTS_DIR.mkdir(parents=True, exist_ok=True)
    class_name = f"TestFlow{sid.replace('-', '_')}Variants"
    prompt_comment = ""
    if prompt and prompt.strip():
        prompt_comment = f"额外指令：{prompt.strip()}"

    content = _render_variants_py(
        yaml_name=yaml_name,
        data_name=data_name,
        prompt_comment=prompt_comment,
        class_name=class_name,
        scenario_id=sid,
        has_negative=bool(negative),
        has_boundary=bool(boundary),
    )
    py_path = TESTS_DIR / f"test_flow_{stem}_variants.py"
    py_path.write_text(content, encoding="utf-8")

    count = len(happy) + len(negative) + len(boundary)
    return py_path, data_path, count, payload


def _fmt_codes(case: dict[str, Any]) -> str:
    if case.get("expected_result_codes"):
        return ",".join(str(c) for c in case["expected_result_codes"])
    if "expected_result_code" in case:
        return str(case["expected_result_code"])
    return "-"


def _fmt_payload(case: dict[str, Any]) -> str:
    parts: list[str] = []
    if case.get("json") is not None:
        parts.append("body=" + json.dumps(case["json"], ensure_ascii=False))
    if case.get("params") is not None:
        parts.append("query=" + json.dumps(case["params"], ensure_ascii=False))
    return "; ".join(parts) if parts else "-"


def _write_catalog_md(catalog: dict[str, Any], md_path: Path) -> None:
    """写入可读的完整用例清单 Markdown。"""
    lines: list[str] = [
        f"# 测试用例清单 — {catalog.get('flow_file_name')}",
        "",
        f"- 项目：`{catalog.get('project_name')}` / 版本：`{catalog.get('version')}`",
        f"- 生成时间：{catalog.get('created_at')}",
        f"- 合计：**{catalog.get('test_cases_count')}** "
        f"（正向 {catalog.get('happy_count')} / "
        f"反向 {catalog.get('negative_count')} / "
        f"边界 {catalog.get('boundary_count')}）",
        "",
        "> pytest 脚本为执行薄封装；本清单与同目录 `*_catalog.json` 含全部用例明细。",
        "",
    ]
    if catalog.get("prompt"):
        lines.extend([f"- 额外指令：{catalog['prompt']}", ""])

    for sc in catalog.get("scenarios") or []:
        sid = sc.get("scenario_id")
        lines.extend(
            [
                f"## {sid} — {sc.get('name') or ''}",
                "",
                f"正向 {len(sc.get('happy') or [])} / "
                f"反向 {len(sc.get('negative') or [])} / "
                f"边界 {len(sc.get('boundary') or [])}",
                "",
            ]
        )
        for section, title in (
            ("happy", "正向用例（Happy Path）"),
            ("negative", "反向用例（异常 / 参数校验）"),
            ("boundary", "边界值用例"),
        ):
            cases = sc.get(section) or []
            lines.append(f"### {title}")
            lines.append("")
            if not cases:
                lines.extend(["（无）", ""])
                continue
            if section == "happy":
                lines.append("| 用例编号 | 名称 | 说明 |")
                lines.append("| --- | --- | --- |")
                for c in cases:
                    desc = (c.get("description") or "").replace("\n", " ").strip() or "-"
                    lines.append(
                        f"| `{c.get('case_id')}` | {c.get('name') or '-'} | {desc} |"
                    )
            else:
                lines.append(
                    "| 用例编号 | 名称 | 方法 | 路径 | 鉴权 | 请求 | 期望 resultCode |"
                )
                lines.append("| --- | --- | --- | --- | --- | --- | --- |")
                for c in cases:
                    auth = "是" if c.get("need_auth") else (
                        "清token" if c.get("clear_auth") else "否"
                    )
                    payload = _fmt_payload(c).replace("|", "\\|")
                    lines.append(
                        f"| `{c.get('case_id')}` | {c.get('name') or '-'} | "
                        f"{c.get('method') or '-'} | `{c.get('path') or '-'}` | "
                        f"{auth} | {payload} | {_fmt_codes(c)} |"
                    )
            lines.append("")

    lines.extend(
        [
            "## 产物文件",
            "",
            "| 类型 | 路径 |",
            "| --- | --- |",
        ]
    )
    for f in catalog.get("generated_files") or []:
        lines.append(f"| 文件 | `{f}` |")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")


def _pack_zip(zip_path: Path, files: list[Path]) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in files:
            if fp.is_file():
                # zip 内保留相对 generated/ 的结构
                try:
                    arc = fp.resolve().relative_to(ROOT.resolve())
                except ValueError:
                    arc = Path(fp.name)
                zf.write(fp, arcname=str(arc).replace("\\", "/"))


def generate_testcases(
    flow_file: str,
    *,
    prompt: str | None = None,
    project_name: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """
    基于 Flow 文件生成测试用例。

    返回：
      test_cases_path（完整清单 JSON）, test_cases_count, project_name, version,
      catalog_md_path, package_zip_path, generated_files, ...
    """
    path = resolve_flow_path(flow_file)
    schema = _load_schema()
    errors = validate_file(path, schema)
    if errors:
        preview = "; ".join(errors[:5])
        more = f" 等共 {len(errors)} 项" if len(errors) > 5 else ""
        raise GenerateTestcasesError(f"Flow 校验失败: {preview}{more}")

    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise GenerateTestcasesError("Flow 根节点必须为对象")

    # 1) Happy Path：复用现有 codegen
    happy_files = codegen_pytest.codegen_file(path)

    # 2) 反向 + 边界：按场景生成
    generated_paths: list[Path] = list(happy_files)
    happy_count = 0
    negative_count = 0
    boundary_count = 0
    scenario_blocks: list[dict[str, Any]] = []

    for _, scenario, _sid in iter_scenarios_in_doc(doc, path):
        if not scenario.get("scenario_id"):
            continue
        py_path, data_path, _, payload = _write_variants(
            path.name, scenario, prompt=prompt
        )
        happy_count += len(payload.get("happy") or [])
        negative_count += len(payload.get("negative") or [])
        boundary_count += len(payload.get("boundary") or [])
        generated_paths.extend([py_path, data_path])
        scenario_blocks.append(payload)

    if not scenario_blocks:
        raise GenerateTestcasesError("未从 Flow 中解析到可生成的场景")

    # 确保 generated/tests/conftest 存在
    init = TESTS_DIR / "conftest.py"
    if not init.exists():
        init.write_text(
            '"""生成用例复用项目根 conftest；此处仅作包标记说明。"""\n',
            encoding="utf-8",
        )

    proj = (project_name or "").strip() or "default"
    ver = (version or "").strip() or "1.0.0"
    total = happy_count + negative_count + boundary_count
    created_at = datetime.now().isoformat(timespec="seconds")
    flow_stem = _safe_stem(path.stem) or "flow"

    catalog: dict[str, Any] = {
        "flow_file": str(path.resolve()),
        "flow_file_name": path.name,
        "project_name": proj,
        "version": ver,
        "created_at": created_at,
        "prompt": (prompt or "").strip() or None,
        "test_cases_count": total,
        "happy_count": happy_count,
        "negative_count": negative_count,
        "boundary_count": boundary_count,
        "scenarios": scenario_blocks,
        "all_cases": [],
        "generated_files": [],
        "note": (
            "pytest 文件为可执行薄封装；本 catalog 含全部正向/反向/边界用例明细。"
        ),
    }
    for sc in scenario_blocks:
        for key in ("happy", "negative", "boundary"):
            catalog["all_cases"].extend(sc.get(key) or [])

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    TESTS_DIR.mkdir(parents=True, exist_ok=True)
    catalog_json = DATA_DIR / f"testcases_{flow_stem}_catalog.json"
    catalog_md = TESTS_DIR / f"TESTCASES_{flow_stem}.md"
    package_zip = TESTS_DIR / f"testcases_{flow_stem}.zip"

    # 先写 catalog，再打 zip（zip 含清单 + 全部产物）
    catalog["generated_files"] = [str(p.resolve()) for p in generated_paths]
    catalog_json.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _write_catalog_md(catalog, catalog_md)

    pack_files = list(generated_paths) + [catalog_json, catalog_md]
    # 合集批量入口与单场景 Happy Path 重复，打包时去重：有单场景则不打 all_mall
    batch = TESTS_DIR / "test_flow_all_mall.py"
    has_individual_happy = any(
        p.name.startswith("test_flow_")
        and p.name != "test_flow_all_mall.py"
        and not p.name.endswith("_variants.py")
        and p.suffix == ".py"
        for p in generated_paths
    )
    if (
        is_bundle(doc)
        and batch.exists()
        and batch not in pack_files
        and not has_individual_happy
    ):
        pack_files.append(batch)
    # 执行 ZIP 时需要 Flow 与兜底数据（用例内 FLOW_PATH 相对 generated/）
    if path.is_file() and path not in pack_files:
        pack_files.append(path)
    if FALLBACKS_PATH.is_file() and FALLBACKS_PATH not in pack_files:
        pack_files.append(FALLBACKS_PATH)
    _pack_zip(package_zip, pack_files)

    catalog["generated_files"] = [str(p.resolve()) for p in pack_files] + [
        str(package_zip.resolve())
    ]
    catalog_json.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _write_catalog_md(catalog, catalog_md)

    return {
        # 主路径改为「完整用例清单」，避免下载到薄封装 py
        "test_cases_path": str(catalog_json.resolve()),
        "test_cases_count": total,
        "project_name": proj,
        "version": ver,
        "flow_file": str(path.resolve()),
        "flow_file_name": path.name,
        "created_at": created_at,
        "generated_files": catalog["generated_files"],
        "happy_count": happy_count,
        "negative_count": negative_count,
        "boundary_count": boundary_count,
        "prompt": (prompt or "").strip() or None,
        "catalog_md_path": str(catalog_md.resolve()),
        "package_zip_path": str(package_zip.resolve()),
        "catalog_json_name": catalog_json.name,
        "catalog_md_name": catalog_md.name,
        "package_zip_name": package_zip.name,
    }


def main() -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="基于 Flow 生成 pytest 用例")
    parser.add_argument("flow_file", help="Flow YAML 路径")
    parser.add_argument("--prompt", default=None)
    parser.add_argument("--project-name", default=None)
    parser.add_argument("--version", default=None)
    args = parser.parse_args()
    try:
        result = generate_testcases(
            args.flow_file,
            prompt=args.prompt,
            project_name=args.project_name,
            version=args.version,
        )
    except GenerateTestcasesError as exc:
        print(f"[FAIL] {exc}")
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""
Extract testable items from PRD module bodies (generic, not product-specific).

Items drive: scenario checklist injection, trim budget, retention scoring, fallbacks,
and checkpoint reports.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

_MODULE_PREFIX_RE = re.compile(r"^(\d+\.\d+)")
_QUOTE_RE = re.compile(
    r"[「『]([^」』]{2,80})[」』]|"
    r'"([^"]{2,80})"|'
    r"'([^']{2,80})'"
)
_THRESHOLD_RES: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"(\d+)\s*\+"), "阈值 {}+"),
    (re.compile(r"(\d+)\s*秒"), "时限 {} 秒"),
    (re.compile(r"(\d+)\s*ms", re.I), "时限 {} ms"),
    (re.compile(r"每页\s*(\d+)"), "分页每页 {}"),
    (re.compile(r"最多\s*(\d+)"), "上限最多 {}"),
    (re.compile(r"不超过\s*(\d+)"), "上限不超过 {}"),
    (re.compile(r"至少\s*(\d+)"), "下限至少 {}"),
]
_DOMAIN_SIGNAL_STOPWORDS = frozenset(
    {
        "用户",
        "页面",
        "功能",
        "操作",
        "场景",
        "系统",
        "模块",
        "说明",
        "描述",
        "支持",
        "进行",
        "可以",
        "需要",
        "如果",
        "当用户",
    }
)
_AUTH_FORM_HINTS = re.compile(
    r"登录页|注册页|验证码|密码长度|账号或密码|手机号已注册|邮箱已注册|账号已存在|切换至.?登录|切换至.?注册",
    re.I,
)
_TABLE_ROW_RE = re.compile(r"^\|(.+)\|$")
_FLOW_SECTION_RE = re.compile(r"用户流程|操作流程|主流程|流程说明", re.I)
_EXCEPTION_SECTION_RE = re.compile(r"异常|错误提示|失败场景", re.I)
_RULES_SECTION_RE = re.compile(r"业务规则|规则说明|功能规则", re.I)
_FLOW_ITEM_RE = re.compile(r"^[-*]\s*\*\*(.+?)\*\*[：:]")
_FLOW_STEP_RE = re.compile(r"^(\d+)\.\s+(.+)")
_PERSONA_LINE_RE = re.compile(r"(游客|未登录|已登录|无需登录|须登录|登录态)", re.I)


@dataclass
class PrdTestableItem:
    """One verifiable requirement slice from PRD text."""

    item_id: str
    module_prefix: str
    title: str
    keywords: List[str] = field(default_factory=list)
    literals: List[str] = field(default_factory=list)
    priority: str = "P1"
    source: str = "rule"

    def keyword_set(self) -> List[str]:
        out: List[str] = []
        seen: set = set()
        for token in list(self.literals) + list(self.keywords) + [self.title]:
            t = (token or "").strip()
            if len(t) < 2 or t in seen:
                continue
            seen.add(t)
            out.append(t)
        return out


def module_prefix_from_title(title: str) -> Optional[str]:
    m = _MODULE_PREFIX_RE.match((title or "").strip())
    return m.group(1) if m else None


def _extract_quoted_literals(text: str) -> List[str]:
    out: List[str] = []
    for m in _QUOTE_RE.finditer(text or ""):
        literal = next((g for g in m.groups() if g), None)
        if literal and len(literal) >= 2:
            out.append(literal)
    return out


def _dedupe_strings(values: Sequence[str], *, max_len: int = 80) -> List[str]:
    out: List[str] = []
    seen: set = set()
    for v in values:
        t = re.sub(r"\s+", " ", (v or "").strip())[:max_len]
        if len(t) < 2 or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


def _keywords_from_text(text: str, *, literals: Sequence[str]) -> List[str]:
    keys = list(literals)
    # Chinese phrases (4+ chars) and ascii tokens
    for m in re.finditer(r"[\u4e00-\u9fff]{4,24}", text):
        keys.append(m.group(0))
    for m in re.finditer(r"[A-Za-z][A-Za-z0-9_+]{2,}", text):
        keys.append(m.group(0))
    if len(text) <= 40:
        keys.append(text.strip())
    return _dedupe_strings(keys, max_len=48)[:8]


def _guess_priority(title: str, source: str, body: str) -> str:
    blob = f"{title} {body}"
    if source == "exception" or re.search(r"异常|失败|错误|无权限|过期|繁忙", title):
        return "P0" if re.search(r"无法|禁止|须|必须|过期|失败", blob) else "P1"
    if source == "flow" or re.search(r"主流程|默认|提交|登录", title):
        return "P0"
    if re.search(r"边界|阈值|可选|如有", title):
        return "P1"
    return "P1"


def extract_testable_items_from_module(
    module_title: str,
    body: str,
    *,
    max_items: int = 24,
) -> List[PrdTestableItem]:
    """
    Parse a single PRD module body into testable items (tables, quotes, flows, bullets).
    """
    prefix = module_prefix_from_title(module_title) or "0.0"
    if not (body or "").strip():
        return []

    items: List[PrdTestableItem] = []
    seen_titles: set = set()
    counter = 0

    def add_item(
        title: str,
        *,
        literals: Optional[Sequence[str]] = None,
        source: str = "rule",
        extra_keywords: Optional[Sequence[str]] = None,
        priority: Optional[str] = None,
    ) -> None:
        nonlocal counter
        if len(items) >= max_items:
            return
        title = re.sub(r"\s+", " ", (title or "").strip())[:72]
        if len(title) < 2 or title in seen_titles:
            return
        seen_titles.add(title)
        counter += 1
        lits = _dedupe_strings(list(literals or []))
        kws = _keywords_from_text(title, literals=lits)
        if extra_keywords:
            kws = _dedupe_strings(list(kws) + list(extra_keywords))[:10]
        prio = priority or _guess_priority(title, source, body)
        items.append(
            PrdTestableItem(
                item_id=f"{prefix}-{counter:02d}",
                module_prefix=prefix,
                title=title,
                keywords=kws,
                literals=lits,
                priority=prio,
                source=source,
            )
        )

    in_flow = in_exception = in_rules = False

    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue

        if line.startswith("#"):
            bare = re.sub(r"^#+\s*", "", line)
            in_flow = bool(_FLOW_SECTION_RE.search(bare))
            in_exception = bool(_EXCEPTION_SECTION_RE.search(bare))
            in_rules = bool(_RULES_SECTION_RE.search(bare))
            if line.startswith("####") and not (in_flow or in_exception or in_rules):
                in_flow = in_exception = in_rules = False
            continue

        for literal in _extract_quoted_literals(line):
            short = literal[:36] + ("…" if len(literal) > 36 else "")
            add_item(
                f"文案：{short}",
                literals=[literal],
                source="quote",
                priority="P0" if re.search(r"失败|错误|无法|过期|繁忙|请先", literal) else "P1",
            )

        for pat, label in _THRESHOLD_RES:
            m = pat.search(line)
            if m:
                token = label.format(m.group(1))
                add_item(
                    token,
                    literals=[m.group(0)],
                    source="threshold",
                    priority="P1",
                )

        if in_exception and _TABLE_ROW_RE.match(line):
            if re.match(r"^\|\s*[-:]+\s*\|", line):
                continue
            cols = [c.strip() for c in line.strip("|").split("|") if c.strip()]
            if not cols or cols[0] in ("场景", "------", "说明"):
                continue
            scene = cols[0]
            lits: List[str] = []
            for c in cols[1:]:
                lits.extend(_extract_quoted_literals(c))
                lits.extend(re.findall(r"[「『]([^」』]+)[」』]", c))
            add_item(f"异常：{scene}", literals=lits, source="exception")
            continue

        if _TABLE_ROW_RE.match(line) and not re.match(r"^\|\s*[-:]+\s*\|", line):
            cols = [c.strip() for c in line.strip("|").split("|") if c.strip()]
            if cols and cols[0] not in ("场景", "------", "说明", "字段", "元素"):
                row_lits: List[str] = []
                for c in cols:
                    row_lits.extend(_extract_quoted_literals(c))
                add_item(
                    f"表格：{cols[0][:48]}",
                    literals=row_lits or [cols[0][:32]],
                    source="table",
                )
            continue

        if in_flow:
            m = _FLOW_ITEM_RE.match(line)
            if m:
                add_item(m.group(1), source="flow")
                continue
            m = _FLOW_STEP_RE.match(line)
            if m and len(m.group(2)) <= 60:
                add_item(m.group(2)[:60], source="flow")
                continue

        if line.startswith("- **") and "：" in line:
            m = re.match(r"^-\s*\*\*(.+?)\*\*[：:]\s*(.+)", line)
            if m:
                title, desc = m.group(1), m.group(2)
                lits = _extract_quoted_literals(desc)
                flat = re.sub(r"[「」\"'“”]", "", desc)
                add_item(title, literals=lits or [flat[:40]], source="bullet")

        if line.startswith("- ") and not line.startswith("- **"):
            plain = re.sub(r"^[-*]\s*", "", line)
            if len(plain) >= 6 and re.search(
                r"须|必须|应|不得|支持|显示|跳转|校验|默认|为空|分页|排序", plain
            ):
                lits = _extract_quoted_literals(plain)
                add_item(plain[:70], literals=lits, source="rule")

        if in_rules and len(line) >= 6:
            plain = re.sub(r"^[-*]\s*", "", line)
            if re.search(r"\d|须|必须|每页|不超过|至少", plain):
                add_item(plain[:70], source="rule")

    # Persona / login gate from module body (generic)
    if _PERSONA_LINE_RE.search(body):
        if not any("游客" in it.title or "未登录" in it.title for it in items):
            add_item("未登录/游客角色校验", source="persona", priority="P1")

    return items[:max_items]


def _signals_from_module_body(
    body: str,
    *,
    module_title: str = "",
    max_signals: int = 12,
) -> List[str]:
    """Derive domain signals from a single PRD module body (product-agnostic)."""
    if not (body or "").strip():
        return []
    signals: List[str] = []
    for lit in _extract_quoted_literals(body):
        if len(lit) >= 2:
            signals.append(lit)
    for item in extract_testable_items_from_module(
        module_title or "模块", body, max_items=8
    ):
        signals.extend(item.literals[:2])
        if 3 <= len(item.title) <= 24:
            signals.append(item.title)
    for m in re.finditer(r"[\u4e00-\u9fff]{4,12}", body):
        phrase = m.group(0)
        if phrase not in _DOMAIN_SIGNAL_STOPWORDS:
            signals.append(phrase)
    for m in re.finditer(r"[\u4e00-\u9fff]{2,8}页", body):
        signals.append(m.group(0))
    return _dedupe_strings(signals, max_len=48)[:max_signals]


def build_prd_domain_signal_index(
    feature_desc_map: Dict[str, str],
    *,
    max_signals_per_module: int = 12,
) -> Dict[str, List[str]]:
    """Build module-prefix → domain signals from PRD bodies (replaces static product dicts)."""
    index: Dict[str, List[str]] = {}
    for title, body in (feature_desc_map or {}).items():
        prefix = module_prefix_from_title(title)
        if not prefix:
            continue
        signals = _signals_from_module_body(
            body, module_title=title, max_signals=max_signals_per_module
        )
        if signals:
            index[prefix] = signals
    return index


def build_prd_exclusive_terms_index(
    feature_desc_map: Dict[str, str],
    *,
    min_term_len: int = 4,
) -> Dict[str, List[str]]:
    """
    Terms that appear in quoted literals of one module only → exclusive to that module.
    Used for cross-module misplacement detection without hardcoded product vocabulary.
    """
    prefix_literals: Dict[str, Set[str]] = {}
    for title, body in (feature_desc_map or {}).items():
        prefix = module_prefix_from_title(title)
        if not prefix:
            continue
        lits = set(_extract_quoted_literals(body or ""))
        for item in extract_testable_items_from_module(title, body or "", max_items=16):
            lits.update(item.literals)
        prefix_literals[prefix] = {t for t in lits if len(t) >= min_term_len}

    exclusive: Dict[str, List[str]] = {}
    all_terms: Dict[str, List[str]] = {}
    for prefix, lits in prefix_literals.items():
        for lit in lits:
            all_terms.setdefault(lit, []).append(prefix)

    for term, owners in all_terms.items():
        if len(owners) == 1:
            exclusive.setdefault(owners[0], []).append(term)

    # Auth/form phrases that only one module mentions
    for title, body in (feature_desc_map or {}).items():
        prefix = module_prefix_from_title(title)
        if not prefix or not _AUTH_FORM_HINTS.search(body or ""):
            continue
        for m in _AUTH_FORM_HINTS.finditer(body or ""):
            phrase = m.group(0)
            if len(phrase) >= min_term_len:
                exclusive.setdefault(prefix, []).append(phrase)

    for prefix in exclusive:
        exclusive[prefix] = _dedupe_strings(exclusive[prefix], max_len=64)[:24]
    return exclusive


def detect_auth_module_prefixes(exclusive_index: Dict[str, List[str]]) -> Set[str]:
    """Modules that own auth/form exclusive terms."""
    auth_modules: Set[str] = set()
    for prefix, terms in (exclusive_index or {}).items():
        if any(_AUTH_FORM_HINTS.search(t) for t in terms):
            auth_modules.add(prefix)
    return auth_modules


def build_prd_item_index(
    prd_content: str,
    *,
    module_titles: Optional[Sequence[str]] = None,
    title_bodies: Optional[Dict[str, str]] = None,
) -> Dict[str, List[PrdTestableItem]]:
    """prefix → items extracted from PRD module bodies."""
    from src.utils.prd_normalizer import extract_prd_business_modules

    index: Dict[str, List[PrdTestableItem]] = {}
    pairs: List[Tuple[str, str]] = []
    if title_bodies:
        pairs = list(title_bodies.items())
    else:
        pairs = extract_prd_business_modules(prd_content)

    for title, body in pairs:
        if module_titles:
            allowed = {module_prefix_from_title(t) for t in module_titles}
            p = module_prefix_from_title(title)
            if p and p not in allowed and title not in module_titles:
                continue
        p = module_prefix_from_title(title) or title
        index[p] = extract_testable_items_from_module(title, body)
    return index


def items_for_section(section_title: str, item_index: Dict[str, List[PrdTestableItem]]) -> List[PrdTestableItem]:
    p = module_prefix_from_title(section_title)
    if p and p in item_index:
        return item_index[p]
    return []


def compute_trim_budget_from_items(
    item_count: int,
    *,
    base: int = 2,
    per_item: int = 1,
    max_module_total: int = 25,
    max_p0_ratio: float = 0.45,
    min_total_floor: int = 3,
) -> Tuple[int, int, int]:
    """
    Module trim budget tied to extracted PRD item count (not a fixed 8).
    """
    n = max(1, item_count)
    max_total = min(max_module_total, max(min_total_floor, base + n * per_item))
    p0_items = sum(1 for _ in range(n))  # upper bound
    max_p0 = min(max_total, max(1, min(n, int(max_total * max_p0_ratio) + 1)))
    max_p1 = max(0, max_total - max_p0)
    return max_p0, max_p1, max_total


def compute_module_min_total(item_count: int, max_total: int) -> int:
    """Keep up to one case per item, capped by module budget."""
    if item_count <= 0:
        return 1
    return min(item_count, max_total)


def score_case_item_coverage(
    block: str,
    items: Sequence[PrdTestableItem],
    *,
    bonus_per_item: float = 16.0,
) -> float:
    """Ranking bonus: covering more distinct PRD items wins retention."""
    if not items or not block:
        return 0.0
    text = block
    lower = text.lower()
    score = 0.0
    for item in items:
        hit = False
        for kw in item.keyword_set():
            if len(kw) < 2:
                continue
            if kw.lower() in lower or kw in text:
                hit = True
                break
        if hit:
            score += bonus_per_item
            if item.priority == "P0":
                score += 4.0
    return score


def case_covers_item(block: str, item: PrdTestableItem) -> bool:
    lower = (block or "").lower()
    for kw in item.keyword_set():
        if len(kw) < 2:
            continue
        if kw.lower() in lower or kw in block:
            return True
    return False


def select_cases_for_item_coverage(
    blocks: List[str],
    items: Sequence[PrdTestableItem],
    max_total: int,
    *,
    section_title: str = "",
    module_desc: str = "",
    base_score_fn=None,
) -> List[str]:
    """
    Pick cases: first reserve best match per PRD item, then fill by score up to max_total.
    """
    if not blocks:
        return []
    if base_score_fn is None:
        from src.utils.case_domain_guard import score_case_for_retention
        from src.utils.case_scenario_guard import score_case_scenario_quality

        def base_score_fn(b: str) -> float:
            return score_case_for_retention(b, section_title, module_desc) + score_case_scenario_quality(
                b,
            )

    scored = [(base_score_fn(b) + score_case_item_coverage(b, items), i, b) for i, b in enumerate(blocks)]
    scored.sort(key=lambda x: (-x[0], x[1]))

    kept: List[str] = []
    kept_ids: set = set()

    for item in items:
        if len(kept) >= max_total:
            break
        best = None
        best_score = -1.0
        for score, _, block in scored:
            if id(block) in kept_ids:
                continue
            if case_covers_item(block, item):
                if score > best_score:
                    best_score = score
                    best = block
        if best is not None:
            kept.append(best)
            kept_ids.add(id(best))

    for score, _, block in scored:
        if len(kept) >= max_total:
            break
        if id(block) in kept_ids:
            continue
        kept.append(block)
        kept_ids.add(id(block))

    return kept


def synthesize_cases_from_items(
    section_title: str,
    items: Sequence[PrdTestableItem],
    *,
    max_cases: Optional[int] = None,
) -> List[str]:
    """Minimal case blocks from PRD items (fallback when module has no LLM cases)."""
    from src.utils.global_module_guard import build_fallback_case_block

    blocks: List[str] = []
    safe = re.sub(r"[^\w\u4e00-\u9fff]+", "_", section_title)[:24]
    limit = max_cases if max_cases is not None else len(items)
    for idx, item in enumerate(items[:limit], 1):
        literal = item.literals[0] if item.literals else item.title
        steps = f"1. 按 PRD 触发场景：{item.title}"
        expected = literal if literal else item.title
        cid = f"{safe}_prd_{item.item_id}"
        blocks.append(
            build_fallback_case_block(
                section_title,
                case_id=cid,
                priority=item.priority,
                scenario=item.title,
                steps=steps,
                expected=expected,
            )
        )
    return blocks


def extract_checkpoints_from_prd(
    prd_content: str,
    *,
    cross_sections: Optional[Sequence[str]] = None,
) -> List[Tuple[str, str, str, List[str], bool]]:
    """
    Build checkpoint tuples compatible with prd_checkpoint_report.evaluate_checkpoints.
    (module, checkpoint_id, requirement, keywords_any, strict_all)
    """
    from src.utils.prd_normalizer import extract_prd_business_modules

    rows: List[Tuple[str, str, str, List[str], bool]] = []
    for title, body in extract_prd_business_modules(
        prd_content, include_sections=list(cross_sections) if cross_sections else None
    ):
        mod = module_prefix_from_title(title) or ""
        for item in extract_testable_items_from_module(title, body):
            kws = item.keyword_set()[:6]
            if not kws:
                continue
            rows.append((mod, item.item_id, item.title, kws, False))
    return rows


__all__ = [
    "PrdTestableItem",
    "extract_testable_items_from_module",
    "build_prd_domain_signal_index",
    "build_prd_exclusive_terms_index",
    "detect_auth_module_prefixes",
    "build_prd_item_index",
    "items_for_section",
    "compute_trim_budget_from_items",
    "compute_module_min_total",
    "score_case_item_coverage",
    "case_covers_item",
    "select_cases_for_item_coverage",
    "synthesize_cases_from_items",
    "extract_checkpoints_from_prd",
    "module_prefix_from_title",
]

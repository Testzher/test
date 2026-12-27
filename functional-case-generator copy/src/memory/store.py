"""本地 YAML 记忆存储与生命周期管理。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

DEFAULT_MEMORY_FILES = {
    "module_case_patterns": "module_case_patterns.yaml",
    "dependency_chain_patterns": "dependency_chain_patterns.yaml",
    "generation_patterns": "generation_patterns.yaml",
    "failure_cases": "failure_cases.yaml",
    "case_adoption_feedback": "case_adoption_feedback.yaml",
    "kb_adoption_feedback": "kb_adoption_feedback.yaml",
}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, dict) else {}


def _save_yaml(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, default_flow_style=False)


class MemoryStore:
    """读写 memory/ 下四类 YAML 文件。"""

    def __init__(self, memory_dir: Path) -> None:
        self.memory_dir = Path(memory_dir)

    def path_for(self, key: str) -> Path:
        filename = DEFAULT_MEMORY_FILES.get(key, f"{key}.yaml")
        return self.memory_dir / filename

    def load(self, key: str) -> Dict[str, Any]:
        return _load_yaml(self.path_for(key))

    def save(self, key: str, data: Dict[str, Any]) -> None:
        _save_yaml(self.path_for(key), data)

    # --- generation_patterns ---

    def list_generation_patterns(self, *, include_suppressed: bool = False) -> List[Dict[str, Any]]:
        data = self.load("generation_patterns")
        patterns = data.get("patterns") or []
        out: List[Dict[str, Any]] = []
        for p in patterns:
            if not isinstance(p, dict):
                continue
            if p.get("deprecated"):
                continue
            if not include_suppressed and p.get("suppressed"):
                continue
            out.append(p)
        return out

    def upsert_generation_pattern(
        self,
        rule_id: str,
        *,
        description: str,
        correct_example: str = "",
        wrong_example: str = "",
        note: str = "",
        source: str = "",
        module: str = "",
    ) -> None:
        data = self.load("generation_patterns")
        patterns: List[Dict[str, Any]] = list(data.get("patterns") or [])
        existing = next((p for p in patterns if p.get("rule_id") == rule_id), None)
        if existing:
            existing["description"] = description or existing.get("description", "")
            if correct_example:
                existing["correct_example"] = correct_example
            if wrong_example:
                existing["wrong_example"] = wrong_example
            if note:
                existing["note"] = note
            if module:
                existing["module"] = module
            existing["last_verified"] = _now_iso()
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
            if source:
                existing["source"] = source
        else:
            patterns.append({
                "rule_id": rule_id,
                "description": description,
                "correct_example": correct_example,
                "wrong_example": wrong_example,
                "note": note,
                "module": module,
                "source": source or f"extract:{_now_iso()}",
                "last_verified": _now_iso(),
                "verify_count": 1,
                "fail_count": 0,
            })
        data["patterns"] = patterns
        self.save("generation_patterns", data)

    # --- failure_cases ---

    def list_failure_cases(self, *, include_suppressed: bool = False) -> List[Dict[str, Any]]:
        data = self.load("failure_cases")
        cases = data.get("cases") or []
        out: List[Dict[str, Any]] = []
        for c in cases:
            if not isinstance(c, dict):
                continue
            if c.get("deprecated"):
                continue
            if not include_suppressed and c.get("suppressed"):
                continue
            out.append(c)
        return out

    def upsert_failure_case(
        self,
        case_id: str,
        *,
        context: str,
        what_wrong: str,
        why_wrong: str = "",
        how_fixed: str = "",
        linked_rule: str = "",
        module: str = "",
        source: str = "",
    ) -> None:
        data = self.load("failure_cases")
        cases: List[Dict[str, Any]] = list(data.get("cases") or [])
        existing = next((c for c in cases if c.get("case_id") == case_id), None)
        payload = {
            "case_id": case_id,
            "timestamp": _now_iso(),
            "context": context,
            "what_wrong": what_wrong,
            "why_wrong": why_wrong,
            "how_fixed": how_fixed,
            "linked_rule": linked_rule,
            "module": module,
            "source": source or f"extract:{_now_iso()}",
            "verify_count": 1,
            "fail_count": 0,
        }
        if existing:
            existing.update({k: v for k, v in payload.items() if v})
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
        else:
            cases.append(payload)
        data["cases"] = cases
        self.save("failure_cases", data)

    # --- module_case_patterns ---

    def list_module_patterns(self) -> List[Dict[str, Any]]:
        data = self.load("module_case_patterns")
        return [p for p in (data.get("patterns") or []) if isinstance(p, dict) and not p.get("deprecated")]

    def upsert_module_pattern(
        self,
        module: str,
        *,
        case_id: str,
        summary: str,
        steps_snippet: str = "",
        expected_snippet: str = "",
        source: str = "",
    ) -> None:
        data = self.load("module_case_patterns")
        patterns: List[Dict[str, Any]] = list(data.get("patterns") or [])
        pattern_id = f"{module}::{case_id}"
        existing = next((p for p in patterns if p.get("pattern_id") == pattern_id), None)
        payload = {
            "pattern_id": pattern_id,
            "module": module,
            "case_id": case_id,
            "summary": summary,
            "steps_snippet": steps_snippet,
            "expected_snippet": expected_snippet,
            "source": source or f"ingest:{_now_iso()}",
            "last_verified": _now_iso(),
            "verify_count": 1,
            "fail_count": 0,
        }
        if existing:
            existing.update({k: v for k, v in payload.items() if v})
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
        else:
            patterns.append(payload)
        data["patterns"] = patterns
        self.save("module_case_patterns", data)

    # --- dependency_chain_patterns ---

    def list_chain_patterns(self) -> List[Dict[str, Any]]:
        data = self.load("dependency_chain_patterns")
        return [p for p in (data.get("patterns") or []) if isinstance(p, dict) and not p.get("deprecated")]

    def upsert_chain_pattern(
        self,
        pattern_id: str,
        *,
        pattern_name: str,
        description: str,
        steps: List[str],
        module: str = "",
        source: str = "",
    ) -> None:
        data = self.load("dependency_chain_patterns")
        patterns: List[Dict[str, Any]] = list(data.get("patterns") or [])
        existing = next((p for p in patterns if p.get("pattern_id") == pattern_id), None)
        payload = {
            "pattern_id": pattern_id,
            "pattern_name": pattern_name,
            "description": description,
            "steps": steps,
            "module": module,
            "source": source or f"extract:{_now_iso()}",
            "last_verified": _now_iso(),
            "verify_count": 1,
            "fail_count": 0,
        }
        if existing:
            existing.update({k: v for k, v in payload.items() if v})
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
        else:
            patterns.append(payload)
        data["patterns"] = patterns
        self.save("dependency_chain_patterns", data)

    # --- case_adoption_feedback ---

    def list_case_adoption_positive(self) -> List[Dict[str, Any]]:
        data = self.load("case_adoption_feedback")
        return [
            e for e in (data.get("positive") or [])
            if isinstance(e, dict) and not e.get("deprecated")
        ]

    def list_case_adoption_negative(self) -> List[Dict[str, Any]]:
        data = self.load("case_adoption_feedback")
        return [
            e for e in (data.get("negative") or [])
            if isinstance(e, dict) and not e.get("deprecated") and not e.get("suppressed")
        ]

    def upsert_case_adoption_positive(
        self,
        feedback_id: str,
        *,
        case_id: str,
        module: str,
        reason: str = "",
        source_run: str = "",
    ) -> None:
        data = self.load("case_adoption_feedback")
        items: List[Dict[str, Any]] = list(data.get("positive") or [])
        existing = next((e for e in items if e.get("feedback_id") == feedback_id), None)
        payload = {
            "feedback_id": feedback_id,
            "case_id": case_id,
            "module": module,
            "reason": reason,
            "source_run": source_run,
            "last_verified": _now_iso(),
            "verify_count": 1,
        }
        if existing:
            existing.update({k: v for k, v in payload.items() if v})
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
        else:
            items.append(payload)
        data["positive"] = items
        self.save("case_adoption_feedback", data)

    def upsert_case_adoption_negative(
        self,
        feedback_id: str,
        *,
        case_id: str,
        module: str,
        reason: str = "",
        what_wrong: str = "",
        linked_rule: str = "",
    ) -> None:
        data = self.load("case_adoption_feedback")
        items: List[Dict[str, Any]] = list(data.get("negative") or [])
        existing = next((e for e in items if e.get("feedback_id") == feedback_id), None)
        payload = {
            "feedback_id": feedback_id,
            "case_id": case_id,
            "module": module,
            "reason": reason,
            "what_wrong": what_wrong,
            "linked_rule": linked_rule,
            "last_verified": _now_iso(),
            "verify_count": 1,
        }
        if existing:
            existing.update({k: v for k, v in payload.items() if v})
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
        else:
            items.append(payload)
        data["negative"] = items
        self.save("case_adoption_feedback", data)

    # --- kb_adoption_feedback ---

    def list_kb_adoption_positive(
        self,
        *,
        category: str = "",
        query: str = "",
    ) -> List[Dict[str, Any]]:
        data = self.load("kb_adoption_feedback")
        out: List[Dict[str, Any]] = []
        for e in data.get("positive") or []:
            if not isinstance(e, dict) or e.get("deprecated"):
                continue
            if category and e.get("category") and e.get("category") != category:
                continue
            if query and e.get("query") and not _kb_query_matches(query, e.get("query", "")):
                continue
            out.append(e)
        return out

    def list_kb_adoption_negative(
        self,
        *,
        category: str = "",
        query: str = "",
    ) -> List[Dict[str, Any]]:
        data = self.load("kb_adoption_feedback")
        out: List[Dict[str, Any]] = []
        for e in data.get("negative") or []:
            if not isinstance(e, dict) or e.get("deprecated"):
                continue
            if category and e.get("category") and e.get("category") != category:
                continue
            if query and e.get("query") and not _kb_query_matches(query, e.get("query", "")):
                continue
            out.append(e)
        return out

    def list_suppressed_kb_sources(
        self,
        *,
        category: str = "",
        query: str = "",
    ) -> List[str]:
        sources: List[str] = []
        for e in self.list_kb_adoption_negative(category=category, query=query):
            if e.get("suppress") and e.get("kb_source"):
                sources.append(str(e["kb_source"]))
        return sources

    def upsert_kb_adoption_positive(
        self,
        feedback_id: str,
        *,
        category: str,
        query: str,
        kb_source: str = "",
        snippet_preview: str = "",
        reason: str = "",
    ) -> None:
        data = self.load("kb_adoption_feedback")
        items: List[Dict[str, Any]] = list(data.get("positive") or [])
        existing = next((e for e in items if e.get("feedback_id") == feedback_id), None)
        payload = {
            "feedback_id": feedback_id,
            "category": category,
            "query": query,
            "kb_source": kb_source,
            "snippet_preview": snippet_preview[:200],
            "reason": reason,
            "last_verified": _now_iso(),
            "verify_count": 1,
        }
        if existing:
            existing.update({k: v for k, v in payload.items() if v})
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
        else:
            items.append(payload)
        data["positive"] = items
        self.save("kb_adoption_feedback", data)

    def upsert_kb_adoption_negative(
        self,
        feedback_id: str,
        *,
        category: str,
        query: str,
        kb_source: str = "",
        what_wrong: str = "",
        how_avoid: str = "",
        suppress: bool = False,
    ) -> None:
        data = self.load("kb_adoption_feedback")
        items: List[Dict[str, Any]] = list(data.get("negative") or [])
        existing = next((e for e in items if e.get("feedback_id") == feedback_id), None)
        payload = {
            "feedback_id": feedback_id,
            "category": category,
            "query": query,
            "kb_source": kb_source,
            "what_wrong": what_wrong,
            "how_avoid": how_avoid,
            "suppress": suppress,
            "last_verified": _now_iso(),
            "verify_count": 1,
        }
        if existing:
            existing.update({k: v for k, v in payload.items() if v})
            existing["verify_count"] = int(existing.get("verify_count", 0)) + 1
        else:
            items.append(payload)
        data["negative"] = items
        self.save("kb_adoption_feedback", data)


def _kb_query_matches(current: str, stored: str) -> bool:
    a = (current or "").strip().lower()
    b = (stored or "").strip().lower()
    if not a or not b:
        return True
    return a == b or a.startswith(b) or b.startswith(a)


def resolve_memory_dir(project_root: Optional[Path] = None, memory_dir_setting: str = "memory") -> Path:
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[2]
    p = Path(memory_dir_setting)
    return p if p.is_absolute() else root / p

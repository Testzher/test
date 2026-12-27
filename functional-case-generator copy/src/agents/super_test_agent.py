"""功能用例生成 Agent：封装 CaseGenerator 与可选知识库检索。"""

from __future__ import annotations

import os
import time
from typing import Any, Dict, Optional, Tuple

import requests

from src.generation.case_generator import CaseGenerator
from src.memory.injector import build_memory_block
from src.utils.config import load_settings, resolve_config_value


class SuperTestAgent:
    def __init__(self) -> None:
        self.generator = CaseGenerator()
        self._kb_cache: Dict[str, Tuple[str, str]] = {}

    def clear_kb_cache(self) -> None:
        self._kb_cache.clear()

    def _query_kb(self, category: str, query: str) -> Tuple[str, str]:
        cache_key = f"{category}::{query}"
        if cache_key in self._kb_cache:
            return self._kb_cache[cache_key]

        kb_cfg = load_settings().get("knowledge_base", {}) or {}
        url = resolve_config_value(
            kb_cfg.get("retrieve_url_env"),
            kb_cfg.get("default_url"),
        )
        if not url:
            return "", ""

        timeout = float(
            os.getenv(
                kb_cfg.get("timeout_env", "KB_TIMEOUT") or "KB_TIMEOUT",
                kb_cfg.get("default_timeout_sec", 120),
            )
        )
        token = resolve_config_value(
            kb_cfg.get("api_token_env"),
            os.getenv("KB_API_TOKEN"),
        )
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        payload = {
            "query": query,
            "category": category,
            "category_path": kb_cfg.get("category_path", category),
            "embed_model": kb_cfg.get("default_embed_model", "bge-large"),
            "llm_model": kb_cfg.get("default_llm_model", ""),
            "k": kb_cfg.get("default_k", 5),
            "similarity_threshold": kb_cfg.get("default_similarity_threshold", 0.6),
        }
        if kb_cfg.get("adopted_only"):
            payload["adopted_only"] = True
        adoption_status = kb_cfg.get("adoption_status")
        if adoption_status:
            payload["adoption_status"] = adoption_status
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            answer = str(data.get("answer") or data.get("content") or "").strip()
            context = str(data.get("context") or data.get("source") or category).strip()
            if not answer:
                answer, context = "", "(未检索到相关内容)"
            from src.memory.kb_filter import filter_kb_by_suppressed_sources
            answer, context = filter_kb_by_suppressed_sources(
                answer, context, category=category or "", query=query
            )
            self._kb_cache[cache_key] = (answer, context)
            return answer, context
        except Exception as exc:
            print(f"⚠️ 知识库检索失败: {exc}")
            return "", "(未检索到相关内容)"

    def run(
        self,
        user_query: str,
        content: str = "",
        reference_content: str = "",
        category: Optional[str] = None,
        prd_path: Optional[str] = None,
        usecase_path: Optional[str] = None,
        use_knowledge_base: bool = False,
        scenario_plan: str = "",
        max_cases_p0: Optional[int] = None,
        max_cases_p1: Optional[int] = None,
        max_cases_total: Optional[int] = None,
        test_point_plan: str = "",
        **_: Any,
    ) -> Dict[str, Any]:
        gen_start = time.time()
        answer, context = "", ""
        if use_knowledge_base and category:
            answer, context = self._query_kb(category, user_query)

        memory_block = build_memory_block(user_query, category=category or "")

        test_cases = self.generator.generate_cases(
            answer=answer,
            context=context,
            content=content,
            reference_content=reference_content,
            scenario_plan=scenario_plan,
            max_cases_p0=max_cases_p0,
            max_cases_p1=max_cases_p1,
            max_cases_total=max_cases_total,
            memory_block=memory_block,
            test_point_plan=test_point_plan,
        )
        gen_elapsed = time.time() - gen_start
        return {
            "test_cases": test_cases,
            "gen_elapsed": gen_elapsed,
            "gen_start_time": gen_start,
        }

    def close(self) -> None:
        if hasattr(self.generator, "close"):
            self.generator.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

import time
import threading
from typing import Any

from src.generation.case_generator import CaseGenerator
from src.retrieval.knowledge_base import KnowledgeBase
from src.utils.config import load_settings


class SuperTestAgent:
    """Test case generation agent."""

    def __init__(self) -> None:
        self.kb = KnowledgeBase()
        self.generator = CaseGenerator()
        settings = load_settings()
        generation_settings = settings.get("test_case_generation", {})
        self.kb_cache_enabled = bool(generation_settings.get("kb_cache_enabled", True))
        self.kb_cache_max_size = int(generation_settings.get("kb_cache_max_size", 256))
        self._kb_cache = {}
        self._kb_cache_lock = threading.Lock()

    def close(self) -> None:
        """关闭资源，释放 HTTP 客户端连接"""
        self.clear_kb_cache()
        if self.generator:
            self.generator.close()

    def clear_kb_cache(self) -> None:
        """清空会话级知识库缓存，降低长 PRD 多模块生成时的峰值内存。"""
        with self._kb_cache_lock:
            self._kb_cache.clear()

    def run(self, user_query: str, content: str = "",
                        reference_content: str = "",
                        category: str = "",
                        prd_path: str = "",
                        usecase_path: str = "",
                        use_knowledge_base: bool = False,
                        **kwargs: Any) -> str:
        """Main entry for generating test cases."""
        retrieval_mode = kwargs.pop("retrieval_mode", "merged")  # merged | separate
        
        # 如果禁用知识库，直接使用空内容
        if not use_knowledge_base:
            print(f"⚠️ 知识库已禁用，跳过检索：{user_query}")
            answer = ""
            context = ""
        else:
            print(f"🔍 开始检索知识库({retrieval_mode})：{user_query}")

            # 默认分类，允许调用时覆盖
            # base_category = kwargs.get("category", getattr(self.kb, "default_category", None))
            # prd_path = kwargs.get("category_path", getattr(self.kb, "default_category_path", None))
            # usecase_path = kwargs.get("usecase_category_path", "产品类别/历史功能测试用例")

            start_kb = time.time()

            if retrieval_mode == "merged":
                prd_query = self._build_prd_retrieval_query(user_query, category)
                usecase_query = self._build_usecase_retrieval_query(user_query, category)
                # 并行执行 PRD 检索和用例检索（两次请求独立、互不依赖）
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=2) as _pool:
                    prd_future = _pool.submit(
                        self._get_kb_content_cached,
                        prd_query,
                        category=category,
                        category_path=prd_path,
                        **kwargs,
                    )
                    usecase_future = _pool.submit(
                        self._get_kb_content_cached,
                        usecase_query,
                        category=category,
                        category_path=usecase_path,
                        **kwargs,
                    )
                    prd_answer, prd_context = prd_future.result()
                    usecase_answer, usecase_context = usecase_future.result()
                # 合并两类知识库内容
                answer = f"[历史PRD]\n{prd_answer}\n\n[历史功能用例]\n{usecase_answer}"
                context = f"[历史PRD来源]\n{prd_context}\n\n[历史功能用例来源]\n{usecase_context}"
            else:
                # 兼容旧模式：单路检索
                answer, context = self._get_kb_content_cached(user_query, **kwargs)
                # 使用本地文件离线调试时，只需确保 response.json 存在于项目根目录
                # answer, context = self.kb.get_kb_content_from_json()

            # 替换兜底内容，精简 prompt 提示词
            if "抱歉，未找到与您的问题相关的文档内容。请尝试调整问题表述或检查知识库是否已包含相关信息" in answer:
                answer = ""
            if "(未检索到相关内容)" in context:
                context = ""

            end_kb = time.time()
            kb_elapsed = end_kb - start_kb
            kb_min = int(kb_elapsed // 60)
            kb_sec = round(kb_elapsed % 60, 2)
            print(f"🔍 检索知识库，耗时：{kb_min} 分钟 {kb_sec} 秒")

        print("✍️ 开始生成测试用例...")
        start_gen = time.time()
        scenario_plan = kwargs.pop("scenario_plan", "")
        max_cases_p0 = kwargs.pop("max_cases_p0", None)
        max_cases_p1 = kwargs.pop("max_cases_p1", None)
        max_cases_total = kwargs.pop("max_cases_total", None)
        test_point_plan = kwargs.pop("test_point_plan", "")
        cases = self.generator.generate_cases(
            answer,
            context,
            content,
            reference_content,
            scenario_plan=scenario_plan,
            max_cases_p0=max_cases_p0,
            max_cases_p1=max_cases_p1,
            max_cases_total=max_cases_total,
            test_point_plan=test_point_plan,
        )
        end_gen = time.time()

        gen_elapsed = end_gen - start_gen
        gen_min = int(gen_elapsed // 60)
        gen_sec = round(gen_elapsed % 60, 2)
        print("✅ 测试用例生成完成！")
        print(f"✅ 测试用例生成，耗时：{gen_min} 分钟 {gen_sec} 秒")
        
        # 返回测试用例、实际生成耗时和LLM提交时间点
        return {
            'test_cases': cases,
            'gen_elapsed': gen_elapsed,  # 实际生成耗时（秒）
            'gen_start_time': start_gen  # LLM提交时间点（用于计算实时耗时）
        }

    def _build_prd_retrieval_query(self, user_query: str, category: str = "") -> str:
        """
        PRD 检索更关注业务规律和需求语义，附加产品类别提升召回稳定性。
        """
        query = (user_query or "").strip()
        category = (category or "").strip()
        if category:
            return f"{query} {category}".strip()
        return query

    def _build_usecase_retrieval_query(self, user_query: str, category: str = "") -> str:
        """
        用例检索更关注测试产物格式与覆盖表达，追加“功能测试用例”提示词。
        """
        query = (user_query or "").strip()
        category = (category or "").strip()
        parts = [p for p in [category, query, "功能测试用例"] if p]
        return " ".join(parts).strip()

    def _build_kb_cache_key(self, user_query: str, **kwargs: Any):
        """构建检索缓存键，避免并发下重复请求同一 KB 查询。"""
        return (
            user_query or "",
            kwargs.get("category", ""),
            kwargs.get("category_path", ""),
            kwargs.get("embedding_model", ""),
            kwargs.get("llm_model", ""),
            kwargs.get("k", 5),
            kwargs.get("similarity_threshold", 0.6),
        )

    def _get_kb_content_cached(self, user_query: str, **kwargs: Any):
        if not self.kb_cache_enabled:
            return self.kb.get_kb_content(user_query, **kwargs)

        cache_key = self._build_kb_cache_key(user_query, **kwargs)
        with self._kb_cache_lock:
            cached = self._kb_cache.get(cache_key)
            if cached is not None:
                print("♻️ 命中知识库缓存，跳过重复检索")
                return cached

        result = self.kb.get_kb_content(user_query, **kwargs)
        with self._kb_cache_lock:
            if cache_key not in self._kb_cache:
                # 简单 FIFO 淘汰，避免缓存无限增长
                if len(self._kb_cache) >= self.kb_cache_max_size:
                    oldest_key = next(iter(self._kb_cache))
                    self._kb_cache.pop(oldest_key, None)
                self._kb_cache[cache_key] = result
        return result


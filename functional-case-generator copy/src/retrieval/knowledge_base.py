import logging
import os
import json
import time
from pathlib import Path
from typing import Dict, Tuple

import requests

from src.utils.config import env_or_default, load_settings

logger = logging.getLogger(__name__)


class KnowledgeBase:
    """Knowledge retrieval client."""

    def __init__(self) -> None:
        settings = load_settings().get("knowledge_base", {})
        self.retrieve_url = os.getenv(
            settings.get("retrieve_url_env", "KB_RETRIEVE_URL"),
            settings.get("default_url"),
        )

        # 兼顾「环境变量控制」和「直接数值配置」，且做了完整的类型容错
        default_timeout = int(settings.get("default_timeout_sec", 120))
        timeout_config = settings.get("timeout_env", "KB_TIMEOUT")
        if isinstance(timeout_config, str):
            timeout_str = env_or_default(timeout_config, str(default_timeout))
            try:
                self.timeout = int(timeout_str)
            except ValueError:
                self.timeout = default_timeout
        else:
            try:
                self.timeout = int(timeout_config)
            except (ValueError, TypeError):
                self.timeout = default_timeout

        self.default_embed_model = settings.get("default_embed_model", "mxbai-embed-large")
        self.default_llm_model = settings.get("default_llm_model", "deepseek-r1:7b")
        self.default_adopted_only = bool(settings.get("adopted_only", False))
        self.default_adoption_status = settings.get("adoption_status")
        # 分类信息（用于细分知识库分类）
        self.default_category = settings.get("category")
        self.default_category_path = settings.get("category_path")

    def get_kb_content(self, user_query: str, **kwargs) -> Tuple[str, str]:
        """Fetch KB answer + context by POST API."""
        if not self.retrieve_url:
            logger.warning("未配置知识库接口地址，使用兜底内容")
            return self._get_default_content()

        query_preview = (user_query or "")[:120].replace("\n", " ")
        logger.info(
            "KnowledgeBase: 开始检索 | url=%s | timeout=%ss | query=%s...",
            self.retrieve_url,
            self.timeout,
            query_preview,
        )
        t0 = time.perf_counter()
        try:
            post_data = {
                # "pg_connection": kwargs.get("pg_connection", self.default_connection),
                # "collection_name": kwargs.get("collection_name", self.default_collection),
                "embedding_model": kwargs.get("embedding_model", self.default_embed_model),
                "llm_model": kwargs.get("llm_model", self.default_llm_model),
                "k": kwargs.get("k", 5),
                "similarity_threshold": kwargs.get("similarity_threshold", 0.6),
                "question": user_query,
            }
            # 分类参数，允许调用时覆盖
            category = kwargs.get("category", self.default_category)
            category_path = kwargs.get("category_path", self.default_category_path)
            adopted_only = kwargs.get("adopted_only", self.default_adopted_only)
            adoption_status = kwargs.get("adoption_status", self.default_adoption_status)
            if category:
                post_data["category"] = category
            if category_path:
                post_data["category_path"] = category_path
            if adopted_only:
                post_data["adopted_only"] = True
            if adoption_status:
                post_data["adoption_status"] = adoption_status
            headers = {
                "Content-Type": "application/json",
                **self._get_auth_headers(),
            }
            response = requests.post(
                self.retrieve_url,
                json=post_data,
                headers=headers,
                timeout=self.timeout,
            )
            response.raise_for_status()
            result = response.json()
            answer = result.get("answer", self._get_default_content()[0])
            context = result.get("context", self._get_default_content()[1])
            elapsed = time.perf_counter() - t0
            logger.info(
                "KnowledgeBase: 检索完成 | %.1fs | answer_len=%d | context_len=%d",
                elapsed,
                len(answer or ""),
                len(context or ""),
            )
            return answer, context
        except requests.exceptions.JSONDecodeError:
            logger.warning("知识库接口返回非 JSON，使用兜底内容 | %.1fs", time.perf_counter() - t0)
        except requests.exceptions.RequestException as e:
            logger.warning(
                "知识库检索失败，使用兜底内容 | %.1fs | %s",
                time.perf_counter() - t0,
                e,
            )
        except Exception as e:
            logger.warning(
                "知识库处理异常，使用兜底内容 | %.1fs | %s",
                time.perf_counter() - t0,
                e,
                exc_info=True,
            )
        return self._get_default_content()

    def get_kb_content_from_json(self, fallback_file: str = "response.json") -> Tuple[str, str]:
        """Read KB content from local json for offline dev."""
        base_dir = Path(__file__).resolve().parents[2]
        fb_path = Path(fallback_file)
        if not fb_path.is_absolute():
            fb_path = base_dir / fb_path

        try:
            with fb_path.open("r", encoding="utf-8") as f:
                result = json.load(f)
            answer = result.get("answer", "知识库内容：无")
            context = result.get("context", "知识库来源：无")
            logger.info("已从本地读取知识库数据: %s", fb_path)
            return answer, context
        except FileNotFoundError:
            logger.warning("未找到本地知识库文件，使用兜底内容: %s", fb_path)
        except json.JSONDecodeError:
            logger.warning("本地知识库文件格式错误，使用兜底内容: %s", fb_path)
        except Exception as e:
            logger.warning("读取本地知识库文件异常，使用兜底内容: %s", e)
        return self._get_default_content()

    def _get_auth_headers(self) -> Dict[str, str]:
        """Compose auth headers."""
        headers = {}
        api_token = os.getenv("KB_API_TOKEN")
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        return headers

    def _get_default_content(self) -> Tuple[str, str]:
        """Fallback content."""
        return (
            "知识库内容：无",
            "知识库来源：无",
        )


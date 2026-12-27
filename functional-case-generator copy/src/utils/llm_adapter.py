"""OpenAI/Qwen 兼容 HTTP LLM 适配器。"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Optional

import httpx

from src.utils.config import load_settings, resolve_config_value

logger = logging.getLogger(__name__)


def resolve_thinking_payload(
    llm_cfg: Dict[str, Any],
    format_settings: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """解析 thinking 扩展参数；未配置时返回 None。"""
    thinking = llm_cfg.get("thinking")
    if isinstance(thinking, dict) and thinking:
        return thinking
    return None


class LLMAdapter:
    def __init__(
        self,
        api_key: Optional[str],
        base_url: Optional[str],
        model: Optional[str],
        temperature: float = 0.2,
        max_tokens: int = 4096,
        timeout: float = 300.0,
        max_retries: int = 3,
        retry_delay: float = 2.0,
        thinking: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not api_key or not base_url or not model:
            raise ValueError("LLMAdapter: 缺少必需的 LLM 配置 (api_key/base_url/model)")
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.thinking = thinking

    def chat(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.thinking:
            payload.update(self.thinking)

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(self.base_url, json=payload, headers=headers)
                    resp.raise_for_status()
                    data = resp.json()
                    return data["choices"][0]["message"]["content"].strip()
            except Exception as exc:
                last_exc = exc
                logger.warning("LLMAdapter 第 %d 次失败: %s", attempt + 1, exc)
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay * (2 ** attempt))
        raise ConnectionError(f"LLMAdapter 请求失败: {last_exc}") from last_exc


def create_llm_adapter_for_code_generation(**kwargs) -> LLMAdapter:
    settings = load_settings()
    llm_config = settings.get("qwen", {}) or {}
    return LLMAdapter(
        api_key=kwargs.get("api_key")
        or resolve_config_value(llm_config.get("api_key_env"), llm_config.get("api_key")),
        base_url=kwargs.get("base_url")
        or resolve_config_value(llm_config.get("base_url_env"), llm_config.get("base_url")),
        model=kwargs.get("model")
        or resolve_config_value(llm_config.get("model_env"), llm_config.get("model")),
        temperature=kwargs.get("temperature", llm_config.get("temperature", 0.2)),
        max_tokens=kwargs.get("max_tokens", llm_config.get("max_tokens", 4096)),
        timeout=kwargs.get("timeout", llm_config.get("timeout", 600.0)),
        max_retries=llm_config.get("max_retries", 3),
    )


__all__ = ["LLMAdapter", "create_llm_adapter_for_code_generation", "resolve_thinking_payload"]

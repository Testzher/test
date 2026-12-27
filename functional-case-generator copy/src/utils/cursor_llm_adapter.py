"""通过 Cursor SDK 本地 bridge 调用订阅模型（与 Cursor IDE 相同）。"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _read_key_file(path: Path) -> str:
    if not path.is_file():
        return ""
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if text and not text.startswith("#"):
                return text
    except OSError:
        return ""
    return ""


def resolve_cursor_api_key(llm_cfg: Dict[str, Any]) -> str:
    """解析 Cursor User API Key；留空时由 SDK 读取 CURSOR_API_KEY。"""
    from src.utils.config import resolve_config_value

    key = str(
        resolve_config_value(llm_cfg.get("api_key_env"), llm_cfg.get("api_key")) or ""
    ).strip()
    if key:
        return key

    env_key = os.environ.get("CURSOR_API_KEY", "").strip()
    if env_key:
        return env_key

    for candidate in (
        _PROJECT_ROOT / "config" / ".cursor_api_key",
        _PROJECT_ROOT / ".cursor_api_key",
        Path.home() / ".cursor" / "api_key",
    ):
        file_key = _read_key_file(candidate)
        if file_key:
            return file_key
    return ""


def cursor_auth_hint() -> str:
    return (
        "Cursor LLM 需要 User API Key（Cursor → Settings → Integrations → User API Keys）。\n"
        "配置方式：export CURSOR_API_KEY=... 或写入 config/.cursor_api_key，"
        "或在 config/settings.yaml 的 qwen.api_key 填写。"
    )


class CursorLLMAdapter:
    """与 LLMAdapter 相同 chat 接口，供 CaseGenerator 直接复用。"""

    def __init__(
        self,
        *,
        api_key: str = "",
        model: str = "composer-2.5",
        cwd: Optional[Path] = None,
        timeout: float = 600.0,
    ) -> None:
        if not model:
            raise ValueError("Cursor model 未配置")
        self.api_key = api_key.strip()
        self.model = model
        self.cwd = (cwd or _PROJECT_ROOT).resolve()
        self.timeout = timeout

    def chat(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        try:
            from cursor_sdk import AgentOptions, Client, CursorAgentError, LocalAgentOptions
            from cursor_sdk.errors import ConfigurationError
        except ImportError as e:
            raise ImportError(
                "未安装 cursor-sdk。请执行: pip install cursor-sdk"
            ) from e

        user_text = prompt.strip()
        system_text = (system_prompt or "").strip()
        combined = (
            f"{system_text}\n\n=== 用户任务 ===\n{user_text}"
            if system_text
            else user_text
        )

        opts_kwargs: Dict[str, Any] = {
            "model": self.model,
            "local": LocalAgentOptions(cwd=str(self.cwd)),
        }
        if self.api_key:
            opts_kwargs["api_key"] = self.api_key
        options = AgentOptions(**opts_kwargs)

        client = _connect_cursor_client(self.cwd)
        logger.info("Cursor SDK model=%s cwd=%s", self.model, self.cwd)

        try:
            with client:
                agent = client.create_agent(options)
                try:
                    run = agent.send(combined)
                    result = run.wait()
                finally:
                    agent.close()
        except ConfigurationError as e:
            if getattr(e, "code", "") == "missing_api_key":
                raise ValueError(cursor_auth_hint()) from e
            raise ValueError(f"Cursor Agent 配置错误: {e}") from e
        except CursorAgentError as e:
            raise ValueError(f"Cursor Agent 启动失败: {e}") from e

        if getattr(result, "status", None) == "error":
            raise ValueError(
                f"Cursor Agent 运行失败: status=error id={getattr(result, 'id', '?')}"
            )

        text = _extract_result_text(result)
        if not text:
            raise ValueError("Cursor Agent 返回空内容")
        return text


def _connect_cursor_client(cwd: Path):
    from cursor_sdk import Client

    bridge_url = os.environ.get("CURSOR_SDK_BRIDGE_URL", "").strip()
    bridge_token = (
        os.environ.get("CURSOR_SDK_BRIDGE_TOKEN")
        or os.environ.get("CURSOR_SDK_BRIDGE_AUTH_TOKEN")
        or ""
    ).strip()
    if bridge_url and bridge_token:
        logger.info("复用 Cursor IDE 已启动的 SDK bridge")
        return Client.connect(
            bridge_url,
            bridge_token,
            allow_api_key_env_fallback=True,
        )

    logger.info("启动 Cursor SDK 本地 bridge")
    return Client.launch_bridge(workspace=str(cwd))


def _extract_result_text(result: object) -> str:
    if result is None:
        return ""
    direct = getattr(result, "result", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    if hasattr(result, "text") and callable(result.text):
        try:
            t = result.text()
            if isinstance(t, str) and t.strip():
                return t.strip()
        except Exception:
            pass
    return str(direct or "").strip()

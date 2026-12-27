from pathlib import Path
from typing import Optional, TYPE_CHECKING, List, Any
import os
import re

from src.prompts.prompt_builder import (
    build_test_case_prompt,
    FUNCTIONAL_CASE_GENERATION_SYSTEM_PROMPT,
    FUNCTIONAL_CASE_OPTIMIZE_SYSTEM_PROMPT,
)
from src.utils.config import load_settings, resolve_config_value
from src.utils.content_compressor import ContentCompressor
from src.utils.llm_adapter import LLMAdapter, resolve_thinking_payload
from src.utils.functional_case_markdown import postprocess_merged_functional_case_body

_CASE_ID_LABEL_RE = r"(?:用例ID|用例Id|用例id|用例编号|ID)"
_CASE_ID_VALUE_RE = re.compile(rf"{_CASE_ID_LABEL_RE}\s*[：:]\s*(.+)")
_CASE_ID_MARKER_RE = re.compile(rf"{_CASE_ID_LABEL_RE}\s*[：:]")

if TYPE_CHECKING:
    import httpx


def _normalize_chat_completions_url(url: Optional[str]) -> Optional[str]:
    """将 OpenAI 兼容 base（…/v1）补全为完整 chat/completions 地址。"""
    if not url:
        return url
    u = str(url).strip().rstrip("/")
    if not u:
        return u
    if u.endswith("/chat/completions"):
        return u
    return f"{u}/chat/completions"


def _resolve_llm_api_key(llm_cfg: dict) -> Optional[str]:
    """按优先级读取 API Key：配置 env → LLM_API_KEY → DEEPSEEK → DASHSCOPE。"""
    primary = resolve_config_value(llm_cfg.get("api_key_env"), llm_cfg.get("api_key"))
    if primary:
        return primary
    for env_name in ("LLM_API_KEY", "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY"):
        val = os.getenv(env_name)
        if val and str(val).strip():
            return str(val).strip()
    return None


class CaseGenerator:
    """Generate test cases via LLM."""

    def __init__(self) -> None:
        all_settings = load_settings()
        llm_cfg = all_settings.get("qwen", {}) or {}

        format_settings = all_settings.get("format", {}) or {}

        self.provider = str(llm_cfg.get("provider") or "openai").strip().lower()
        self.api_key = _resolve_llm_api_key(llm_cfg)
        self.base_url = _normalize_chat_completions_url(
            resolve_config_value(llm_cfg.get("base_url_env"), llm_cfg.get("base_url"))
        )
        self.model = resolve_config_value(llm_cfg.get("model_env"), llm_cfg.get("model"))
        self._llm_cfg = llm_cfg
        self.max_tokens = format_settings.get("max_tokens", 32768)
        self.temperature = format_settings.get("temperature", 0.2)
        # 超时优先读 qwen.timeout，其次 format.timeout
        self.timeout = float(llm_cfg.get("timeout", format_settings.get("timeout", 600.0)))
        # 分批处理的阈值：当内容超过这个字符数时，使用分批处理（约50K tokens）
        self.batch_threshold = format_settings.get("batch_threshold", 20000)
        # 内容压缩配置
        self.enable_compression = format_settings.get("enable_compression", True)
        self.max_prompt_length = format_settings.get("max_prompt_length", 100000)  # 默认100K字符
        # Anthropic 模式下保存 http_client 引用，以便后续关闭
        self._http_client: Optional[object] = None  # httpx.Client
        self.client: Optional[Any] = None
        self.adapter: Optional[LLMAdapter] = None
        self._thinking = resolve_thinking_payload(llm_cfg, format_settings)

        self._init_client()

    def _init_client(self) -> Optional[Any]:
        """
        初始化模型客户端：
        - 若 base_url 为 OpenAI/Qwen 兼容的 `chat/completions`，使用 `LLMAdapter`
        - 否则回退到 Anthropic SDK（用于 Claude 兼容 HTTP 网关）
        """
        if self.provider in ("cursor", "cursor_ide", "ide"):
            if not self.model:
                print("⚠️ 未配置 Cursor model，生成功能将不可用")
                self.client = None
                self.adapter = None
                return None
            try:
                from src.utils.cursor_llm_adapter import CursorLLMAdapter, resolve_cursor_api_key

                cursor_key = resolve_cursor_api_key(self._llm_cfg)
                cwd_raw = self._llm_cfg.get("cwd")
                cwd = Path(cwd_raw).resolve() if cwd_raw else Path(__file__).resolve().parents[2]
                self.client = None
                self._http_client = None
                self.adapter = CursorLLMAdapter(
                    api_key=cursor_key,
                    model=self.model,
                    cwd=cwd,
                    timeout=float(self.timeout),
                )
                print(f"✅ Cursor SDK 已就绪（model={self.model}）")
                return None
            except Exception as e:
                print(f"⚠️ 初始化 Cursor SDK 失败: {e}")
                self.client = None
                self.adapter = None
                return None

        if not self.api_key or not self.base_url or not self.model:
            print("⚠️ 未配置 LLM api_key/base_url/model，生成功能将不可用")
            print("   请在 .env 填写 LLM_API_KEY（或 DEEPSEEK_API_KEY），并设置 LLM_BASE_URL / LLM_MODEL")
            self.client = None
            self.adapter = None
            return None

        # OpenAI/DeepSeek/百炼 兼容接口（chat/completions）
        if "chat/completions" in (self.base_url or ""):
            self.client = None
            self._http_client = None
            try:
                self.adapter = LLMAdapter(
                    api_key=self.api_key,
                    base_url=self.base_url,
                    model=self.model,
                    temperature=self.temperature,
                    max_tokens=int(self.max_tokens),
                    timeout=float(self.timeout),
                    thinking=self._thinking,
                )
                try:
                    print(f"[OK] OpenAI-compatible LLM ready (model={self.model})")
                except UnicodeEncodeError:
                    print(f"[OK] OpenAI-compatible LLM ready (model={self.model})")
                return None
            except Exception as e:
                try:
                    print(f"[WARN] OpenAI adapter init failed: {e}")
                except UnicodeEncodeError:
                    print(f"[WARN] OpenAI adapter init failed")
                self.adapter = None
                return None

        # Anthropic SDK 通过 httpx 客户端配置超时（按需导入，Qwen 路径无需安装 anthropic）
        http_client = None
        try:
            from anthropic import Anthropic
            import httpx
            timeout_config = httpx.Timeout(
                connect=30.0,  # 连接超时 30 秒
                read=self.timeout,  # 读取超时使用配置值
                write=30.0,  # 写入超时 30 秒
                pool=30.0,  # 连接池超时 30 秒
            )
            limits = httpx.Limits(
                max_keepalive_connections=20,
                max_connections=50,
            )
            http_client = httpx.Client(timeout=timeout_config, limits=limits)
            anthropic_client = Anthropic(api_key=self.api_key, base_url=self.base_url, http_client=http_client)
            self._http_client = http_client
            self.client = anthropic_client
            self.adapter = None
            return anthropic_client
        except Exception as e:
            print(f"⚠️ 初始化 Anthropic 客户端时出错，使用默认配置: {str(e)}")
            if http_client is not None:
                try:
                    http_client.close()
                except Exception as close_error:
                    print(f"⚠️ 关闭 HTTP 客户端时出错: {str(close_error)}")
            self._http_client = None
            try:
                from anthropic import Anthropic

                self.client = Anthropic(api_key=self.api_key, base_url=self.base_url)
            except Exception as import_err:
                print(f"⚠️ 无法加载 Anthropic SDK: {import_err}")
                self.client = None
            self.adapter = None
            return self.client

    def close(self) -> None:
        """
        关闭 HTTP 客户端，释放资源
        根据 Anthropic SDK 文档，用户需要负责关闭自定义的 HTTP 客户端
        """
        if self._http_client is not None:
            try:
                self._http_client.close()
                self._http_client = None
            except Exception as e:
                print(f"⚠️ 关闭 HTTP 客户端时出错: {str(e)}")

    def __enter__(self):
        """支持上下文管理器协议"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出时自动关闭资源"""
        self.close()
        return False  # 不抑制异常

    def __del__(self):
        """
        析构函数，作为安全网确保资源被释放
        注意：不推荐依赖 __del__，应该显式调用 close() 或使用上下文管理器
        """
        self.close()

    def generate_cases(
        self,
        answer: str,
        context: str,
        content: str = "",
        reference_content: str = "",
        scenario_plan: str = "",
        max_cases_p0: Optional[int] = None,
        max_cases_p1: Optional[int] = None,
        max_cases_total: Optional[int] = None,
        memory_block: str = "",
        test_point_plan: str = "",
    ) -> str:
        if not self.client and not self.adapter:
            return "❌ 测试用例生成失败：LLM 客户端未正确初始化"

        try:
            prompt = build_test_case_prompt(
                answer, 
                context, 
                content, 
                reference_content,
                enable_compression=self.enable_compression,
                max_prompt_length=self.max_prompt_length,
                scenario_plan=scenario_plan,
                max_cases_p0=max_cases_p0,
                max_cases_p1=max_cases_p1,
                max_cases_total=max_cases_total,
                memory_block=memory_block,
                test_point_plan=test_point_plan,
            )
            system_prompt = FUNCTIONAL_CASE_GENERATION_SYSTEM_PROMPT

            if self.adapter is not None:
                raw = self.adapter.chat(prompt, system_prompt=system_prompt)
                return postprocess_merged_functional_case_body(raw)

            with self.client.messages.stream(
                model=self.model,
                system=system_prompt,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            ) as stream:
                parts: List[str] = []
                for chunk in stream:
                    if chunk.type == "content_block_delta":
                        text = chunk.delta.text
                        if text is not None:
                            parts.append(text)
                raw = "".join(parts).strip()
                del parts
                return postprocess_merged_functional_case_body(raw)
        except Exception as e:
            print(f"❌ 测试用例生成失败：{str(e)}")
            return f"❌ 测试用例生成失败：{str(e)}"

    def optimize_cases(self, test_cases_content: str, category: str = None, prd_content: str = "") -> str:
        """
        使用LLM对测试用例进行优化和去重
        支持分批处理长内容，避免超时

        Args:
            test_cases_content: 原始测试用例内容
            category: 产品类别，如果为None则使用默认值"通用"
            prd_content: 对应的 PRD 核心需求内容，用于抽取标题白名单（可选）

        Returns:
            str: 优化后的测试用例内容
        """
        if not self.client and not self.adapter:
            return "❌ 测试用例优化失败：LLM 客户端未正确初始化"

        # 如果category为None，使用默认值
        category = category if category else "通用"

        # 检查内容长度，决定是否分批处理
        content_length = len(test_cases_content)
        if content_length > self.batch_threshold:
            print(f"📊 内容较长（{content_length} 字符），采用分批处理策略...")
            return self._optimize_cases_batch(test_cases_content, category, prd_content)
        else:
            return self._optimize_cases_single(test_cases_content, category, prd_content)

    def _optimize_cases_single(self, test_cases_content: str, category: str = None, prd_content: str = "") -> str:
        """
        单次处理优化用例（适用于较短内容）

        Args:
            test_cases_content: 原始测试用例内容
            category: 产品类别，如果为None则使用默认值"通用"

        Returns:
            str: 优化后的测试用例内容
        """
        try:
            from src.prompts.prompt_builder import build_optimization_prompt
            # 如果category为None，使用默认值
            category = category if category else "通用"
            prompt = build_optimization_prompt(test_cases_content, category, prd_content)
            print(f"》》》 识别和合并重复的测试用例（单次处理）...")
            system_prompt = FUNCTIONAL_CASE_OPTIMIZE_SYSTEM_PROMPT

            if self.adapter is not None:
                return postprocess_merged_functional_case_body(
                    self.adapter.chat(prompt, system_prompt=system_prompt)
                )

            if not self.client:
                return "❌ 测试用例优化失败：LLM 客户端未正确初始化"

            with self.client.messages.stream(
                model=self.model,
                system=system_prompt,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            ) as stream:
                full_response: List[str] = []
                for chunk in stream:
                    if chunk.type == "content_block_delta":
                        text = chunk.delta.text
                        if text is not None:
                            full_response.append(text)
                return postprocess_merged_functional_case_body("".join(full_response).strip())
        except Exception as e:
            print(f"❌ 测试用例优化失败：{str(e)}")
            return f"❌ 测试用例优化失败：{str(e)}"

    def _split_test_cases_by_module(self, content: str) -> list:
        """
        按模块分割测试用例内容
        保持每个模块的完整性

        Args:
            content: 测试用例内容

        Returns:
            list: 分割后的内容块列表
        """
        # 按一级标题（# 模块名）分割
        parts = []
        current_part = []
        lines = content.split('\n')

        for line in lines:
            # 检测一级标题（以 # 开头，但不是 ## 或 ###）
            if line.strip().startswith('# ') and not line.strip().startswith('##'):
                # 如果当前部分有内容，保存它
                if current_part:
                    parts.append('\n'.join(current_part))
                current_part = [line]
            else:
                current_part.append(line)

        # 添加最后一部分
        if current_part:
            parts.append('\n'.join(current_part))

        return parts if parts else [content]

    def _optimize_cases_batch(
        self, test_cases_content: str, category: str = None, prd_content: str = ""
    ) -> str:
        """
        分批处理优化用例（适用于长内容）
        将内容按模块分割，分别处理后再合并

        Args:
            test_cases_content: 原始测试用例内容
            category: 产品类别，如果为None则使用默认值"通用"

        Returns:
            str: 优化后的测试用例内容
        """
        # 如果category为None，使用默认值
        category = category if category else "通用"
        
        try:
            # 按模块分割内容
            modules = self._split_test_cases_by_module(test_cases_content)
            print(f"📦 内容已分割为 {len(modules)} 个模块，开始分批处理...")

            optimized_modules = []
            total_modules = len(modules)

            for idx, module_content in enumerate(modules, 1):
                print(f"🔄 正在处理第 {idx}/{total_modules} 个模块...")

                # 如果单个模块仍然太长，进一步分割
                if len(module_content) > self.batch_threshold:
                    # 按二级标题分割
                    sub_modules = self._split_test_cases_by_submodule(module_content)
                    print(f"   ⚠️  模块 {idx} 仍然较长，进一步分割为 {len(sub_modules)} 个子模块")

                    optimized_sub_modules = []
                    for sub_idx, sub_content in enumerate(sub_modules, 1):
                        print(f"   🔄 处理子模块 {sub_idx}/{len(sub_modules)}...")
                        optimized_sub = self._optimize_cases_single(
                            sub_content, category, prd_content
                        )
                        if optimized_sub and "失败" not in optimized_sub:
                            optimized_sub_modules.append(optimized_sub)
                        else:
                            print(f"   ⚠️  子模块 {sub_idx} 优化失败，使用原始内容")
                            optimized_sub_modules.append(sub_content)

                    optimized_modules.append('\n\n'.join(optimized_sub_modules))
                else:
                    optimized_module = self._optimize_cases_single(
                        module_content, category, prd_content
                    )
                    if optimized_module and "失败" not in optimized_module:
                        optimized_modules.append(optimized_module)
                    else:
                        print(f"⚠️  模块 {idx} 优化失败，使用原始内容")
                        optimized_modules.append(module_content)

            # 合并所有优化后的模块
            result = '\n\n'.join(optimized_modules)

            # 始终进行全局去重，确保跨模块的重复用例也能被识别和合并
            # 如果合并后的内容仍然很长，采用分块全局去重策略
            print("🔄 进行最终全局去重优化（确保跨模块去重）...")
            if len(result) <= self.batch_threshold:
                # 内容不太长，直接全局去重
                final_result = self._optimize_cases_single(result, category, prd_content)
                if final_result and "失败" not in final_result:
                    return final_result
            else:
                # 内容仍然很长，采用分块全局去重策略
                print(f"   ⚠️  合并后内容仍然较长（{len(result)} 字符），采用分块全局去重...")
                final_result = self._global_deduplicate_large_content(
                    result, category, prd_content
                )
                if final_result and "失败" not in final_result:
                    return final_result

            return result

        except Exception as e:
            print(f"❌ 分批处理失败：{str(e)}")
            # 如果分批处理失败，尝试单次处理
            print("🔄 回退到单次处理模式...")
            return self._optimize_cases_single(test_cases_content, category, prd_content)

    def _global_deduplicate_large_content(
        self, content: str, category: str, prd_content: str = ""
    ) -> str:
        """
        对超长内容进行分块全局去重
        确保跨模块的重复用例也能被识别

        Args:
            content: 合并后的测试用例内容
            category: 产品类别

        Returns:
            str: 全局去重后的内容
        """
        try:
            # 策略：将内容分成多个重叠的块，每个块包含相邻的模块
            # 这样可以确保跨块的重复用例也能被识别
            modules = self._split_test_cases_by_module(content)
            total_modules = len(modules)

            if total_modules <= 1:
                # 只有一个模块，直接处理
                return self._optimize_cases_single(content, category, prd_content)

            # 使用滑动窗口策略：每次处理相邻的2-3个模块
            # 窗口大小根据内容长度动态调整
            window_size = 2 if total_modules > 4 else total_modules
            # 使用步长为 window_size - 1 创建重叠窗口，确保边界用例也能被去重
            # 例如：window_size=2, step_size=1 会创建窗口 [0-1], [1-2], [2-3]...
            # 这样模块1、2等会被处理两次，但能捕获边界重复
            step_size = max(1, window_size - 1) if total_modules > window_size else window_size
            # 存储每个模块的最终处理结果（后面的窗口结果会覆盖前面的）
            module_results = {}

            print(f"   📊 使用滑动窗口策略进行全局去重（窗口大小：{window_size}，步长：{step_size}，确保边界覆盖）...")

            for i in range(0, total_modules, step_size):
                # 创建重叠窗口，确保边界用例也能被去重
                end_idx = min(i + window_size, total_modules)
                window_modules = modules[i:end_idx]

                # 如果窗口内容太长，进一步分割
                window_content = '\n\n'.join(window_modules)
                if len(window_content) > self.batch_threshold:
                    # 窗口内容太长，逐个处理模块
                    for j, module in enumerate(window_modules):
                        module_idx = i + j
                        if module_idx not in module_results:
                            # 只处理尚未处理的模块
                            optimized = self._optimize_cases_single(
                                module, category, prd_content
                            )
                            if optimized and "失败" not in optimized:
                                module_results[module_idx] = optimized
                            else:
                                module_results[module_idx] = module
                else:
                    # 窗口内容适中，整体处理
                    optimized_window = self._optimize_cases_single(
                        window_content, category, prd_content
                    )
                    if optimized_window and "失败" not in optimized_window:
                        # 将优化后的窗口重新分割为模块，更新 module_results
                        # 由于窗口有重叠，后面的窗口结果会覆盖前面的，确保边界去重生效
                        optimized_modules = self._split_test_cases_by_module(optimized_window)
                        for j, opt_module in enumerate(optimized_modules):
                            module_idx = i + j
                            if module_idx < total_modules:
                                module_results[module_idx] = opt_module
                    else:
                        # 优化失败，使用原始模块
                        for j, module in enumerate(window_modules):
                            module_idx = i + j
                            if module_idx not in module_results:
                                module_results[module_idx] = module

                # 如果已经处理到最后一个模块，提前结束
                if end_idx >= total_modules:
                    break

            # 按顺序合并所有模块的最终结果
            result_parts = []
            for idx in range(total_modules):
                if idx in module_results:
                    result_parts.append(module_results[idx])
                else:
                    # 如果某个模块没有被处理（理论上不应该发生），使用原始模块
                    result_parts.append(modules[idx])

            result = '\n\n'.join(result_parts)

            # 最后进行一次轻量级的全局去重（只关注用例ID和关键信息）
            # 确保没有重复内容
            result = self._ensure_unique_case_ids(result)

            return result

        except Exception as e:
            print(f"   ⚠️  分块全局去重失败：{str(e)}，返回合并结果")
            return content

    def _ensure_unique_case_ids(self, content: str) -> str:
        """
        确保用例ID唯一，这是一个轻量级的去重操作
        不会调用LLM，只是基于规则的去重

        Args:
            content: 测试用例内容

        Returns:
            str: 确保用例ID唯一后的内容
        """
        import re
        lines = content.split('\n')
        seen_ids = set()
        result_lines = []
        current_case_id = None
        skip_case = False

        for line in lines:
            # 检测用例ID行 - 优先处理，确保遇到新的用例ID时重置skip_case
            if _CASE_ID_MARKER_RE.search(line):
                # 提取用例ID
                match = _CASE_ID_VALUE_RE.search(line)
                if match:
                    case_id = match.group(1).strip()
                    if case_id in seen_ids:
                        # 发现重复ID，跳过这个用例
                        skip_case = True
                        current_case_id = case_id
                        print(f"   ⚠️  发现重复用例ID: {case_id}，已跳过")
                        continue
                    else:
                        # 新的用例ID，重置跳过状态
                        # 这确保了即使之前因为格式问题导致skip_case一直为True，
                        # 遇到新的用例ID时也会恢复正常处理
                        seen_ids.add(case_id)
                        current_case_id = case_id
                        skip_case = False

            # 如果当前用例需要跳过，检查是否到了下一个用例或新的模块
            if skip_case:
                # 检查是否到了下一个用例（新的四级标题）
                if line.strip().startswith('#### '):
                    skip_case = False
                # 检查是否到了新的模块、业务功能或业务子功能（一级、二级或三级标题）
                # 这样可以防止格式不符合预期时无限跳过，避免数据丢失
                elif (line.strip().startswith('# ') or
                      line.strip().startswith('## ') or
                      line.strip().startswith('### ')):
                    skip_case = False
                # 防御性检查：如果遇到用例ID行（理论上已在上面处理，但作为安全网）
                elif _CASE_ID_MARKER_RE.search(line):
                    skip_case = False
                else:
                    # 继续跳过当前用例的内容
                    continue

            # 只有在不需要跳过的情况下，才将行添加到结果中
            result_lines.append(line)

        return '\n'.join(result_lines)

    def _split_test_cases_by_submodule(self, content: str) -> list:
        """
        按二级标题（业务功能）分割内容

        Args:
            content: 测试用例内容

        Returns:
            list: 分割后的内容块列表
        """
        parts = []
        current_part = []
        lines = content.split('\n')

        for line in lines:
            # 检测二级标题（以 ## 开头，但不是 ###）
            if line.strip().startswith('## ') and not line.strip().startswith('###'):
                # 如果当前部分有内容，保存它
                if current_part:
                    parts.append('\n'.join(current_part))
                current_part = [line]
            else:
                current_part.append(line)

        # 添加最后一部分
        if current_part:
            parts.append('\n'.join(current_part))

        return parts if parts else [content]

    def _call_anthropic_compat_api(self, messages: list, system_prompt: str = "") -> str:
        """调用 Anthropic 兼容 Messages API"""
        if not self.client:
            return "❌ LLM客户端未正确初始化"

        try:
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
                "stream": False
            }

            if system_prompt:
                payload["system"] = system_prompt

            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }

            response = self.client.post(
                f"{self.base_url}/v1/messages",
                json=payload,
                headers=headers
            )

            response.raise_for_status()
            result = response.json()
            return result["content"][0]["text"]

        except Exception as e:
            print(f"❌ 调用 Anthropic 兼容 API 失败：{str(e)}")
            return f"❌ 调用 Anthropic 兼容 API 失败：{str(e)}"

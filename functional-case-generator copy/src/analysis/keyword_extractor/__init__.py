"""
用于 PRD 文档分析的关键词抽取工具。

该模块为保持复用性，被设计为完全独立（无 Agent 或框架依赖）。
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set

logger = logging.getLogger(__name__)

# 基础停用词（可按需扩展）
DEFAULT_STOPWORDS: Set[str] = {
    "",
    " ",  # 空白占位
    "的",
    "了",
    "和",
    "是",
    "在",
    "及",
    "与",
    "或",
    "并",
    "如果",
    "则",
    "需要",
    "可以",
    "以及",
}

# LLM 抽取提示词
LLM_KEYWORD_PROMPT = """
你是一名需求文档解析助手，请从下面文档中抽取用于知识库检索的关键词。
要求：
- 只输出主题词、短语，不要完整句子
- 重点提取功能点、模块名、风险相关词、规则相关词
- 输出 JSON：{{"keywords": [...]}}
文档内容如下：
{document_text}
""".strip()
# LLM 失败时的回退关键词
FALLBACK_LLM_KEYWORDS: List[str] = ["需求文档解析失败", "请检查输入"]


class DocumentKeywordExtractor:
    """文档关键词抽取器"""

    def __init__(
        self,
        llm_client: Optional[Callable[[str], str]] = None,
        stopwords: Optional[Iterable[str]] = None,
        enable_llm: bool = True,
        max_llm_keywords: int = 30,
        parse_titles_only: bool = False,
        global_topic_top_n: int = 8,
    ) -> None:
        """
        :param llm_client: 可选，接收 prompt(str) 返回响应(str) 的可调用对象
        :param stopwords: 额外停用词
        :param enable_llm: 是否允许 LLM 补充
        :param max_llm_keywords: LLM 结果的最大保留数量
        :param parse_titles_only: 仅解析标题行，不从正文解析模块名
        :param global_topic_top_n: 全局主题的 Top-N 高频词数
        """
        self.llm_client = llm_client
        self.enable_llm = enable_llm and llm_client is not None
        self.max_llm_keywords = max_llm_keywords
        self.stopwords = DEFAULT_STOPWORDS.union(set(stopwords or []))
        self.parse_titles_only = parse_titles_only
        self.global_topic_top_n = global_topic_top_n

    # ======== 对外主方法 ========
    def extract_keywords(self, kb_file_name: str, document_text: str) -> Dict[str, List[str]]:
        """
        抽取关键词主流程

        :param kb_file_name: 知识库文件名（预留参数，暂未使用）
        :param document_text: 经过预处理的纯文本
        :return: dict 格式，包括：
                 - feature_titles: 功能标题关键词
                 - global_topics: 全局主题关键词
                 - risk_indicators: 风险/规则关键词
                 - final_keywords: 综合关键词结果
        """
        text = (document_text or "").strip()
        if not text:
            logger.warning("DocumentKeywordExtractor: 文档内容为空，返回空结果")
            return {
                "feature_titles": [],
                "global_topics": [],
                "risk_indicators": [],
                "final_keywords": [],
            }

        logger.info("DocumentKeywordExtractor: 开始规则抽取")
        rule_result = self._rule_extract(text)

        llm_keywords: List[str] = []
        if self.enable_llm:
            logger.info("DocumentKeywordExtractor: 开始 LLM 抽取补充")
            llm_keywords = self._llm_extract(text)

        final_keywords = self._merge_keywords(
            feature_titles=rule_result["feature_titles"],
            global_topics=rule_result["global_topics"],
            risk_indicators=rule_result["risk_indicators"],
            llm_keywords=llm_keywords,
        )

        result = {
            "feature_titles": rule_result["feature_titles"],
            "global_topics": rule_result["global_topics"],
            "risk_indicators": rule_result["risk_indicators"],
            "final_keywords": final_keywords,
        }
        logger.info(
            "DocumentKeywordExtractor: 抽取完成，feature_titles=%d, global_topics=%d, "
            "risk_indicators=%d, final_keywords=%d",
            len(result["feature_titles"]),
            len(result["global_topics"]),
            len(result["risk_indicators"]),
            len(result["final_keywords"]),
        )
        return result

    # ======== 规则抽取 ========
    def _rule_extract(self, text: str) -> Dict[str, List[str]]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        feature_titles: List[str] = []
        global_topics: List[str] = []
        risk_indicators: List[str] = []

        # 标题正则
        # 修复：支持匹配 ## 3.1 标题 格式（带小数点的编号）
        h2_pattern = re.compile(r"^##\s*\d+(?:\.\d+)*\s*(.+)")
        h3_pattern = re.compile(r"^###\s*\d+(?:\.\d+)*\s*(.+)")
        h4_pattern = re.compile(r"^####\s*\d+(?:\.\d+)*\s*(.+)")

        # 风险/规则关键词
        risk_terms = ("约束", "规则", "异常", "边界", "限制", "错误", "风控", "验证", "校验")

        for line in lines:
            # 标题抽取 -> 功能模块名
            if m := h2_pattern.match(line):
                feature_titles.append(m.group(1))
                continue
            if m := h3_pattern.match(line):
                feature_titles.append(m.group(1))
                continue
            if m := h4_pattern.match(line):
                feature_titles.append(m.group(1))
                continue

            if self.parse_titles_only:
                # 标题模式下，不解析正文以减少噪声
                continue

            # 检查是否为风险相关段落，并抽取词语（简单分词：以非中英文/数字分隔）
            if any(term in line for term in risk_terms):
                risk_tokens = self._simple_tokenize(line)
                risk_indicators.extend(risk_tokens)

        # 全局主题：首段 + 文档整体 Top-N 高频词
        summary_candidates: List[str] = []
        paragraph: List[str] = []
        for seg in lines:
            if seg:
                paragraph.append(seg)
            else:
                if paragraph:
                    break
        if paragraph:
            summary_candidates.append(" ".join(paragraph))

        for seg in summary_candidates:
            tokens = self._simple_tokenize(seg)
            global_topics.extend(tokens)

        # 全文高频词（去停用词后统计）
        all_tokens = self._clean_tokens(self._simple_tokenize(" ".join(lines)))
        freq = Counter(all_tokens)
        for token, _ in freq.most_common(self.global_topic_top_n):
            global_topics.append(token)

        # 去重
        feature_titles = self._dedup(self._clean_tokens(feature_titles))
        global_topics = self._dedup(self._clean_tokens(global_topics))
        risk_indicators = self._dedup(self._clean_tokens(risk_indicators))

        return {
            "feature_titles": feature_titles,
            "global_topics": global_topics,
            "risk_indicators": risk_indicators,
        }

    # ======== LLM 抽取 ========
    def _llm_extract(self, text: str) -> List[str]:
        if not self.llm_client:
            logger.info("DocumentKeywordExtractor: 未提供 llm_client，跳过 LLM 抽取")
            return []

        prompt = LLM_KEYWORD_PROMPT.format(document_text=text)
        try:
            resp = self.llm_client(prompt)
            if not resp:
                logger.warning("DocumentKeywordExtractor: LLM 返回为空")
                return FALLBACK_LLM_KEYWORDS

            # 允许返回 JSON 字符串或 dict
            data = resp
            if isinstance(resp, str):
                try:
                    data = json.loads(resp)
                except json.JSONDecodeError:
                    logger.warning("DocumentKeywordExtractor: LLM 返回非 JSON，尝试提取 JSON 片段")
                    match = re.search(r"\{[\s\S]*\}", resp)
                    if match:
                        data = json.loads(match.group(0))
                    else:
                        return []

            keywords = data.get("keywords") if isinstance(data, dict) else []
            if not isinstance(keywords, list):
                logger.warning("DocumentKeywordExtractor: LLM 返回格式不正确")
                return FALLBACK_LLM_KEYWORDS

            keywords = self._dedup(self._clean_tokens(keywords))
            return keywords[: self.max_llm_keywords]
        except Exception as exc:  # pragma: no cover - 兜底保护
            logger.error("DocumentKeywordExtractor: LLM 抽取失败: %s", exc, exc_info=True)
            return FALLBACK_LLM_KEYWORDS

    # ======== 合并与清洗 ========
    def _merge_keywords(
        self,
        feature_titles: Sequence[str],
        global_topics: Sequence[str],
        risk_indicators: Sequence[str],
        llm_keywords: Sequence[str],
    ) -> List[str]:

        ordered = list(feature_titles) + list(global_topics) + list(risk_indicators) + list(llm_keywords)
        cleaned = self._clean_tokens(ordered)
        # 去重
        deduped = self._dedup(cleaned)
        return deduped

    def _clean_tokens(self, tokens: Iterable[str]) -> List[str]:
        """基础清洗逻辑：去停用词、去空白、过滤标点和过短词"""
        cleaned: List[str] = []
        for token in tokens:
            t = (token or "").strip()
            t = re.sub(r"\s+", " ", t)
            if not t or t in self.stopwords:
                continue
            # 过滤过短/纯标点
            if len(t) <= 1 or re.fullmatch(r"[^\w\u4e00-\u9fa5]+", t):
                continue
            cleaned.append(t)
        return cleaned

    @staticmethod
    def _dedup(tokens: Iterable[str]) -> List[str]:
        """去重并保持原顺序"""
        seen = set()
        result = []
        for t in tokens:
            if t not in seen:
                seen.add(t)
                result.append(t)
        return result

    @staticmethod
    def _simple_tokenize(text: str) -> List[str]:
        """基于正则的简单分词：使用非中英文/数字作为分隔符"""
        parts = re.split(r"[^\w\u4e00-\u9fa5]+", text)
        return [p for p in parts if p]


__all__ = ["DocumentKeywordExtractor", "DEFAULT_STOPWORDS", "LLM_KEYWORD_PROMPT"]


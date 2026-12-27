from typing import Optional, List

from src.utils.content_compressor import compact_prompt_content, clear_prompt_content
import re

# 与 CaseGenerator 共用，便于列表接口与运行时行为一致
FUNCTIONAL_CASE_GENERATION_SYSTEM_PROMPT = (
    "你是专业的功能测试用例专家。严格遵守用户消息中的 Markdown 格式与 P0 规范："
    "依赖链（新建→编辑→查询/搜索→状态类→删除，删除置尾）、P0 单次主操作、"
    "不含边界/异常/并发/批量、禁止跨模块幻觉、步骤与预期具体可执行。"
)
FUNCTIONAL_CASE_OPTIMIZE_SYSTEM_PROMPT = (
    "你是专业的功能测试用例专家，擅长去重合并相似用例，并落实用户消息中的 P0 规范。"
)

# ---------- 可复用规则块（生成 / 优化共用） ----------

_CASE_FIELDS_TEMPLATE = """\
## PRD章节标题（含编号）
### 字段名或测试点类型（字段型写字段；流程型写测试点）
#### 测试点类型（字段型必填；流程型可省略本级）
##### 用例ID：中文可读名称_XX
##### 优先级：P0
##### 功能点：PRD章节标题（与 ## 一致）
##### 归类节点：与 ### 一致
##### 测试点：与 #### 或 ### 的测试点一致
##### 用例依赖：依赖用例ID 或 无
##### 操作步骤：
1. 第一步（每步独占一行，必须编号）
2. 第二步
##### 预期结果：
1. 第一条预期（每条独占一行，必须编号）
2. 第二条预期"""

_P0_RULES = """\
1. **依赖链**：同模块 P0 用「##### 用例依赖」串联；顺序 **新建→编辑→查询/搜索→状态类→删除**；删除步骤/用例置尾；需特定状态时另写构造用例并声明依赖，禁止空洞前置。
2. **粒度**：P0 仅主流程正向、每用例一类核心动作、单一操作对象；边界/异常/并发/批量/多文件多选归 P1/P2（须有 PRD 依据）。
3. **措辞与验证**：步骤写到对象+动作+关键数据；禁止模糊指代；预期结果以单一主验证点为主。
4. **跨模块**：前置/步骤/预期仅写当前功能点相关模块；无 PRD 依据不得引入其它子系统。"""

_NAMING_AND_FEATURE_RULES = """\
- **功能点**：必须等于 PRD 标题白名单原文（含编号），禁止用步骤描述或自创标题。
- **用例ID**：中文可读名称；新增/修改分别在 ID 行末标 `[new]`/`[mod]`；禁止英文 ID 与占位符字面文本。"""

_QUALITY_RULES = """\
- 同功能点去重，禁止矩阵式凑数。
- 禁止视觉样式断言、固定用户名/时间戳/记录ID（除非 PRD 强制）。
- 上传/导入类须写明文件类型；PRD 未写明则标注「文件类型：PRD未明确（不臆造）」。
- 操作步骤只写业务描述，禁止 Playwright/API 语法（如 `page.click()`）。"""

_OUTPUT_RULES = """\
- **依据**：仅基于「核心需求内容」中带章节编号的正文；参考区仅作背景，不得单独扩写用例。
- **冲突**：截图/图示与编号正文冲突时以正文为准；未在正文出现的能力（如导出/打印）不得臆造。
- **覆盖**：引号内 UI 文案、表格行列、数值/时限上限、异常/空状态提示须可追溯；异常类至少 1 条 P1，预期用 PRD 固定文案。
- **结构（强制）**：
  - 字段型：`## 章节` → `### 字段` → `#### 测试点` → `##### 用例ID`
  - 流程型：`## 章节` → `### 测试点` → `##### 用例ID`
  - 禁止输出「未归类用例」；禁止把用例直接挂在 `##` 下而无 `###`
  - 操作步骤/预期结果：每步独占一行，使用 `1.` `2.` 编号；禁止挤在同一行
  - 用例ID 序号可用 `_XX` 占位，但名称须可读；禁止英文 ID"""

_P0_OPTIMIZE_RULES = """\
- 每条用例须有「##### 用例依赖：…」；无依赖写「无」。
- 对齐依赖链与 P0 粒度：批量/边界/异常从 P0 降级或删除无依据项；删除置尾；状态前置拆独立用例。
- 删除跨模块幻觉、模糊指代、脆弱断言；合并相似用例时保留最完整描述。
- 保持输入 Markdown 骨架，仅删重/合并/纠错，禁止改为段落叙述。"""


def _extract_prd_headings(md_text: str) -> List[str]:
    """
    从 PRD Markdown 文本中抽取标题列表，用于作为功能点/目录的白名单。
    仅保留以 # 开头的标题行，去掉 # 之后的完整文本（包含章节编号）。
    """
    headings: List[str] = []
    if not md_text:
        return headings
    for raw in md_text.splitlines():
        line = raw.strip()
        m = re.match(r"^(#{1,4})\s+(.+)$", line)
        if not m:
            continue
        title = m.group(2).strip()
        if title:
            headings.append(title)
    seen = set()
    uniq: List[str] = []
    for h in headings:
        if h in seen:
            continue
        seen.add(h)
        uniq.append(h)
    return uniq


def build_test_case_prompt(
    answer: str,
    context: str,
    content: str,
    reference_content: str = "",
    enable_compression: bool = True,
    max_prompt_length: Optional[int] = None,
    scenario_plan: str = "",
    max_cases_p0: Optional[int] = None,
    max_cases_p1: Optional[int] = None,
    max_cases_total: Optional[int] = None,
    memory_block: str = "",
    test_point_plan: str = "",
) -> str:
    """Construct prompt for test case generation."""
    answer, context, content, reference_content = clear_prompt_content(
        answer, context, content, reference_content
    )

    if enable_compression:
        answer, context, content, reference_content = compact_prompt_content(
            answer, context, content, reference_content, max_prompt_length
        )

    kb_block = f"知识库内容: {answer}\n知识库来源: {context}"
    content_block = "" if not content else f"## 核心需求内容（产品需求详述）\n{content}"

    prd_headings = _extract_prd_headings(content or "")
    headings_block = ""
    if prd_headings:
        headings_list_text = "\n".join(f"- {h}" for h in prd_headings)
        headings_block = f"""
## 功能点 / 目录标题白名单
`#`~`###` 标题与 `##### 功能点：` 必须从下列列表原文拷贝（含编号），禁止自创：
{headings_list_text}
"""

    reference_block = ""
    if reference_content:
        reference_block = f"""
## 参考信息（不直接生成用例）
{reference_content}
"""

    scenario_block = ""
    if test_point_plan and test_point_plan.strip():
        scenario_block = f"""
## 测试点清单（强制，优先于数量上限）
{test_point_plan.strip()}
须覆盖清单全部条目；每条最多 1 用例；按清单层级输出标题树；文案/数值类预期用 PRD 原文；禁止清单外臆造。
"""
    elif scenario_plan:
        scenario_block = f"""
## 场景分层计划（强制）
{scenario_plan.strip()}
仅输出清单内场景，每条最多 1 用例；功能点须为 PRD 模块标题；文案/数值类场景预期用 PRD 原文。
"""

    quantity_block = ""
    # 有测试点清单时不以数量硬上限裁剪覆盖
    if max_cases_total is not None and not (test_point_plan and test_point_plan.strip()):
        p0_limit = max_cases_p0 if max_cases_p0 is not None else 3
        p1_limit = max_cases_p1 if max_cases_p1 is not None else 4
        quantity_block = f"""
## 数量上限
P0 ≤ {p0_limit}，P1 ≤ {p1_limit}，合计 ≤ {max_cases_total}；超出无效，禁止矩阵凑数。
"""

    memory_section = f"\n{memory_block.strip()}\n" if memory_block and memory_block.strip() else ""

    final_prompt = f"""
## 任务
生成 P0+P1 功能用例。知识库与 PRD 均空时仅依需求；有知识库时复用核心逻辑并补 PRD 差异，冲突以 PRD 为准。

## 用例格式（6 字段必填）
```
{_CASE_FIELDS_TEMPLATE}
```

## P0 规范
{_P0_RULES}

## 功能点与命名
{_NAMING_AND_FEATURE_RULES}

## 质量约束
{_QUALITY_RULES}

## 输出要求
{_OUTPUT_RULES}
{headings_block}{scenario_block}{quantity_block}{memory_section}
{kb_block}

{content_block}
{reference_block}
"""

    prompt_length = len(final_prompt)
    estimated_tokens = prompt_length // 4
    print(f"》》》 prompt 开始: 长度={prompt_length} 字符，约 {estimated_tokens} tokens")
    print("》》》 prompt 结束！")
    return final_prompt


def build_optimization_prompt(test_cases_content: str, category: str = None, prd_content: str = "") -> str:
    """构建测试用例优化提示词。"""
    category_display = category if category else "通用"

    prd_headings = _extract_prd_headings(prd_content) if prd_content else []
    headings_block = ""
    if prd_headings:
        headings_list_text = "\n".join(f"- {h}" for h in prd_headings)
        headings_block = f"""
## PRD 标题白名单
纠正 `#`/`##`/`###` 与 `##### 功能点：` 以匹配下列标题，无法纠正则删除：
{headings_list_text}
"""

    return f"""对下列测试用例去重优化：合并语义相似（>80%）用例，保持覆盖与 Markdown 结构。

## P0 对齐
{_P0_OPTIMIZE_RULES}

## 输入
- 产品类别：{category_display}
- 测试用例：
{test_cases_content}
{headings_block}

## 输出
仅输出优化后的用例 Markdown，不要解释性文字。标题层级与 PRD 同级同深。
"""

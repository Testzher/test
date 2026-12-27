# 方案 B：自然语言用例 + 引擎侧稳定化

日期：2026-08-07  
状态：已批准（用户选择方案 B）

## 目标

用例保持自然语言；通过引擎侧确定性能力提高成功率，不把 Playwright 细节写进 Markdown 步骤。

## 范围

1. **可见快照**：`collect_snapshot` 只收集可见可交互节点，减少登录/注册双表单等隐藏控件干扰。
2. **代码规范化**：对 `get_by_placeholder(...)` 在缺少 `exact=` 时自动补上 `exact=True`，消除 Playwright 子串匹配导致的 strict mode violation。
3. **Prompt 辅助**：补充 exact / 可见优先说明；保留已有下拉「打开 + 选选项」规则。
4. **用例**：不强制改写为技术指令；可选把过长步骤收束为自然语言（非阻塞）。

## 非目标

- 不为每条中文句式维护模板库（方案 C）
- 不在 `cases/*.md` 中写 `exact=True` / CSS 选择器

## 数据流

```text
自然语言步骤 → 可见 DOM 快照 → LLM 生成 code → normalize(剥 await + placeholder exact) → 白名单校验 → exec
```

## 验收

- 单元测试：规范化后 `get_by_placeholder("请输入密码")` 含 `exact=True`；已有 `exact=` 不重复。
- 单元测试：snapshot JS 含可见性过滤逻辑。
- 现有 code_executor / planner 测试仍通过。
- 手工/UI：`order` 第 6 步在双密码框 DOM 下不再因 strict 双匹配失败（引擎层可测规范化；完整 UI 回归可选）。

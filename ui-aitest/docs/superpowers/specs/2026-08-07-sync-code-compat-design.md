# Sync 执行器与 LLM 生成代码兼容性设计

**日期：** 2026-08-07  
**状态：** 已批准（方案 C）

## 问题

`code_executor` 使用 Playwright **sync_api** + `exec()` 执行单步代码。LLM 偶发生成：

- 顶层 `await ...` → `SyntaxError: 'await' outside function`
- JS 正则 `/.../` → Python 语法错误
- `re.compile(...)` → `re` 未注入 globals → `NameError`

导致步骤失败并浪费重试。

## 目标

杜绝生成代码与 sync 执行器不兼容：规范化可修复项；规范化后仍非法则拒绝并触发既有重试。

## 方案 C

1. **规范化**：去掉语句前的 `await `
2. **校验**：规范化后若仍含 `ast.Await`、未允许的名字（如 `re`）、非法语法 → `ValueError`
3. **Prompt**：明确 sync_api、禁止 await、禁止 JS 正则与 `re`

## 组件

| 组件 | 职责 |
|------|------|
| `normalize_playwright_code` | 剥 `await`，返回可进一步校验的字符串 |
| `validate_playwright_code` | normalize → parse → 安全/兼容性检查 → 返回最终代码 |
| `execute_playwright_code` | 只执行 validate 返回的代码 |
| `planner._SYSTEM` | 约束模型输出 sync 风格 |

## 行为细则

- `await page.click("x")` → 规范化为 `page.click("x")` 后通过
- 规范化后仍非法 → `ValueError`（runner 既有重试）
- `re.compile(...)` / 未注入名字 → 拒绝
- JS `/.../` → parse 失败 → 拒绝
- 合法 sync 代码行为不变
- 允许的 Name：`page`、`expect`、`True`、`False`、`None`

## 测试

单元测试覆盖：剥 await、拒绝残留 await、拒绝 `re`、拒绝 import、合法 sync 通过。

## 非目标

- 不切换到 async Playwright
- 不做完整 async→sync AST 重写
- 不注入 `re` 模块

# XMind 导出实现计划

> **面向 AI 代理的工作者：** 在本会话内联执行；用户要求不逐项对齐、不频繁 commit。

**目标：** 生成并下载非空 `.xmind` 用例；修复空结果与错误章节抽取。

**架构：** 内部 Markdown → `xmind_exporter` → Zen zip；API/Web 返回二进制；空结果门禁。

**技术栈：** Python、zipfile/json、FastAPI、pytest、xmindparser（读回校验）

## 文件

| 文件 | 职责 |
|------|------|
| `src/utils/xmind_exporter.py` | MD→树→写 `.xmind` |
| `tests/test_xmind_exporter.py` | 导出与解析回读 |
| `tests/test_feature_extract_fallback.py` | 无核心章节时抽 `##` 模块 |
| `src/utils/read_file.py` | 落盘 `.xmind`、空门禁、章节兜底 |
| `src/api/main.py` | 返回 xmind 附件 |
| `static/web/index.html` | 下载 xmind |
| `config/settings.yaml` | 扩参考过滤词 |
| `README.md` | 文档更新 |

### 任务概要

1. TDD 实现 `xmind_exporter`
2. 章节兜底 + 空结果门禁
3. API/Web/落盘切换 xmind
4. README + settings
5. pytest 验证

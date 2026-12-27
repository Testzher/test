# 任务 8 审查报告：Web 页「执行用例」

**审查时间：** 2026-08-08  
**审查方式：** 只读；对照简报、实现报告、diff 及 `static/web/index.html` 全文；交叉核对 `src/api/main.py` / `job_store.py` API 契约；无 git

---

## 结论摘要

| 维度 | 结论 |
|------|------|
| **规格合规性** | ✅ 符合（步骤 1–4 与重点核对项均到位） |
| **任务质量** | **通过**（可联调；2 项 Minor 建议） |

UI 四要素、X-Run-Id 读取、2s 轮询、按钮禁用/重试、报告链接与生成/XMind 下载逻辑均正确接入；样式为简洁 panel，无仪表盘。无 Critical / Important。

---

## 规格合规性检查

### 简报要求对照

| 要求 | 状态 | 核实依据 |
|------|------|----------|
| `base-url-input` / `execute-btn`(默认 disabled) / `exec-status` / `report-link`(默认隐藏) | ✅ | ```189:204:static/web/index.html``` |
| 生成成功后读 `X-Run-Id` → 启用执行按钮 | ✅ | ```374:381:static/web/index.html``` |
| `POST /execute-test-cases/` Form `run_id`/`base_url` | ✅ | ```397:404``` |
| 解析 `job_id`；每 2s `GET /execute-test-cases/{job_id}` | ✅ | ```417:419```；`POLL_MS = 2000` |
| rewriting/running 文案；done/failed 摘要 | ✅ | ```426:443```；`formatJobSummary` |
| 有 `report_url` 显示「打开报告」`target=_blank` | ✅ | ```434:438```；`rel="noopener noreferrer"` |
| finally 恢复 `executeBtn` 允许重试 | ✅ | ```447:449```：`disabled = !lastRunId` |
| 保留原生成与 XMind 下载逻辑 | ✅ | ```307:386``` 未删改核心校验与 `downloadBlob` |
| 无 git / 不 commit | ✅ | 符合全局约束 |

### 重点核对（审查委托项）

| 项 | 状态 | 说明 |
|----|------|------|
| X-Run-Id | ✅ | 生成成功路径 `headers.get("X-Run-Id")`；缺 header 时禁用按钮并 error 提示 |
| 轮询 | ✅ | pending/rewriting/running/done/failed/unknown 分支完整；`encodeURIComponent(jobId)` |
| 按钮禁用 | ✅ | 初始 disabled；有 run_id 启用；执行中禁用；结束按 `lastRunId` 恢复 |
| 报告链接 | ✅ | CSS 默认隐藏；`showReportLink`/`hideReportLink`；新执行/新生成时隐藏 |
| 生成流程未破坏 | ✅ | blob/ZIP/JSON 校验、Content-Disposition 文件名、submitBtn finally 均保留 |
| YAGNI / 无复杂仪表盘 | ✅ | 单 panel + 状态文案 + 可选链接；无图表/多 tab |

### 与后端契约一致性

| 项 | 状态 | 说明 |
|----|------|------|
| 响应头暴露 | ✅ | 后端 `Access-Control-Expose-Headers: X-Run-Id, Content-Disposition`（任务 7） |
| 启动响应 `{job_id}` | ✅ | 与 ```342:342:src/api/main.py``` 一致 |
| 轮询 JSON 字段 | ✅ | `status` / `rewrite` / `execution` / `report_url` / `message` 与 JobStore 一致 |
| 报告 URL 相对路径 | ✅ | `/execute-reports/{job_id}/report.html` 同源可开 |

---

## 发现与建议

### Critical（必须修复）

无。

### Important（应该修复）

无。

### Minor（锦上添花）

1. **重新生成期间仍可执行旧 run**
   - File: ```319:321``` / ```389:390```
   - 问题：新一轮生成只 `hideReportLink()`，未禁用 `executeBtn`；若已有 `lastRunId`，生成进行中仍可点对旧 run 发起执行。
   - 修复：生成开始时 `executeBtn.disabled = true`，成功且有 run_id 再启用。

2. **失败 job 仍可能展示报告链接**
   - File: ```436:438```
   - 问题：JobStore 创建即设 `report_url`，改写阶段失败时报告文件可能尚未生成，链接或 404。
   - 修复：后端仅在报告落盘后返回 URL，或前端仅在 `done` 时展示（简报允许 failed 展示，可保持现状并文档说明）。

3. **首次轮询固定延迟 2s** — 可接受；若需更快首帧可首次立即 GET 再 sleep。

4. **无自动化浏览器/E2E 测试** — 简报仅要求本地页签检查，范围合规。

---

## 审查结论

**任务质量：通过** — 规格项齐备，与任务 7 API 契约对齐，生成链路未回归；上述 Minor 不影响联调，可按优先级择机优化。

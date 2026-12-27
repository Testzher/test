# 任务 8 报告：Web 页「执行用例」

**已完成** — 静态检查通过：`base-url-input` / `execute-btn`(默认 disabled) / `exec-status` / `report-link` / `X-Run-Id` / 2s 轮询均已接入。

| 项 | 说明 |
|----|------|
| `static/web/index.html` | 生成表单下方新增「执行用例」面板；保留原生成与 XMind 下载逻辑 |
| 生成成功 | 读取响应头 `X-Run-Id` → 启用执行按钮并提示 run_id |
| 执行 | `POST /execute-test-cases/`（Form: `run_id`/`base_url`）→ 每 2s 轮询 job |
| 状态展示 | rewriting/running 文案；done/failed 展示 rewrite/execution 摘要；有 `report_url` 则显示「打开报告」 |
| 视觉 | 沿用绿强调与简洁 panel，非仪表盘 |

无 git commit。

## 本地验证（可选）

```powershell
cd "e:\0420\functional-case-generator copy"
python -m src.app --api --port 8000
```

浏览器打开 `http://127.0.0.1:8000/`：生成区与执行区可见；未生成时「执行用例」禁用；生成成功后可填 BASE_URL 并执行。

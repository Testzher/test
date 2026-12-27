### 任务 8：Web 页「执行用例」

**文件：**
- 修改：`static/web/index.html`

- [ ] **步骤 1：UI 区块**

在生成表单下方增加（生成成功后启用）：

- 输入：`id="base-url-input"`，placeholder 如「被测地址，可留空则用 ui-aitest/.env」
- 按钮：`id="execute-btn"`，默认 `disabled`
- 状态：`id="exec-status"`
- 链接：`id="report-link"`（默认隐藏）

- [ ] **步骤 2：生成成功后保存 run_id**

```javascript
let lastRunId = null;
// 在 generate fetch 成功后：
lastRunId = response.headers.get("X-Run-Id");
if (lastRunId) {
  executeBtn.disabled = false;
  setExecStatus("已生成，可填写 BASE_URL 后执行用例。run_id=" + lastRunId);
} else {
  setExecStatus("未返回 run_id，请重启服务后再生成。", "error");
}
```

- [ ] **步骤 3：执行与轮询**

```javascript
executeBtn.addEventListener("click", async function () {
  if (!lastRunId) return;
  executeBtn.disabled = true;
  const fd = new FormData();
  fd.append("run_id", lastRunId);
  fd.append("base_url", (baseUrlInput.value || "").trim());
  const start = await fetch("/execute-test-cases/", { method: "POST", body: fd });
  // 解析 job_id
  // 每 2s GET /execute-test-cases/{job_id}
  // rewriting/running 更新文案
  // done/failed：展示 rewrite/execution 摘要；若 report_url 则显示「打开报告」target=_blank
  // finally：executeBtn.disabled = false（failed/done 后允许重试）
});
```

- [ ] **步骤 4：本地打开页签检查**

运行：`python -m src.app --api --port 8000`  
浏览器打开 `http://127.0.0.1:8000/`  
确认：生成区与执行区可见；未生成时执行按钮禁用。

---


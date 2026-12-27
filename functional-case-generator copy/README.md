# 功能用例生成器

基于需求文档 / PRD 自动生成功能测试用例。默认使用 **DeepSeek（OpenAI 兼容接口）**，也可切换百炼等兼容服务；**不依赖本地知识库**；通过上传或本地文件路径提供文档即可。

## 功能模块

| 模块 | 说明 |
|------|------|
| 文档解析 | 支持 `.doc` / `.docx` / `.md` / `.txt`，提取需求章节 |
| 用例生成 | 按 PRD 测点清单生成用例；导图层级为「章节→字段/测试点→用例」；步骤分行编号、用例 ID 全局连续 |
| Web 上传页 | 浏览器打开 `/`，上传文档后自动下载生成的 **XMind** 用例 |
| API 上传 | `POST /generate-test-cases/` 上传需求/PRD，返回 `.xmind` 附件 |
| CLI | `run_generate.py` / `src/app.py` 本地文件路径生成 |
| 知识库 | 代码保留，**默认关闭**；可用 `--use-kb` 或 API 参数临时开启 |

## 快速开始

### 1. 安装依赖

```bash
cd "functional-case-generator copy"
pip install -r requirements.txt
```

### 2. 配置 LLM（默认 DeepSeek）

```bash
cp .env.example .env
# 编辑 .env，填写：
# LLM_API_KEY=sk-你的DeepSeek密钥
# LLM_MODEL=deepseek-chat
# LLM_BASE_URL=https://api.deepseek.com/chat/completions
```

Key 获取：https://platform.deepseek.com/api_keys  

也可用环境变量覆盖：`LLM_API_KEY`、`LLM_MODEL`、`LLM_BASE_URL`。若改用百炼，请把 Key 与专属 Host 成对写入，且 URL 建议带 `/chat/completions`。

### 3. 生成用例

**Web 上传页（推荐普通用户）：**

```bash
python -m src.app --api --port 8000
# 浏览器打开：http://127.0.0.1:8000/
# 选择需求文档 →「生成并下载 XMind」→ 等待完成后自动下载 .xmind
```

**API（上传文档）：**

```bash
python -m src.app --api --port 8000
# 然后：
curl -X POST "http://127.0.0.1:8000/generate-test-cases/" \
  -F "file=@./docs/example_prd.md" \
  -o cases.xmind
```

**CLI（本地文档路径）：**

```bash
python run_generate.py --prd docs/example_prd.md
# 或
python -m src.app path/to/需求文档.docx
```

产物默认写入 `output/functional_cases/generated/*.xmind`。

若生成结果为空（例如 API Key 无效 / 未识别到可测模块），接口会返回错误，**不会再下载空文件**。

**若提示 401：** 百炼新版 Key 以 `sk-ws-` 开头，须与创建弹窗里的 **API Host** 成对配置，不能只用通用 `dashscope.aliyuncs.com`：

```bash
DASHSCOPE_API_KEY=sk-ws-你的密钥
LLM_MODEL=qwen3.7-plus   # 或控制台可用的模型 ID
LLM_BASE_URL=https://{你的WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions
```

保存后必须**重启** `python -m src.app --api --port 8000`。

**若下载的 `.xmind` 用 XMind 打开后中心主题空白：** 多半是仍在使用旧进程（返回 JSON 却被存成 `.xmind`）。请先结束占用端口的旧服务再启动：

```bash
# Windows 查找并结束占用 8000 的进程后重启
netstat -ano | findstr :8000
# taskkill /PID <pid> /F
python -m src.app --api --port 8000
```

合法 `.xmind` 应为 ZIP（文件头 `PK`），体积通常远大于 1KB。

## Web 一键执行

生成 XMind 后，可在同一 Web 页将本次用例改写为 ui-aitest 可执行 Markdown，并子进程跑 Playwright，打开 HTML 报告。

### 前置配置

1. **生成器 `.env`**：设置 `UI_AITEST_ROOT` 指向本机 `ui-aitest` 仓库根目录（也可用 `config/settings.yaml` 中 `ui_aitest.root`；环境变量优先）。

```bash
# 生成器 .env 示例
UI_AITEST_ROOT=E:/0420/ui-aitest
```

2. **ui-aitest**：已 `pip install -r requirements.txt`，并执行 `playwright install`（或按该项目说明配置本机 Chrome）。其自身 `.env` 需配置 LLM（`LLM_API_KEY` / `LLM_MODEL` / `LLM_BASE_URL`），以及可选默认 `BASE_URL`。

3. **`ui_aitest.python_exe`**：`config/settings.yaml`（或默认 `python`）必须能导入 ui-aitest 的依赖（playwright 等）。建议指向 ui-aitest 虚拟环境解释器，例如 `E:/0420/ui-aitest/.venv/Scripts/python.exe`（Linux/macOS 则为 `.venv/bin/python`）。

### LLM 分工

| 阶段 | 使用哪边配置 |
|------|----------------|
| 功能用例 → ui-aitest Markdown（二次改写） | **生成器**侧 `LLM_*` |
| Playwright 代码生成（codegen） | **ui-aitest**侧 `LLM_*` |

两边 Key / 模型可不同；缺任一端可用 Key 时，对应阶段会失败。

### Web 操作流程

```bash
python -m src.app --api --port 8000
# 浏览器打开：http://127.0.0.1:8000/
```

1. 上传需求文档 → **生成并下载 XMind**（成功后页面会拿到 `run_id`，「执行用例」可用）。
2. （可选）填写被测站点 **BASE_URL**；不填则回退 ui-aitest `.env` 中的 `BASE_URL`。
3. 点击 **执行用例** → 后台 job（`rewriting` → `running` → `done` / `failed`）。
4. 完成后通过页面链接打开报告：`/execute-reports/{job_id}/report.html`。

仅生成 XMind、不点执行时，行为与原先一致。

### 注册/登录页入口约定

二次改写后会规范化页面入口，避免执行器停在首页却找不到注册表单：

- **注册相关**：`base_url` 写为 `${BASE_URL}#/login?type=register`，第一步为「确认当前在「注册」Tab…」
- **从首页进入**：保留 `base_url: ${BASE_URL}`，第一步写「点击「免费注册」」或「点击「请登录」」
- 禁止只写「打开注册页面」这类无 URL/无点击的模糊步骤
- **注册成功断言**：不依赖约 3 秒消失的 Toast「注册成功，请登录」；改为断言已切「登录」Tab（可见登录按钮、确认密码框不可见）及手机号回填

ui-aitest 的 `resolve_base_url` 支持 `${BASE_URL}` 嵌入 hash 路由。

## 知识库说明

- 默认 `knowledge_base.enabled: false`，生成仅依据上传/本地需求文档。
- 如需临时启用：CLI 加 `--use-kb --category <类别>`；API 表单传 `use_knowledge_base=true`。
- 知识库相关代码与配置保留，后续可按需清理。

## 页面 / 数据流（简要）

```
浏览器 Web 页（/）或 API/CLI
    → 需求/PRD 文档（上传或本地路径）
    → 解析为 Markdown 章节
    → CaseGenerator（DashScope Qwen）
    → 内部 Markdown 合并 / 校验
    → 导出 XMind Zen（下载 / 落盘）
```

## XMind 导图结构

```
中心主题（文档名）
└─ 模块
   └─ 用例标题（用例ID）
      ├─ 优先级 / 前置条件 / …
      ├─ 操作步骤 → 1. / 2. …
      └─ 预期结果 → 1. / 2. …
```

## 主要依赖

- FastAPI / Uvicorn（API）
- httpx（DashScope OpenAI 兼容调用）
- python-docx（Word 解析）
- xmindparser（可选，用于校验读回）
- PyYAML / python-dotenv（配置）

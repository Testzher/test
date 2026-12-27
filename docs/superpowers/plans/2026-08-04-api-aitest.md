# api-aitest 接口自动化脚手架 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 在 `e:\0420\api-aitest\` 落地对齐 `api-testing.mdc` 的 pytest + requests 脚手架：Bearer 登录客户端、fixtures、参数化、HTML 报告、日志；用例默认 skip，不依赖真实服务。

**架构：** 配置与路径集中在 `config.py`；`ApiClient` 基于 Session 统一发请求并注入 Bearer；`assertions` / `logger` 为无副作用工具；`conftest` 组装 fixtures；`test_user.py` 用 JSON 参数化表达四类场景骨架。纯逻辑用单元测试 TDD；业务用例标记 skip，用整包 `pytest` 验收报告与日志产物。

**技术栈：** Python 3、pytest、requests、pytest-html、标准库 logging；单元测试可用 `unittest.mock`（无需额外依赖）。

**规格：** `docs/superpowers/specs/2026-08-04-api-aitest-design.md`

**说明：** 若仓库尚未 `git init`，跳过各任务的 Commit 步骤，或先初始化后再提交。

---

## 文件结构（将创建）

| 文件 | 职责 |
|---|---|
| `api-aitest/requirements.txt` | 依赖锁定列表 |
| `api-aitest/pytest.ini` | pytest / html 报告默认参数 |
| `api-aitest/.gitignore` | 忽略 reports/logs 产物与缓存 |
| `api-aitest/config.py` | Base URL、路径、账号、日志级别等 |
| `api-aitest/utils/__init__.py` | 包标识 |
| `api-aitest/utils/logger.py` | 日志初始化与脱敏 |
| `api-aitest/utils/assertions.py` | 状态码/结构/字段/错误信息断言 |
| `api-aitest/utils/api_client.py` | Session、login、统一 request |
| `api-aitest/conftest.py` | fixtures |
| `api-aitest/data/test_data.json` | 参数化数据 |
| `api-aitest/tests/__init__.py` | 包标识（可选空文件） |
| `api-aitest/tests/test_user.py` | TestUser 骨架（skip） |
| `api-aitest/tests/unit/test_logger.py` | logger 单元测试 |
| `api-aitest/tests/unit/test_assertions.py` | assertions 单元测试 |
| `api-aitest/tests/unit/test_api_client.py` | ApiClient 单元测试（mock） |
| `api-aitest/reports/.gitkeep` | 保留目录 |
| `api-aitest/logs/.gitkeep` | 保留目录 |
| `api-aitest/README.md` | 安装、运行、接入说明 |

---

### 任务 1：项目骨架与配置

**文件：**
- 创建：`api-aitest/requirements.txt`
- 创建：`api-aitest/pytest.ini`
- 创建：`api-aitest/.gitignore`
- 创建：`api-aitest/config.py`
- 创建：`api-aitest/utils/__init__.py`
- 创建：`api-aitest/tests/__init__.py`
- 创建：`api-aitest/tests/unit/__init__.py`
- 创建：`api-aitest/reports/.gitkeep`
- 创建：`api-aitest/logs/.gitkeep`

- [ ] **步骤 1：创建目录与依赖/配置文件**

`api-aitest/requirements.txt`：

```text
pytest>=8.0.0
requests>=2.31.0
pytest-html>=4.1.0
```

`api-aitest/pytest.ini`：

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = -v --html=reports/report.html --self-contained-html
log_cli = true
log_cli_level = INFO
```

`api-aitest/.gitignore`：

```text
__pycache__/
*.py[cod]
.pytest_cache/
.venv/
venv/
reports/*
!reports/.gitkeep
logs/*
!logs/.gitkeep
*.log
```

`api-aitest/config.py`：

```python
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent

BASE_URL = "https://api.example.com"
TIMEOUT = 10

LOGIN_PATH = "/api/login"
USER_INFO_PATH = "/api/user/info"
TOKEN_JSON_PATH = "token"

USERNAME = "demo_user"
PASSWORD = "demo_password"

LOG_LEVEL = "INFO"
LOG_DIR = ROOT_DIR / "logs"
LOG_FILE = LOG_DIR / "api-test.log"
REPORT_DIR = ROOT_DIR / "reports"
DATA_FILE = ROOT_DIR / "data" / "test_data.json"
```

空文件：`utils/__init__.py`、`tests/__init__.py`、`tests/unit/__init__.py`、`reports/.gitkeep`、`logs/.gitkeep`。

- [ ] **步骤 2：安装依赖并确认 pytest 可启动**

```powershell
cd e:\0420\api-aitest
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest --collect-only
```

预期：能启动；暂无用例时可提示 collected 0，或仅有空包无错误退出码 5（no tests）——可接受。若 exit code 5，任务 2 起会有测试。

- [ ] **步骤 3：Commit（若已有 git）**

```bash
git add api-aitest
git commit -m "chore: scaffold api-aitest project layout and config"
```

---

### 任务 2：日志模块（TDD）

**文件：**
- 创建：`api-aitest/tests/unit/test_logger.py`
- 创建：`api-aitest/utils/logger.py`

- [ ] **步骤 1：编写失败的测试**

`api-aitest/tests/unit/test_logger.py`：

```python
import logging
from pathlib import Path

from utils.logger import get_logger, mask_secret


def test_mask_secret_short_and_long():
    assert mask_secret("") == "***"
    assert mask_secret("ab") == "***"
    assert mask_secret("abcdefgh") == "ab****gh"


def test_get_logger_writes_file(tmp_path, monkeypatch):
    log_file = tmp_path / "api-test.log"
    monkeypatch.setattr("utils.logger.LOG_FILE", log_file)
    monkeypatch.setattr("utils.logger.LOG_DIR", tmp_path)
    monkeypatch.setattr("utils.logger.LOG_LEVEL", "INFO")

    logger = get_logger("test_logger_unique")
    logger.info("hello-scaffold")

    for h in list(logger.handlers):
        h.flush()

    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "hello-scaffold" in content
```

- [ ] **步骤 2：运行测试验证失败**

```powershell
cd e:\0420\api-aitest
pytest tests/unit/test_logger.py -v --html=reports/report.html --self-contained-html
```

预期：FAIL（`ModuleNotFoundError: utils.logger` 或类似）。

- [ ] **步骤 3：编写最少实现代码**

`api-aitest/utils/logger.py`：

```python
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import LOG_DIR, LOG_FILE, LOG_LEVEL

_LOGGERS = {}


def mask_secret(value: str, visible: int = 2) -> str:
    if not value or len(value) <= visible * 2:
        return "***"
    return f"{value[:visible]}{'*' * 4}{value[-visible:]}"


def get_logger(name: str = "api-aitest") -> logging.Logger:
    if name in _LOGGERS:
        return _LOGGERS[name]

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))
    logger.propagate = False

    if not logger.handlers:
        fmt = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        file_handler = RotatingFileHandler(
            LOG_FILE, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        logger.addHandler(console)
        logger.addHandler(file_handler)

    _LOGGERS[name] = logger
    return logger
```

注意：`pytest` 需能 import `config` / `utils`。在 `conftest.py` 尚未就绪前，于 `pytest.ini` 增加：

```ini
pythonpath = .
```

（本任务步骤 3 一并写入 `pytest.ini`。）

- [ ] **步骤 4：运行测试验证通过**

```powershell
pytest tests/unit/test_logger.py -v
```

预期：PASS（2 passed）。

- [ ] **步骤 5：Commit**

```bash
git add api-aitest/utils/logger.py api-aitest/tests/unit/test_logger.py api-aitest/pytest.ini
git commit -m "feat: add logging helper with secret masking"
```

---

### 任务 3：断言工具（TDD）

**文件：**
- 创建：`api-aitest/tests/unit/test_assertions.py`
- 创建：`api-aitest/utils/assertions.py`

- [ ] **步骤 1：编写失败的测试**

```python
import pytest
from types import SimpleNamespace

from utils.assertions import (
    assert_status_code,
    assert_json_keys,
    assert_field_equals,
    assert_error_message,
)


def _resp(status_code=200, json_data=None, text=""):
    return SimpleNamespace(
        status_code=status_code,
        text=text,
        json=lambda: json_data if json_data is not None else {},
    )


def test_assert_status_code_pass_and_fail():
    assert_status_code(_resp(200), 200)
    with pytest.raises(AssertionError):
        assert_status_code(_resp(500), 200)


def test_assert_json_keys():
    assert_json_keys(_resp(json_data={"code": 0, "data": {}}), ["code", "data"])
    with pytest.raises(AssertionError):
        assert_json_keys(_resp(json_data={"code": 0}), ["code", "msg"])


def test_assert_field_equals_nested():
    resp = _resp(json_data={"data": {"name": "alice"}})
    assert_field_equals(resp, "data.name", "alice")
    with pytest.raises(AssertionError):
        assert_field_equals(resp, "data.name", "bob")


def test_assert_error_message():
    resp = _resp(json_data={"msg": "invalid password"})
    assert_error_message(resp, "invalid password", message_key="msg")
    with pytest.raises(AssertionError):
        assert_error_message(resp, "not found", message_key="msg")
```

- [ ] **步骤 2：运行测试验证失败**

```powershell
pytest tests/unit/test_assertions.py -v
```

预期：FAIL（模块不存在）。

- [ ] **步骤 3：编写最少实现代码**

`api-aitest/utils/assertions.py`：

```python
from typing import Any, Iterable


def _get_by_path(data: dict, path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise AssertionError(f"缺少字段路径: {path}")
        cur = cur[part]
    return cur


def assert_status_code(response, expected: int) -> None:
    actual = response.status_code
    assert actual == expected, f"状态码期望 {expected}，实际 {actual}，body={response.text[:500]}"


def assert_json_keys(response, keys: Iterable[str]) -> None:
    body = response.json()
    missing = [k for k in keys if k not in body]
    assert not missing, f"响应缺少字段: {missing}，body={body}"


def assert_field_equals(response, path: str, expected: Any) -> None:
    body = response.json()
    actual = _get_by_path(body, path)
    assert actual == expected, f"字段 {path} 期望 {expected!r}，实际 {actual!r}"


def assert_error_message(response, expected_substr: str, message_key: str = "msg") -> None:
    body = response.json()
    actual = _get_by_path(body, message_key)
    assert expected_substr in str(actual), (
        f"错误信息期望包含 {expected_substr!r}，实际 {actual!r}"
    )
```

- [ ] **步骤 4：运行测试验证通过**

```powershell
pytest tests/unit/test_assertions.py -v
```

预期：PASS。

- [ ] **步骤 5：Commit**

```bash
git add api-aitest/utils/assertions.py api-aitest/tests/unit/test_assertions.py
git commit -m "feat: add API response assertion helpers"
```

---

### 任务 4：API 客户端（TDD + mock）

**文件：**
- 创建：`api-aitest/tests/unit/test_api_client.py`
- 创建：`api-aitest/utils/api_client.py`

- [ ] **步骤 1：编写失败的测试**

```python
from unittest.mock import MagicMock, patch

import pytest

from utils.api_client import ApiClient, dig


def test_dig_nested():
    assert dig({"data": {"token": "abc"}}, "data.token") == "abc"
    assert dig({"token": "x"}, "token") == "x"
    with pytest.raises(KeyError):
        dig({"a": 1}, "b")


@patch("utils.api_client.requests.Session")
def test_login_sets_bearer_header(mock_session_cls):
    session = MagicMock()
    mock_session_cls.return_value = session
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"token": "jwt-token-value"}
    resp.text = '{"token":"jwt-token-value"}'
    session.request.return_value = resp

    client = ApiClient(base_url="https://api.example.com", timeout=5)
    client.login("u", "p")

    assert client.token == "jwt-token-value"
    assert session.headers["Authorization"] == "Bearer jwt-token-value"


@patch("utils.api_client.requests.Session")
def test_get_calls_session_request(mock_session_cls):
    session = MagicMock()
    mock_session_cls.return_value = session
    resp = MagicMock(status_code=200, text="{}")
    resp.json.return_value = {}
    session.request.return_value = resp

    client = ApiClient(base_url="https://api.example.com")
    client.get("/api/user/info")

    args, kwargs = session.request.call_args
    assert args[0] == "GET"
    assert args[1] == "https://api.example.com/api/user/info"
```

- [ ] **步骤 2：运行测试验证失败**

```powershell
pytest tests/unit/test_api_client.py -v
```

预期：FAIL。

- [ ] **步骤 3：编写最少实现代码**

`api-aitest/utils/api_client.py`：

```python
import time
from typing import Any, Optional

import requests

from config import BASE_URL, LOGIN_PATH, TIMEOUT, TOKEN_JSON_PATH
from utils.logger import get_logger, mask_secret

logger = get_logger("api_client")


def dig(data: dict, path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(path)
        cur = cur[part]
    return cur


class ApiClient:
    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout: int = TIMEOUT,
        token_json_path: str = TOKEN_JSON_PATH,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token_json_path = token_json_path
        self.token: Optional[str] = None
        self.session = requests.Session()

    def login(self, username: str, password: str) -> requests.Response:
        payload = {"username": username, "password": password}
        logger.info(
            "login user=%s password=%s",
            username,
            mask_secret(password),
        )
        resp = self.request("POST", LOGIN_PATH, json=payload)
        body = resp.json()
        token = dig(body, self.token_json_path)
        self.token = str(token)
        self.session.headers["Authorization"] = f"Bearer {self.token}"
        logger.info("login ok token=%s", mask_secret(self.token))
        return resp

    def clear_auth(self) -> None:
        self.token = None
        self.session.headers.pop("Authorization", None)

    def get(self, path: str, **kwargs) -> requests.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> requests.Response:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs) -> requests.Response:
        return self.request("PUT", path, **kwargs)

    def delete(self, path: str, **kwargs) -> requests.Response:
        return self.request("DELETE", path, **kwargs)

    def request(self, method: str, path: str, **kwargs) -> requests.Response:
        url = path if path.startswith("http") else f"{self.base_url}/{path.lstrip('/')}"
        kwargs.setdefault("timeout", self.timeout)
        start = time.time()
        try:
            resp = self.session.request(method.upper(), url, **kwargs)
        except requests.RequestException as exc:
            logger.exception("request failed method=%s url=%s err=%s", method, url, exc)
            raise
        elapsed_ms = int((time.time() - start) * 1000)
        logger.info(
            "method=%s url=%s status=%s elapsed_ms=%s",
            method.upper(),
            url,
            resp.status_code,
            elapsed_ms,
        )
        return resp
```

- [ ] **步骤 4：运行测试验证通过**

```powershell
pytest tests/unit/test_api_client.py -v
```

预期：PASS。

- [ ] **步骤 5：Commit**

```bash
git add api-aitest/utils/api_client.py api-aitest/tests/unit/test_api_client.py
git commit -m "feat: add ApiClient with Bearer login"
```

---

### 任务 5：测试数据与 fixtures

**文件：**
- 创建：`api-aitest/data/test_data.json`
- 创建：`api-aitest/conftest.py`

- [ ] **步骤 1：写入测试数据**

`api-aitest/data/test_data.json`：

```json
{
  "login_cases": [
    {
      "case_id": "login_ok",
      "username": "demo_user",
      "password": "demo_password",
      "expected_status": 200
    },
    {
      "case_id": "login_wrong_password",
      "username": "demo_user",
      "password": "wrong",
      "expected_status": 401,
      "expected_msg_contains": "password"
    },
    {
      "case_id": "login_missing_username",
      "username": "",
      "password": "demo_password",
      "expected_status": 400,
      "expected_msg_contains": "username"
    }
  ],
  "user_info_unauthorized": {
    "expected_status": 401
  },
  "user_disabled_placeholder": {
    "username": "disabled_user",
    "password": "demo_password",
    "expected_status": 403,
    "expected_msg_contains": "disabled",
    "note": "待业务确认：用户禁用态错误码与文案"
  }
}
```

- [ ] **步骤 2：编写 conftest fixtures**

`api-aitest/conftest.py`：

```python
import json
from pathlib import Path

import pytest

from config import DATA_FILE, PASSWORD, USERNAME
from utils.api_client import ApiClient
from utils.logger import get_logger

logger = get_logger("conftest")


@pytest.fixture(scope="session")
def test_data():
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def user_credentials():
    return {"username": USERNAME, "password": PASSWORD}


@pytest.fixture
def api_client():
    client = ApiClient()
    yield client
    client.clear_auth()


@pytest.fixture
def auth_client(api_client, user_credentials):
    api_client.login(user_credentials["username"], user_credentials["password"])
    return api_client


@pytest.fixture(scope="session", autouse=True)
def _ensure_dirs():
    Path("reports").mkdir(exist_ok=True)
    Path("logs").mkdir(exist_ok=True)
    logger.info("test session start")
```

- [ ] **步骤 3：冒烟 import**

```powershell
cd e:\0420\api-aitest
python -c "from conftest import test_data; print('ok')"
```

预期：打印 `ok`（或改用 `pytest tests/unit -q` 仍全部通过）。

- [ ] **步骤 4：Commit**

```bash
git add api-aitest/data/test_data.json api-aitest/conftest.py
git commit -m "feat: add fixtures and parameterized test data"
```

---

### 任务 6：用户接口用例骨架（skip + 参数化）

**文件：**
- 创建：`api-aitest/tests/test_user.py`

- [ ] **步骤 1：编写 TestUser（默认 skip）**

```python
import pytest

from config import USER_INFO_PATH
from utils.assertions import (
    assert_error_message,
    assert_status_code,
)


pytestmark = pytest.mark.skip(reason="待接入真实接口")


def _login_cases():
    # 延迟加载，避免 collect 阶段路径问题；实际由 fixture 提供更稳妥
    import json
    from config import DATA_FILE

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return data["login_cases"]


class TestUser:
    @pytest.mark.parametrize("case", _login_cases(), ids=lambda c: c["case_id"])
    def test_login_scenarios(self, api_client, case):
        resp = api_client.login(case["username"], case["password"])
        assert_status_code(resp, case["expected_status"])
        if case.get("expected_msg_contains"):
            assert_error_message(resp, case["expected_msg_contains"])

    def test_get_user_info_when_logged_in(self, auth_client):
        resp = auth_client.get(USER_INFO_PATH)
        assert_status_code(resp, 200)

    def test_get_user_info_unauthorized(self, api_client, test_data):
        resp = api_client.get(USER_INFO_PATH)
        assert_status_code(resp, test_data["user_info_unauthorized"]["expected_status"])

    def test_login_disabled_user_placeholder(self, api_client, test_data):
        case = test_data["user_disabled_placeholder"]
        resp = api_client.login(case["username"], case["password"])
        assert_status_code(resp, case["expected_status"])
        assert_error_message(resp, case["expected_msg_contains"])
```

- [ ] **步骤 2：运行整包测试**

```powershell
cd e:\0420\api-aitest
pytest
```

预期：
- `tests/unit/*` 全部 PASSED
- `tests/test_user.py` 全部 SKIPPED
- 生成 `reports/report.html`
- `logs/` 下可能有日志（session fixture 会写）

- [ ] **步骤 3：Commit**

```bash
git add api-aitest/tests/test_user.py
git commit -m "feat: add skipped parameterized TestUser skeleton"
```

---

### 任务 7：README 与验收

**文件：**
- 创建：`api-aitest/README.md`

- [ ] **步骤 1：编写 README**

内容需包含（中英文之间加空格）：

1. 项目简介与目录结构
2. 环境：Python 3.10+ 建议；`python -m venv .venv`；`pip install -r requirements.txt`
3. 运行：`pytest`；报告路径 `reports/report.html`；日志 `logs/api-test.log`
4. 接入真实接口步骤：改 `config.py` 的 `BASE_URL` / 路径 / `TOKEN_JSON_PATH` / 账号；去掉 `tests/test_user.py` 中 `pytestmark` skip；按实际响应调整 `data/test_data.json` 期望值
5. 规范说明：对齐仓库内 `api-testing.mdc`；命名 `test_*.py` / `Test*` / `test_场景`

- [ ] **步骤 2：最终验收命令**

```powershell
cd e:\0420\api-aitest
pytest
```

验收清单：

- [ ] unit 测试全部通过
- [ ] `TestUser` 显示 skipped
- [ ] 存在 `reports/report.html`
- [ ] 存在可读的 `logs/api-test.log`（或至少 logger 单测写入过）
- [ ] README 可独立指导新人跑通

- [ ] **步骤 3：更新规格状态（可选）**

将 `docs/superpowers/specs/2026-08-04-api-aitest-design.md` 状态改为「已批准 / 实现中」或「已实现」。

- [ ] **步骤 4：Commit**

```bash
git add api-aitest/README.md docs/superpowers/specs/2026-08-04-api-aitest-design.md
git commit -m "docs: add api-aitest README and mark spec status"
```

---

## 规格覆盖自检

| 规格项 | 对应任务 |
|---|---|
| 完整目录结构 | 任务 1、5、6、7 |
| ApiClient + Bearer 登录 | 任务 4 |
| fixtures 管理数据 | 任务 5 |
| HTML 报告 | 任务 1 `pytest.ini` + 任务 6/7 验收 |
| 参数化 | 任务 5 JSON + 任务 6 |
| 日志 + 脱敏 | 任务 2、4 |
| assertions 四类 | 任务 3 |
| test_user 仅一模块 + skip | 任务 6 |
| 不依赖真实服务 | 任务 6 skip + 任务 4 mock 单测 |
| TOKEN_JSON_PATH | 任务 1 config + 任务 4 dig/login |

## 类型/命名一致性自检

- `ApiClient.login` / `get` / `post` / `put` / `delete` / `request` / `clear_auth` / `token`
- `mask_secret` / `get_logger`
- `assert_status_code` / `assert_json_keys` / `assert_field_equals` / `assert_error_message`
- fixtures：`api_client` / `auth_client` / `user_credentials` / `test_data`
- 配置常量名与规格一致：`BASE_URL`、`TOKEN_JSON_PATH`、`USER_INFO_PATH` 等

---

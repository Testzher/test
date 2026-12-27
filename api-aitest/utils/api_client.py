import hashlib
import time
from typing import Any, Optional

import requests

from config import (
    ADMIN_LOGIN_PATH,
    BASE_URL,
    LOGIN_PATH,
    LOGOUT_PATH,
    REGISTER_PATH,
    SEARCH_PATH,
    TIMEOUT,
    TOKEN_JSON_PATH,
)
from utils.logger import get_logger, mask_secret

logger = get_logger("api_client")


def dig(data: dict, path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(path)
        cur = cur[part]
    return cur


def md5_hex(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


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
        # 最近一次请求/响应摘要，供失败附件与 HTML 报告 extras 使用
        self.last_exchange: Optional[dict[str, Any]] = None

    def register(self, login_name: str, password: str) -> requests.Response:
        """前台用户注册：loginName + password（MD5）。"""
        payload = {
            "loginName": login_name,
            "password": md5_hex(password),
        }
        logger.info("register user=%s", login_name)
        return self.request("POST", REGISTER_PATH, json=payload)

    def login(self, username: str, password: str) -> requests.Response:
        """前台用户登录：loginName + passwordMd5，成功后写入 Header token。"""
        payload = {
            "loginName": username,
            "passwordMd5": md5_hex(password),
        }
        logger.info(
            "login user=%s password=%s",
            username,
            mask_secret(password),
        )
        resp = self.request("POST", LOGIN_PATH, json=payload)
        self._apply_token_from_response(resp)
        return resp

    def admin_login(self, username: str, password: str) -> requests.Response:
        """后台管理员登录，写入 Header token（用于跨端/无权限场景）。"""
        payload = {
            "userName": username,
            "passwordMd5": md5_hex(password),
        }
        logger.info("admin_login user=%s", username)
        resp = self.request("POST", ADMIN_LOGIN_PATH, json=payload)
        self._apply_token_from_response(resp)
        return resp

    def logout(self) -> requests.Response:
        resp = self.request("POST", LOGOUT_PATH)
        return resp

    def search(self, params: Optional[dict] = None, **kwargs) -> requests.Response:
        return self.get(SEARCH_PATH, params=params or {}, **kwargs)

    def set_token(self, token: Optional[str]) -> None:
        self.token = token
        if token:
            self.session.headers["token"] = token
        else:
            self.session.headers.pop("token", None)

    def clear_auth(self) -> None:
        self.set_token(None)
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
        req_headers = dict(self.session.headers)
        req_headers.update(kwargs.get("headers") or {})
        body_preview = kwargs.get("json")
        if body_preview is None:
            body_preview = kwargs.get("data")
        start = time.time()
        try:
            resp = self.session.request(method.upper(), url, **kwargs)
        except requests.RequestException as exc:
            self.last_exchange = {
                "method": method.upper(),
                "url": url,
                "request_headers": {k: ("***" if k.lower() == "token" else v) for k, v in req_headers.items()},
                "request_body": body_preview,
                "error": str(exc),
            }
            logger.exception("request failed method=%s url=%s err=%s", method, url, exc)
            raise
        elapsed_ms = int((time.time() - start) * 1000)
        try:
            resp_body: Any = resp.json()
        except ValueError:
            resp_body = (resp.text or "")[:4000]
        self.last_exchange = {
            "method": method.upper(),
            "url": url,
            "request_headers": {k: ("***" if k.lower() == "token" else v) for k, v in req_headers.items()},
            "request_body": body_preview,
            "status_code": resp.status_code,
            "response_headers": dict(resp.headers),
            "response_body": resp_body,
            "elapsed_ms": elapsed_ms,
        }
        logger.info(
            "method=%s url=%s status=%s elapsed_ms=%s",
            method.upper(),
            url,
            resp.status_code,
            elapsed_ms,
        )
        return resp

    def _apply_token_from_response(self, resp: requests.Response) -> None:
        try:
            body = resp.json()
        except ValueError:
            return
        if not isinstance(body, dict) or body.get("resultCode") != 2000:
            return
        try:
            token = dig(body, self.token_json_path)
        except KeyError:
            return
        if token is None:
            return
        self.set_token(str(token))
        logger.info("login ok token=%s", mask_secret(self.token))

import json
from pathlib import Path

import pytest

from config import DATA_FILE, LOG_DIR, PASSWORD, REPORT_DIR, USERNAME
from utils.api_client import ApiClient
from utils.logger import get_logger
from utils.scenario_dedupe import should_ignore_batch_flow

logger = get_logger("conftest")


def pytest_ignore_collect(collection_path, config):
    """单场景与 all_mall 批量并存时，忽略批量文件，避免场景重复。"""
    path = Path(collection_path)
    if should_ignore_batch_flow(path):
        logger.info("dedupe: ignore %s (individual flow tests present)", path.name)
        return True
    return None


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
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("test session start")

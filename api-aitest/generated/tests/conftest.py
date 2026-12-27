"""生成用例目录 conftest：复用根目录 fixtures，并参与场景去重。"""

from pathlib import Path

from utils.scenario_dedupe import should_ignore_batch_flow


def pytest_ignore_collect(collection_path, config):
    path = Path(collection_path)
    if should_ignore_batch_flow(path):
        return True
    return None

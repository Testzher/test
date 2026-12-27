from __future__ import annotations

import importlib
import os
from pathlib import Path


def test_cases_dir_env_override(tmp_path, monkeypatch):
    custom = tmp_path / "only_me"
    custom.mkdir()
    monkeypatch.setenv("CASES_DIR", str(custom))
    import config as cfg
    importlib.reload(cfg)
    assert Path(cfg.CASES_DIR).resolve() == custom.resolve()
    monkeypatch.delenv("CASES_DIR", raising=False)
    importlib.reload(cfg)

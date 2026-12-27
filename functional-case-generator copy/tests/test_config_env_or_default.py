import os

from src.utils.config import env_or_default


def test_env_or_default_returns_env_when_set(monkeypatch):
    monkeypatch.setenv("KB_TIMEOUT", "90")
    assert env_or_default("KB_TIMEOUT", "120") == "90"


def test_env_or_default_returns_default_when_unset(monkeypatch):
    monkeypatch.delenv("KB_TIMEOUT", raising=False)
    assert env_or_default("KB_TIMEOUT", "120") == "120"


def test_env_or_default_returns_default_when_blank(monkeypatch):
    monkeypatch.setenv("KB_TIMEOUT", "   ")
    assert env_or_default("KB_TIMEOUT", "120") == "120"

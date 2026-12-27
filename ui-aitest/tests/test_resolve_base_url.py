from __future__ import annotations

import importlib


def test_resolve_base_url_exact_placeholder(monkeypatch):
    monkeypatch.setenv("BASE_URL", "http://localhost:4173/")
    import config as cfg

    importlib.reload(cfg)
    assert cfg.resolve_base_url("${BASE_URL}") == "http://localhost:4173/"


def test_resolve_base_url_embedded_placeholder(monkeypatch):
    monkeypatch.setenv("BASE_URL", "http://localhost:4173/")
    import config as cfg

    importlib.reload(cfg)
    assert (
        cfg.resolve_base_url("${BASE_URL}#/login?type=register")
        == "http://localhost:4173/#/login?type=register"
    )


def test_resolve_base_url_avoids_double_slash_before_hash(monkeypatch):
    monkeypatch.setenv("BASE_URL", "http://localhost:4173/")
    import config as cfg

    importlib.reload(cfg)
    assert (
        cfg.resolve_base_url("${BASE_URL}/#/login")
        == "http://localhost:4173/#/login"
    )

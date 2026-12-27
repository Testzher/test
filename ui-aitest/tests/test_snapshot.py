from ui.snapshot import _SNAPSHOT_JS


def test_snapshot_js_filters_invisible_nodes():
    assert "getComputedStyle" in _SNAPSHOT_JS or "getClientRects" in _SNAPSHOT_JS
    assert "display" in _SNAPSHOT_JS
    assert "filter" in _SNAPSHOT_JS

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

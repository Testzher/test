import logging
from logging.handlers import RotatingFileHandler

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

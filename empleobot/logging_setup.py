"""Configuración de logging con rotación y redacción de secretos."""

from __future__ import annotations

import logging
import re
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .paths import ensure_data_dir, log_file

_SECRETS: set[str] = set()
_LOCK = threading.Lock()
_MASK_PATTERNS = [
    re.compile(r'("contrasena"\s*:\s*")[^"]*(")', re.IGNORECASE),
    re.compile(r"(password\s*[=:]\s*)[^\s,;]+", re.IGNORECASE),
]


def register_secret(value: str | None) -> None:
    """Registra un secreto para que nunca aparezca en los logs."""
    if value and len(value) >= 3:
        with _LOCK:
            _SECRETS.add(value)


def _redact(text: str) -> str:
    with _LOCK:
        secrets = tuple(_SECRETS)
    for secret in secrets:
        text = text.replace(secret, "***")
    for pattern in _MASK_PATTERNS:
        text = pattern.sub(r"\1***\2" if pattern.groups == 2 else r"\1***", text)
    return text


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        record.msg = _redact(message)
        record.args = ()
        if record.exc_text:
            record.exc_text = _redact(record.exc_text)
        return True


def setup_logging(
    level: str = "INFO",
    file: str | Path | None = None,
    *,
    console: bool = True,
) -> logging.Logger:
    """Configura el logger ``empleobot`` una sola vez."""
    logger = logging.getLogger("empleobot")
    logger.setLevel(getattr(logging, str(level).upper(), logging.INFO))
    logger.propagate = False

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    redact = RedactFilter()
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    if console:
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        stream.addFilter(redact)
        logger.addHandler(stream)

    try:
        ensure_data_dir()
        path = Path(file).expanduser() if file else log_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        rotating = RotatingFileHandler(
            path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        rotating.setFormatter(formatter)
        rotating.addFilter(redact)
        logger.addHandler(rotating)
    except OSError:
        logger.warning("No se pudo abrir el fichero de log; solo se usará la consola.")

    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    return logging.getLogger("empleobot" if not name else f"empleobot.{name}")

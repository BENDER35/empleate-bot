"""Rutas de datos del proyecto.

Todo lo que se genera en tiempo de ejecución (base de datos, sesión, logs,
estado y diagnósticos) vive fuera del código y está ignorado por Git.
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
BASE_DIR = PACKAGE_DIR.parent


def _env_path(name: str) -> Path | None:
    value = os.environ.get(name, "").strip()
    return Path(value).expanduser().resolve() if value else None


def base_dir() -> Path:
    return BASE_DIR


def config_file() -> Path:
    return _env_path("EMPLEOBOT_CONFIG") or (BASE_DIR / "config.json")


def data_dir() -> Path:
    return _env_path("EMPLEOBOT_DATA_DIR") or (BASE_DIR / "data")


def db_file() -> Path:
    return _env_path("EMPLEOBOT_DB") or (data_dir() / "empleate.db")


def session_file() -> Path:
    return _env_path("EMPLEOBOT_SESSION") or (data_dir() / "auth.json")


def status_file() -> Path:
    return _env_path("EMPLEOBOT_STATUS") or (data_dir() / "status.json")


def log_file() -> Path:
    return _env_path("EMPLEOBOT_LOG") or (data_dir() / "bot.log")


def diagnostics_dir() -> Path:
    return _env_path("EMPLEOBOT_DIAGNOSTICS_DIR") or (BASE_DIR / "diagnostico")


def config_example_file() -> Path:
    return BASE_DIR / "config.example.json"


def ensure_data_dir() -> Path:
    path = data_dir()
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:
        pass
    return path


def ensure_diagnostics_dir() -> Path:
    path = diagnostics_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def legacy_candidaturas_file() -> Path:
    return BASE_DIR / "candidaturas.json"


def legacy_status_file() -> Path:
    return BASE_DIR / "status.json"


def legacy_log_file() -> Path:
    return BASE_DIR / "bot.log"

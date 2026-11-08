"""Carga, validación y guardado seguro de la configuración."""

from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from .paths import config_file
from .provinces import province_code

log = logging.getLogger("empleobot")

SECRET_MASK = "••••••••"

JORNADAS_VALIDAS = {"", "completa", "parcial", "indiferente"}
CONTRATOS_VALIDOS = {"", "indefinido", "temporal", "practicas"}
ESTRATEGIAS_CUESTIONARIO = {"omitir", "primer_opcion"}
LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

CONFIG_FABRICA: dict[str, Any] = {
    "credenciales": {
        "usuario": "",
        "contrasena": "",
    },
    "filtros": {
        "palabra_clave": "",
        "provincia": "",
        "provincia_codigo": "",
        "jornada": "",
        "tipo_contrato": "",
    },
    "max_candidaturas_por_sesion": 20,
    "max_paginas": 5,
    "headless": True,
    "modo_simulacion": False,
    "persistir_sesion": True,
    "timeout_login_s": 35,
    "timeout_login_manual_s": 300,
    "carta_presentacion": "",
    "cv_path": "",
    "perfil_cv": "",
    "respuestas": {
        "answer1": "",
        "answer2": "",
        "answer3": "",
        "answer4": "",
    },
    "estrategia_cuestionario": "omitir",
    "ritmo": {
        "pausa_min_s": 1.5,
        "pausa_max_s": 4.0,
        "pausa_candidatura_min_s": 3.0,
        "pausa_candidatura_max_s": 7.0,
    },
    "diagnostico": {
        "capturas": True,
        "max_ofertas_inspeccion": 3,
    },
    "portal": {
        "base_url": "https://empleate.gob.es",
        "search_path": "/empleo/#/trabajo",
        "islogged_path": "/empleate/open/pueweb/islogged",
    },
    "selectores_file": "",
    "db_path": "",
    "session_path": "",
    "log_level": "INFO",
}


class ConfigError(ValueError):
    """Configuración inválida."""


def config_fabrica() -> dict[str, Any]:
    return copy.deepcopy(CONFIG_FABRICA)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _as_str(value: Any, name: str, default: str, *, strict: bool) -> str:
    if isinstance(value, str):
        return value.strip() if name not in {"contrasena", "carta_presentacion"} else value
    if strict:
        raise ConfigError(f"'{name}' debe ser texto.")
    return default


def _as_bool(value: Any, name: str, default: bool, *, strict: bool) -> bool:
    if isinstance(value, bool):
        return value
    if strict:
        raise ConfigError(f"'{name}' debe ser verdadero o falso.")
    return default


def _as_int(
    value: Any,
    name: str,
    default: int,
    minimum: int,
    maximum: int,
    *,
    strict: bool,
) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        if strict:
            raise ConfigError(f"'{name}' debe ser un número entero.")
        return default
    number = int(value)
    if not minimum <= number <= maximum:
        if strict:
            raise ConfigError(f"'{name}' debe estar entre {minimum} y {maximum}.")
        return default
    return number


def _as_float(
    value: Any,
    name: str,
    default: float,
    minimum: float,
    maximum: float,
    *,
    strict: bool,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        if strict:
            raise ConfigError(f"'{name}' debe ser un número.")
        return default
    number = float(value)
    if not minimum <= number <= maximum:
        if strict:
            raise ConfigError(f"'{name}' debe estar entre {minimum} y {maximum}.")
        return default
    return number


def normalize_config(raw: dict[str, Any] | None, *, strict: bool = False) -> dict[str, Any]:
    """Mezcla la configuración recibida con los valores de fábrica.

    Las claves desconocidas se conservan para no romper versiones futuras.
    En modo estricto, cualquier tipo o rango inválido lanza ``ConfigError``.
    """
    config = config_fabrica()
    if raw is None:
        return config
    if not isinstance(raw, dict):
        if strict:
            raise ConfigError("La configuración debe ser un objeto JSON.")
        return config

    known_top = set(config)

    # Credenciales
    credenciales = raw.get("credenciales", {})
    if not isinstance(credenciales, dict):
        if strict:
            raise ConfigError("'credenciales' debe ser un objeto.")
        credenciales = {}
    config["credenciales"]["usuario"] = _as_str(
        credenciales.get("usuario", ""), "credenciales.usuario", "", strict=strict
    )
    config["credenciales"]["contrasena"] = _as_str(
        credenciales.get("contrasena", ""), "credenciales.contrasena", "", strict=strict
    )

    # Filtros
    filtros = raw.get("filtros", {})
    if not isinstance(filtros, dict):
        if strict:
            raise ConfigError("'filtros' debe ser un objeto.")
        filtros = {}
    for key in ("palabra_clave", "provincia", "provincia_codigo"):
        config["filtros"][key] = _as_str(
            filtros.get(key, ""), f"filtros.{key}", "", strict=strict
        )
    jornada = _as_str(filtros.get("jornada", ""), "filtros.jornada", "", strict=strict)
    contrato = _as_str(
        filtros.get("tipo_contrato", ""), "filtros.tipo_contrato", "", strict=strict
    )
    if jornada not in JORNADAS_VALIDAS:
        if strict:
            raise ConfigError(
                "'filtros.jornada' debe ser completa, parcial, indiferente o vacío."
            )
        jornada = ""
    if contrato not in CONTRATOS_VALIDOS:
        if strict:
            raise ConfigError(
                "'filtros.tipo_contrato' debe ser indefinido, temporal, practicas o vacío."
            )
        contrato = ""
    config["filtros"]["jornada"] = jornada
    config["filtros"]["tipo_contrato"] = contrato

    if not config["filtros"]["provincia_codigo"] and config["filtros"]["provincia"]:
        config["filtros"]["provincia_codigo"] = province_code(
            config["filtros"]["provincia"]
        )
    if config["filtros"]["provincia_codigo"]:
        code = config["filtros"]["provincia_codigo"]
        if not (code.isdigit() and len(code) <= 2):
            if strict:
                raise ConfigError("'filtros.provincia_codigo' debe ser un código INE de 2 dígitos.")
            config["filtros"]["provincia_codigo"] = ""
        else:
            config["filtros"]["provincia_codigo"] = code.zfill(2)

    # Escalares
    config["max_candidaturas_por_sesion"] = _as_int(
        raw.get("max_candidaturas_por_sesion", 20),
        "max_candidaturas_por_sesion",
        20,
        1,
        100,
        strict=strict,
    )
    config["max_paginas"] = _as_int(
        raw.get("max_paginas", 5), "max_paginas", 5, 1, 50, strict=strict
    )
    config["timeout_login_s"] = _as_int(
        raw.get("timeout_login_s", 35), "timeout_login_s", 35, 5, 300, strict=strict
    )
    config["timeout_login_manual_s"] = _as_int(
        raw.get("timeout_login_manual_s", 300),
        "timeout_login_manual_s",
        300,
        30,
        3600,
        strict=strict,
    )
    for key in ("headless", "modo_simulacion", "persistir_sesion"):
        config[key] = _as_bool(raw.get(key, config[key]), key, config[key], strict=strict)
    for key in (
        "carta_presentacion",
        "cv_path",
        "perfil_cv",
        "selectores_file",
        "db_path",
        "session_path",
    ):
        config[key] = _as_str(raw.get(key, ""), key, "", strict=strict)

    estrategia = _as_str(
        raw.get("estrategia_cuestionario", "omitir"),
        "estrategia_cuestionario",
        "omitir",
        strict=strict,
    )
    if estrategia not in ESTRATEGIAS_CUESTIONARIO:
        if strict:
            raise ConfigError(
                "'estrategia_cuestionario' debe ser 'omitir' o 'primer_opcion'."
            )
        estrategia = "omitir"
    config["estrategia_cuestionario"] = estrategia

    log_level = _as_str(raw.get("log_level", "INFO"), "log_level", "INFO", strict=strict).upper()
    if log_level not in LOG_LEVELS:
        if strict:
            raise ConfigError("'log_level' no es un nivel de log válido.")
        log_level = "INFO"
    config["log_level"] = log_level

    # Respuestas del cuestionario
    respuestas = raw.get("respuestas", {})
    if not isinstance(respuestas, dict):
        if strict:
            raise ConfigError("'respuestas' debe ser un objeto.")
        respuestas = {}
    for key in ("answer1", "answer2", "answer3", "answer4"):
        config["respuestas"][key] = _as_str(
            respuestas.get(key, ""), f"respuestas.{key}", "", strict=strict
        )

    # Ritmo
    ritmo = raw.get("ritmo", {})
    if not isinstance(ritmo, dict):
        if strict:
            raise ConfigError("'ritmo' debe ser un objeto.")
        ritmo = {}
    for key, default in (
        ("pausa_min_s", 1.5),
        ("pausa_max_s", 4.0),
        ("pausa_candidatura_min_s", 3.0),
        ("pausa_candidatura_max_s", 7.0),
    ):
        config["ritmo"][key] = _as_float(
            ritmo.get(key, default), f"ritmo.{key}", default, 0.0, 120.0, strict=strict
        )
    if config["ritmo"]["pausa_max_s"] < config["ritmo"]["pausa_min_s"]:
        if strict:
            raise ConfigError("'ritmo.pausa_max_s' no puede ser menor que pausa_min_s.")
        config["ritmo"]["pausa_max_s"] = config["ritmo"]["pausa_min_s"]
    if (
        config["ritmo"]["pausa_candidatura_max_s"]
        < config["ritmo"]["pausa_candidatura_min_s"]
    ):
        if strict:
            raise ConfigError(
                "'ritmo.pausa_candidatura_max_s' no puede ser menor que pausa_candidatura_min_s."
            )
        config["ritmo"]["pausa_candidatura_max_s"] = config["ritmo"][
            "pausa_candidatura_min_s"
        ]

    # Diagnóstico
    diagnostico = raw.get("diagnostico", {})
    if not isinstance(diagnostico, dict):
        if strict:
            raise ConfigError("'diagnostico' debe ser un objeto.")
        diagnostico = {}
    config["diagnostico"]["capturas"] = _as_bool(
        diagnostico.get("capturas", True),
        "diagnostico.capturas",
        True,
        strict=strict,
    )
    config["diagnostico"]["max_ofertas_inspeccion"] = _as_int(
        diagnostico.get("max_ofertas_inspeccion", 3),
        "diagnostico.max_ofertas_inspeccion",
        3,
        0,
        20,
        strict=strict,
    )

    # Portal
    portal = raw.get("portal", {})
    if not isinstance(portal, dict):
        if strict:
            raise ConfigError("'portal' debe ser un objeto.")
        portal = {}
    for key in ("base_url", "search_path", "islogged_path"):
        config["portal"][key] = _as_str(
            portal.get(key, config["portal"][key]),
            f"portal.{key}",
            config["portal"][key],
            strict=strict,
        )
    config["portal"]["base_url"] = config["portal"]["base_url"].rstrip("/")
    if not config["portal"]["base_url"].startswith(("http://", "https://")):
        if strict:
            raise ConfigError("'portal.base_url' debe empezar por http:// o https://.")
        config["portal"]["base_url"] = CONFIG_FABRICA["portal"]["base_url"]

    # Conservar claves desconocidas de cualquier nivel.
    for key, value in raw.items():
        if key not in known_top:
            config[key] = copy.deepcopy(value)
    for section in ("credenciales", "filtros", "respuestas", "ritmo", "diagnostico", "portal"):
        incoming = raw.get(section)
        if isinstance(incoming, dict):
            for key, value in incoming.items():
                if key not in config[section]:
                    config[section][key] = copy.deepcopy(value)

    return config


def _apply_env_overrides(config: dict[str, Any]) -> dict[str, Any]:
    env = os.environ

    def truthy(value: str) -> bool:
        return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}

    if env.get("EMPLEOBOT_USUARIO"):
        config["credenciales"]["usuario"] = env["EMPLEOBOT_USUARIO"].strip()
    if env.get("EMPLEOBOT_CONTRASENA"):
        config["credenciales"]["contrasena"] = env["EMPLEOBOT_CONTRASENA"]
    if env.get("EMPLEOBOT_HEADLESS"):
        config["headless"] = truthy(env["EMPLEOBOT_HEADLESS"])
    if env.get("EMPLEOBOT_DRY_RUN"):
        config["modo_simulacion"] = truthy(env["EMPLEOBOT_DRY_RUN"])
    if env.get("EMPLEOBOT_MAX"):
        try:
            config["max_candidaturas_por_sesion"] = max(
                1, min(100, int(env["EMPLEOBOT_MAX"]))
            )
        except ValueError:
            pass
    if env.get("EMPLEOBOT_LOG_LEVEL"):
        level = env["EMPLEOBOT_LOG_LEVEL"].upper()
        if level in LOG_LEVELS:
            config["log_level"] = level
    return config


def load_config(path: Path | None = None, *, create: bool = True) -> dict[str, Any]:
    """Carga config.json y aplica los valores por defecto y variables de entorno."""
    file = Path(path).expanduser() if path else config_file()
    if not file.exists():
        config = _apply_env_overrides(config_fabrica())
        if create:
            save_config(config, file)
        return config
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"No se pudo leer {file}: {exc}") from exc
    config = normalize_config(raw, strict=False)
    return _apply_env_overrides(config)


def save_config(config: dict[str, Any], path: Path | None = None) -> Path:
    """Guarda la configuración de forma atómica y con permisos 600."""
    file = Path(path).expanduser() if path else config_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    normalized = normalize_config(config, strict=False)
    content = json.dumps(normalized, ensure_ascii=False, indent=2) + "\n"

    fd, tmp_name = tempfile.mkstemp(
        prefix=file.name + ".", suffix=".tmp", dir=str(file.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, file)
        try:
            os.chmod(file, 0o600)
        except OSError:
            pass
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
    return file


def merge_for_update(
    existing: dict[str, Any], incoming: dict[str, Any]
) -> dict[str, Any]:
    """Fusiona una actualización conservando secretos y claves desconocidas."""
    if not isinstance(incoming, dict):
        raise ConfigError("La configuración debe ser un objeto JSON.")
    patch = copy.deepcopy(incoming)
    creds = patch.get("credenciales")
    if isinstance(creds, dict):
        password = creds.get("contrasena")
        if isinstance(password, str) and (password == SECRET_MASK or password.startswith("•")):
            creds["contrasena"] = existing.get("credenciales", {}).get("contrasena", "")
    merged = _deep_merge(normalize_config(existing), patch)
    return normalize_config(merged, strict=True)


def mask_config(config: dict[str, Any]) -> dict[str, Any]:
    safe = copy.deepcopy(config)
    password = safe.get("credenciales", {}).get("contrasena", "")
    safe["credenciales"]["contrasena"] = SECRET_MASK if password else ""
    return safe


def restaurar_config_fabrica(
    preservar_credenciales: bool = False, path: Path | None = None
) -> dict[str, Any]:
    """Restaura los valores de fábrica, opcionalmente conservando credenciales."""
    config = config_fabrica()
    if preservar_credenciales:
        try:
            actual = load_config(path, create=False)
            config["credenciales"] = copy.deepcopy(actual.get("credenciales", {}))
        except ConfigError:
            log.warning("No se pudieron conservar las credenciales al restaurar.")
    save_config(config, path)
    return config


def config_summary(config: dict[str, Any]) -> dict[str, Any]:
    """Resumen sin secretos, útil para diagnósticos y logs."""
    safe = mask_config(config)
    safe["credenciales"]["usuario"] = _mask_user(safe["credenciales"].get("usuario", ""))
    return safe


def _mask_user(user: str) -> str:
    if not user:
        return ""
    if len(user) <= 2:
        return "*" * len(user)
    return user[:2] + "*" * max(3, len(user) - 2)

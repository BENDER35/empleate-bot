"""Panel web local de EmpleoBot.

Expone una API mínima sobre Flask y sirve únicamente ``index.html``. No usa
directorio estático, de modo que ``config.json``, ``auth.json`` o la base de
datos nunca se pueden descargar por HTTP.

Por defecto escucha en 127.0.0.1. Si se expone en red, debe usarse
``--token`` y un proxy con TLS.
"""

from __future__ import annotations

import json
import logging
import threading
import webbrowser
from pathlib import Path
from typing import Any

from . import __version__
from .config import (
    ConfigError,
    load_config,
    mask_config,
    merge_for_update,
    restaurar_config_fabrica,
    save_config,
)
from .paths import BASE_DIR, data_dir, log_file, session_file
from .status import StatusStore
from .storage import Storage

log = logging.getLogger("empleobot")

_HTML = BASE_DIR / "index.html"
_STATE_LOCK = threading.Lock()
_STATE: dict[str, Any] = {"thread": None, "stop": threading.Event()}


def _json_response(payload: Any, status: int = 200):
    from flask import jsonify

    return jsonify(payload), status


def _authorized(token: str | None) -> bool:
    if not token:
        return True
    from flask import request

    supplied = (
        request.headers.get("X-EmpleoBot-Token")
        or request.args.get("token")
        or request.cookies.get("empleobot_token")
        or ""
    )
    return supplied == token


def _same_origin() -> bool:
    from flask import request

    origin = request.headers.get("Origin")
    if not origin:
        return True
    allowed = {request.host_url.rstrip("/")}
    port = request.host.rsplit(":", 1)[-1] if ":" in request.host else ""
    if port:
        allowed.update(
            {
                f"http://127.0.0.1:{port}",
                f"http://localhost:{port}",
                f"http://[::1]:{port}",
            }
        )
    return origin in allowed


def _bot_alive() -> bool:
    thread = _STATE.get("thread")
    return bool(thread and thread.is_alive())


def create_app(config: dict[str, Any] | None = None, token: str | None = None):
    try:
        from flask import Flask, redirect, request, send_file
    except ImportError as exc:  # pragma: no cover - depende del entorno
        raise RuntimeError(
            "Flask no está instalado. Ejecuta `python3 setup.py` o "
            "`pip install flask`."
        ) from exc

    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 1_000_000
    app.config["JSON_SORT_KEYS"] = False

    def current_config() -> dict[str, Any]:
        return load_config()

    @app.after_request
    def _headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    @app.errorhandler(413)
    def _too_large(_error):
        return _json_response({"ok": False, "error": "Petición demasiado grande."}, 413)

    @app.errorhandler(Exception)
    def _unhandled(error):
        if isinstance(error, ConfigError):
            return _json_response({"ok": False, "error": str(error)}, 400)
        log.exception("Error no controlado en el panel")
        return _json_response({"ok": False, "error": "Error interno."}, 500)

    @app.before_request
    def _guard():
        if request.path.startswith("/api/") and not _authorized(token):
            return _json_response({"ok": False, "error": "No autorizado."}, 401)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and not _same_origin():
            return _json_response({"ok": False, "error": "Origen no permitido."}, 403)
        return None

    # ── Interfaz ────────────────────────────────────────────────────────────

    @app.get("/")
    def index():
        if token and request.args.get("token") == token:
            response = redirect("/")
            response.set_cookie(
                "empleobot_token",
                token,
                httponly=True,
                samesite="Strict",
                secure=request.is_secure,
                max_age=60 * 60 * 12,
            )
            return response
        if not _HTML.exists():
            return _json_response(
                {"ok": False, "error": "No se encontró index.html."}, 500
            )
        return send_file(_HTML, mimetype="text/html")

    @app.get("/favicon.ico")
    def favicon():
        return ("", 204)

    # ── API ─────────────────────────────────────────────────────────────────

    @app.get("/api/health")
    def health():
        return _json_response(
            {
                "ok": True,
                "version": __version__,
                "activo": _bot_alive(),
                "data_dir": str(data_dir()),
            }
        )

    @app.get("/api/status")
    def status_api():
        data = StatusStore().read()
        if _bot_alive():
            data["activo"] = True
        else:
            data["activo"] = False
            if data.get("estado") == "running":
                data["estado"] = "idle"
        try:
            stats = Storage().stats()
            data.setdefault("aplicadas", stats.get("applied", 0))
            data.setdefault("total", stats.get("applied", 0))
            data["historico"] = stats
        except Exception:
            pass
        return _json_response(data)

    @app.get("/api/config")
    def get_config():
        return _json_response(mask_config(current_config()))

    @app.post("/api/config")
    def set_config():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return _json_response(
                {"ok": False, "error": "El cuerpo debe ser un objeto JSON."}, 400
            )
        existing = current_config()
        try:
            merged = merge_for_update(existing, payload)
            save_config(merged)
        except (ConfigError, ValueError) as exc:
            return _json_response({"ok": False, "error": str(exc)}, 400)
        return _json_response({"ok": True, "config": mask_config(merged)})

    @app.post("/api/config/reset")
    def reset_config():
        payload = request.get_json(silent=True) or {}
        preservar = bool(payload.get("preservar_credenciales", False))
        try:
            config = restaurar_config_fabrica(preservar_credenciales=preservar)
        except ConfigError as exc:
            return _json_response({"ok": False, "error": str(exc)}, 400)
        return _json_response({"ok": True, "config": mask_config(config)})

    @app.get("/api/candidaturas")
    def list_applications():
        storage = Storage()
        storage.initialize()
        rows = storage.list_applications(newest_first=True)
        return _json_response(rows)

    @app.delete("/api/candidaturas")
    def clear_applications():
        try:
            Storage().clear()
        except Exception as exc:
            return _json_response({"ok": False, "error": str(exc)}, 500)
        return _json_response({"ok": True})

    @app.get("/api/stats")
    def stats_api():
        storage = Storage()
        storage.initialize()
        return _json_response(storage.stats())

    @app.post("/api/bot/start")
    def start_bot():
        from .runner import Runner

        with _STATE_LOCK:
            if _bot_alive():
                return _json_response(
                    {"ok": False, "error": "El bot ya está en ejecución."}, 409
                )
            try:
                fresh = current_config()
            except ConfigError as exc:
                return _json_response({"ok": False, "error": str(exc)}, 400)
            if not fresh.get("credenciales", {}).get("usuario") and not session_file().exists():
                return _json_response(
                    {
                        "ok": False,
                        "error": "Configura tus credenciales o guarda una sesión con `python -m empleobot login`.",
                    },
                    400,
                )
            _STATE["stop"] = threading.Event()
            stop_event = _STATE["stop"]

            def _target():
                from .logging_setup import setup_logging

                try:
                    setup_logging(fresh.get("log_level", "INFO"))
                    Runner(fresh, stop_event=stop_event.is_set).run()
                except Exception as exc:
                    log.exception("La sesión del bot falló")
                    try:
                        StatusStore().set_error(f"Error: {exc}")
                    except Exception:
                        pass

            thread = threading.Thread(target=_target, name="empleobot-run", daemon=True)
            _STATE["thread"] = thread
            thread.start()
        return _json_response({"ok": True, "mensaje": "Bot iniciado."}, 202)

    @app.post("/api/bot/stop")
    def stop_bot():
        event = _STATE.get("stop")
        if event is not None:
            event.set()
        try:
            StatusStore().write("running", "Deteniendo el bot…")
        except Exception:
            pass
        return _json_response({"ok": True, "mensaje": "Señal de parada enviada."})

    @app.get("/api/log")
    def get_log():
        path = log_file()
        if not path.exists():
            return _json_response({"lineas": []})
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            return _json_response({"ok": False, "error": str(exc)}, 500)
        return _json_response({"lineas": lines[-200:]})

    @app.delete("/api/session")
    def delete_session():
        try:
            session_file().unlink(missing_ok=True)
        except OSError as exc:
            return _json_response({"ok": False, "error": str(exc)}, 500)
        return _json_response({"ok": True})

    @app.get("/api/diagnostics/latest")
    def latest_diagnostics():
        from .paths import diagnostics_dir

        path = diagnostics_dir() / "ultimo.json"
        if not path.exists():
            return _json_response({"ok": False, "error": "No hay diagnósticos."}, 404)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return _json_response({"ok": False, "error": str(exc)}, 500)
        return _json_response(data)

    return app


def main(
    *,
    host: str = "127.0.0.1",
    port: int = 5000,
    open_browser: bool = True,
    token: str | None = None,
    config: dict[str, Any] | None = None,
) -> int:
    app = create_app(config or load_config(), token=token)
    local = host in {"127.0.0.1", "localhost", "::1"}
    display_host = "127.0.0.1" if local else host
    url = f"http://{display_host}:{port}/"
    if token:
        url += f"?token={token}"

    print("=" * 62)
    print(f"  EmpleoBot {__version__} — Panel de control")
    print("=" * 62)
    print(f"  Abre: {url}")
    if not local:
        print("  Aviso: el panel está expuesto fuera de localhost. Usa --token y TLS.")
    print("  Pulsa Ctrl+C para detenerlo.")
    print("=" * 62)

    if open_browser and local:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)
    return 0

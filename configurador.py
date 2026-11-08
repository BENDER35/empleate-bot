#!/usr/bin/env python3
"""Configurador web de ``config.json``.

Sirve ``configurador.html`` en localhost y expone una API mínima. Usa solo la
biblioteca estándar para poder ejecutarse aunque Flask o Playwright no estén
instalados. La lectura/escritura y la validación se delegan en
``empleobot.config``, de modo que el configurador conserva todas las claves
nuevas y nunca escribe la contraseña en claro en las respuestas HTTP.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from empleobot.config import (
    ConfigError,
    load_config,
    mask_config,
    merge_for_update,
    restaurar_config_fabrica,
    save_config,
)
from empleobot.paths import config_file

BASE_DIR = Path(__file__).resolve().parent
HTML_FILE = BASE_DIR / "configurador.html"
CONFIG_FILE = config_file()

MAX_BODY_BYTES = 1_000_000


def leer_config() -> dict:
    return load_config(CONFIG_FILE)


class ConfiguradorHandler(BaseHTTPRequestHandler):
    server_version = "EmpleoBotConfig/2.0"

    def log_message(self, fmt, *args):  # noqa: A003 - firma de la stdlib
        pass

    # ── Salidas ──────────────────────────────────────────────────────────────

    def _seguridad(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")

    def _enviar_json(self, payload: dict, estado=HTTPStatus.OK):
        cuerpo = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self._seguridad()
        self.end_headers()
        self.wfile.write(cuerpo)

    def _enviar_error(self, mensaje: str, estado=HTTPStatus.BAD_REQUEST):
        self._enviar_json({"ok": False, "error": mensaje}, estado)

    def _servir_html(self):
        if not HTML_FILE.exists():
            self._enviar_error(
                f"No se encontró {HTML_FILE.name} junto a configurador.py.",
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )
            return
        cuerpo = HTML_FILE.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self._seguridad()
        self.end_headers()
        self.wfile.write(cuerpo)

    def _origen_permitido(self) -> bool:
        origen = self.headers.get("Origin")
        if not origen:
            return True
        _, puerto = self.server.server_address[:2]
        permitidos = {
            f"http://127.0.0.1:{puerto}",
            f"http://localhost:{puerto}",
            f"http://[::1]:{puerto}",
        }
        return origen in permitidos

    def _leer_json(self) -> dict:
        tipo = self.headers.get("Content-Type", "")
        if not tipo.lower().startswith("application/json"):
            raise ValueError("Content-Type debe ser application/json.")
        try:
            longitud = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Content-Length no válido.") from exc
        if longitud <= 0 or longitud > MAX_BODY_BYTES:
            raise ValueError("Cuerpo de la petición no válido.")
        crudo = self.rfile.read(longitud)
        try:
            data = json.loads(crudo.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("El cuerpo no es JSON válido.") from exc
        if not isinstance(data, dict):
            raise ValueError("El JSON debe ser un objeto.")
        return data

    # ── GET ──────────────────────────────────────────────────────────────────

    def do_GET(self):  # noqa: N802 - firma de la stdlib
        ruta = urlparse(self.path).path

        if ruta in ("/", "/index.html", "/configurador.html"):
            self._servir_html()
            return

        if ruta == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self._seguridad()
            self.end_headers()
            return

        if ruta == "/api/config":
            try:
                config = leer_config()
            except ConfigError as exc:
                self._enviar_error(str(exc), HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            self._enviar_json(
                {
                    "ok": True,
                    "config": mask_config(config),
                    "archivo": str(CONFIG_FILE),
                }
            )
            return

        if ruta == "/api/health":
            self._enviar_json(
                {"ok": True, "version": "2.0", "archivo": str(CONFIG_FILE)}
            )
            return

        self._enviar_error("Ruta no encontrada.", HTTPStatus.NOT_FOUND)

    # ── POST ─────────────────────────────────────────────────────────────────

    def do_POST(self):  # noqa: N802 - firma de la stdlib
        if not self._origen_permitido():
            self._enviar_error("Origen no permitido.", HTTPStatus.FORBIDDEN)
            return

        ruta = urlparse(self.path).path
        try:
            data = self._leer_json()
        except ValueError as exc:
            self._enviar_error(str(exc))
            return

        if ruta == "/api/config":
            try:
                existente = leer_config()
                config = merge_for_update(existente, data)
                save_config(config, CONFIG_FILE)
            except ConfigError as exc:
                self._enviar_error(str(exc), HTTPStatus.BAD_REQUEST)
                return
            except OSError as exc:
                self._enviar_error(
                    f"No se pudo guardar: {exc}", HTTPStatus.INTERNAL_SERVER_ERROR
                )
                return
            print(f"  ✓ Configuración guardada en {CONFIG_FILE}")
            self._enviar_json({"ok": True, "config": mask_config(config)})
            return

        if ruta == "/api/config/reset":
            preservar = bool(data.get("preservar_credenciales", False))
            try:
                config = restaurar_config_fabrica(
                    preservar_credenciales=preservar, path=CONFIG_FILE
                )
            except (ConfigError, OSError) as exc:
                self._enviar_error(
                    f"No se pudo restaurar la configuración: {exc}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
                return
            print("  ✓ Configuración restaurada a valores de fábrica")
            self._enviar_json({"ok": True, "config": mask_config(config)})
            return

        self._enviar_error("Ruta no encontrada.", HTTPStatus.NOT_FOUND)


def _crear_servidor(puerto_inicial: int):
    ultimo_error = None
    for puerto in range(puerto_inicial, puerto_inicial + 10):
        try:
            servidor = ThreadingHTTPServer(("127.0.0.1", puerto), ConfiguradorHandler)
            return servidor, servidor.server_address[1]
        except OSError as exc:
            ultimo_error = exc

    raise SystemExit(
        f"No se pudo abrir un puerto entre {puerto_inicial} y "
        f"{puerto_inicial + 9}: {ultimo_error}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Abre el configurador gráfico de config.json en el navegador."
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5010,
        help="Puerto local para el configurador (por defecto: 5010).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="No abrir el navegador automáticamente.",
    )
    args = parser.parse_args()

    if not HTML_FILE.exists():
        print(f"✗ No se encontró {HTML_FILE}")
        return 1

    servidor, puerto = _crear_servidor(args.port)
    url = f"http://127.0.0.1:{puerto}/"

    print("=" * 60)
    print("  EmpleoBot — Configurador de config.json")
    print("=" * 60)
    print(f"  Abre esta dirección en tu navegador:\n\n    {url}\n")
    print(f"  Archivo de configuración: {CONFIG_FILE}")
    print("  Pulsa Ctrl+C para detener el configurador.")
    print("=" * 60)

    if not args.no_browser:
        threading.Timer(0.7, lambda: webbrowser.open(url)).start()

    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\n  Configurador detenido.")
    finally:
        servidor.server_close()

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(0)

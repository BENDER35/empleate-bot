"""Interfaz de línea de comandos de EmpleoBot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .config import (
    ConfigError,
    load_config,
    mask_config,
    normalize_config,
    restaurar_config_fabrica,
    save_config,
)
from .logging_setup import setup_logging
from .paths import (
    config_file,
    data_dir,
    db_file,
    ensure_data_dir,
    log_file,
    session_file,
    status_file,
)
from .provinces import province_code


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="empleobot",
        description="EmpleoBot — automatización responsable de candidaturas en Empléate (SEPE).",
    )
    parser.add_argument("--version", action="version", version=f"empleobot {__version__}")
    parser.add_argument(
        "--config",
        type=Path,
        help="Ruta alternativa a config.json.",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="Nivel de log (sobrescribe el de config.json).",
    )

    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="Ejecuta una sesión de búsqueda e inscripción.")
    run.add_argument("--dry-run", action="store_true", help="Rellena formularios sin enviarlos.")
    run.add_argument("--headed", action="store_true", help="Muestra el navegador.")
    run.add_argument("--manual-login", action="store_true", help="Espera el login manual.")
    run.add_argument("--max", type=int, help="Máximo de candidaturas en esta sesión.")
    run.add_argument("--pages", type=int, help="Máximo de páginas de resultados.")
    run.add_argument("--keyword", help="Sobrescribe la palabra clave.")
    run.add_argument("--province", help="Sobrescribe la provincia (nombre o código INE).")
    run.add_argument("--reset-session", action="store_true", help="Descarta la sesión guardada al empezar.")

    login = sub.add_parser("login", help="Abre el navegador para guardar una sesión.")
    login.add_argument("--timeout", type=int, default=300, help="Segundos de espera (por defecto 300).")
    login.add_argument("--headless", action="store_true", help="No recomendado: el login manual necesita ventana.")

    diagnose = sub.add_parser("diagnose", help="Inspecciona el portal sin inscribirse.")
    diagnose.add_argument("--offers", type=int, help="Número de ofertas a inspeccionar.")
    diagnose.add_argument("--json", action="store_true", help="Imprime el informe JSON completo.")
    diagnose.add_argument("--no-save", action="store_true", help="No guarda el informe en diagnostico/.")

    reset = sub.add_parser("reset-session", help="Elimina la sesión guardada (auth.json).")
    reset.add_argument("-y", "--yes", action="store_true", help="No pedir confirmación.")

    listing = sub.add_parser("list", help="Lista las candidaturas registradas.")
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--json", action="store_true")

    export = sub.add_parser("export", help="Exporta las candidaturas a CSV.")
    export.add_argument("--output", type=Path, help="Fichero de salida (por defecto stdout).")
    export.add_argument("--limit", type=int)

    sub.add_parser("init", help="Crea la configuración, la base de datos y los directorios.")
    sub.add_parser("paths", help="Muestra las rutas de datos que usa el bot.")
    sub.add_parser("status", help="Muestra el estado de la última sesión.")

    configure = sub.add_parser("config", help="Muestra o valida la configuración.")
    configure.add_argument("--json", action="store_true", help="Imprime la configuración en JSON.")
    configure.add_argument("--secrets", action="store_true", help="Incluye secretos (¡cuidado!).")
    configure.add_argument("--factory", action="store_true", help="Restaura los valores de fábrica.")
    configure.add_argument(
        "--keep-credentials",
        action="store_true",
        help="Con --factory, conserva usuario y contraseña.",
    )

    serve = sub.add_parser("serve", help="Inicia el panel web local.")
    serve.add_argument("--host", default="127.0.0.1", help="Interfaz de escucha (por defecto solo local).")
    serve.add_argument("--port", type=int, default=5000)
    serve.add_argument("--no-browser", action="store_true")
    serve.add_argument("--token", help="Token de acceso opcional para el panel.")

    return parser


def _load(args) -> dict[str, Any]:
    config = load_config(args.config)
    if args.log_level:
        config["log_level"] = args.log_level
    setup_logging(config.get("log_level", "INFO"))
    return config


def _apply_run_overrides(config: dict[str, Any], args) -> dict[str, Any]:
    if args.dry_run:
        config["modo_simulacion"] = True
    if args.headed:
        config["headless"] = False
    if args.max is not None:
        config["max_candidaturas_por_sesion"] = args.max
    if args.pages is not None:
        config["max_paginas"] = args.pages
    if args.keyword is not None:
        config["filtros"]["palabra_clave"] = args.keyword
    if args.province is not None:
        config["filtros"]["provincia"] = args.province
        config["filtros"]["provincia_codigo"] = province_code(args.province)
    config["log_level"] = config.get("log_level", "INFO")
    return normalize_config(config, strict=True)


def _cmd_run(args) -> int:
    from .runner import Runner

    config = _apply_run_overrides(_load(args), args)
    if args.reset_session:
        from .auth import AuthManager

        AuthManager(config).clear_session()

    dry = bool(config.get("modo_simulacion"))
    if dry:
        print("Modo simulación: no se enviará ninguna candidatura.")
    if not config.get("headless", True):
        print("Navegador visible. Si no hay entorno gráfico, usa --headless (por defecto).")

    try:
        summary = Runner(
            config, manual_login=bool(args.manual_login)
        ).run()
    except Exception as exc:
        print(f"\n✗ La sesión terminó con error: {exc}", file=sys.stderr)
        print(f"  Revisa el log: {log_file()}", file=sys.stderr)
        return 1

    print()
    print("─" * 60)
    print("  Sesión finalizada")
    print("─" * 60)
    print(f"  Candidaturas enviadas : {summary.applied}")
    print(f"  Simuladas             : {summary.simulated}")
    print(f"  Omitidas              : {summary.skipped}")
    print(f"  Errores               : {summary.errors}")
    print(f"  Mensaje               : {summary.message}")
    if summary.finished_at:
        print(f"  Hora de fin           : {summary.finished_at}")
    return 0


def _cmd_login(args) -> int:
    from playwright.sync_api import sync_playwright

    from .auth import AuthManager
    from .selectors import Selectors

    config = _load(args)
    config["headless"] = bool(args.headless)
    selectors = Selectors(path=str(config.get("selectores_file") or "") or None)
    auth = AuthManager(config, selectors)
    portal = config.get("portal", {})
    base_url = str(portal.get("base_url", "https://empleate.gob.es")).rstrip("/")

    print("Abriendo el portal. Inicia sesión en la ventana del navegador.")
    print(f"Tiempo máximo de espera: {args.timeout} s")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=bool(args.headless),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            locale="es-ES",
            timezone_id="Europe/Madrid",
            viewport={"width": 1366, "height": 900},
            **auth.context_options(),
        )
        context.set_default_timeout(15000)
        auth.restore_session_storage(context)
        page = context.new_page()
        try:
            page.goto(f"{base_url}/empleo/", wait_until="domcontentloaded", timeout=60000)
            auth.manual_login(page, timeout_s=args.timeout)
        except Exception as exc:
            print(f"✗ No se pudo guardar la sesión: {exc}", file=sys.stderr)
            return 1
        finally:
            try:
                context.close()
                browser.close()
            except Exception:
                pass

    print(f"✓ Sesión guardada en {session_file()}")
    print("  Contiene cookies y tokens: no la compartas ni la subas a Git.")
    return 0


def _cmd_diagnose(args) -> int:
    from .diagnostics import run_diagnostics, summarize

    config = _load(args)
    report = run_diagnostics(
        config,
        offers_to_open=args.offers,
        save=not args.no_save,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(summarize(report))
    return 0 if report.get("ok") else 2


def _cmd_reset_session(args) -> int:
    path = session_file()
    if not path.exists():
        print(f"No hay sesión guardada en {path}.")
        return 0
    if not args.yes:
        answer = input(f"¿Eliminar la sesión guardada {path}? [s/N] ").strip().lower()
        if answer not in {"s", "si", "sí", "y", "yes"}:
            print("Cancelado.")
            return 0
    path.unlink(missing_ok=True)
    print(f"✓ Sesión eliminada: {path}")
    return 0


def _cmd_list(args) -> int:
    from .storage import Storage

    config = _load(args)
    storage = Storage(path=str(config.get("db_path") or "") or None)
    storage.initialize()
    rows = storage.list_applications(limit=args.limit, newest_first=True)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("No hay candidaturas registradas.")
        return 0
    for row in rows:
        print(
            f"{row.get('fecha', '')[:19]:<19}  {row.get('estado', ''):<14}  "
            f"{row.get('titulo', '')[:60]:<60}  {row.get('id', '')}"
        )
    stats = storage.stats()
    print()
    print(f"Total: {stats['total']} | Enviadas: {stats['applied']} | Hoy: {stats['today']}")
    return 0


def _cmd_export(args) -> int:
    import csv

    from .storage import Storage

    config = _load(args)
    storage = Storage(path=str(config.get("db_path") or "") or None)
    storage.initialize()
    rows = storage.list_applications(limit=args.limit, newest_first=True)
    fields = ["id", "titulo", "empresa", "fecha", "url", "estado", "nota"]
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        handle = args.output.open("w", encoding="utf-8", newline="")
        close = True
    else:
        handle = sys.stdout
        close = False
    try:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})
    finally:
        if close:
            handle.close()
    if args.output:
        print(f"✓ Exportadas {len(rows)} candidaturas a {args.output}")
    return 0


def _cmd_init(args) -> int:
    config = _load(args)
    ensure_data_dir()
    from .storage import Storage

    Storage(path=str(config.get("db_path") or "") or None).initialize()
    print("✓ Entorno inicializado.")
    print(f"  Configuración : {config_file()}")
    print(f"  Datos         : {data_dir()}")
    print(f"  Base de datos : {db_file()}")
    print(f"  Sesión        : {session_file()}")
    print(f"  Estado        : {status_file()}")
    print(f"  Log           : {log_file()}")
    return 0


def _cmd_paths(args) -> int:
    print(json.dumps(
        {
            "config": str(config_file()),
            "data": str(data_dir()),
            "db": str(db_file()),
            "session": str(session_file()),
            "status": str(status_file()),
            "log": str(log_file()),
        },
        ensure_ascii=False,
        indent=2,
    ))
    return 0


def _cmd_status(args) -> int:
    from .status import StatusStore

    config = _load(args)
    data = StatusStore(path=str(config.get("status_path") or "") or None).read()
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def _cmd_config(args) -> int:
    if args.factory:
        config = restaurar_config_fabrica(
            preservar_credenciales=args.keep_credentials, path=args.config
        )
        print(f"✓ Configuración de fábrica guardada en {config_file()}")
        return 0
    config = _load(args)
    shown = config if args.secrets else mask_config(config)
    print(json.dumps(shown, ensure_ascii=False, indent=2))
    return 0


def _cmd_serve(args) -> int:
    from .web import main as web_main

    config = _load(args)
    return web_main(
        host=args.host,
        port=args.port,
        open_browser=not args.no_browser,
        token=args.token,
        config=config,
    )


_COMMANDS = {
    "run": _cmd_run,
    "login": _cmd_login,
    "diagnose": _cmd_diagnose,
    "reset-session": _cmd_reset_session,
    "list": _cmd_list,
    "export": _cmd_export,
    "init": _cmd_init,
    "paths": _cmd_paths,
    "status": _cmd_status,
    "config": _cmd_config,
    "serve": _cmd_serve,
}


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        # Compatibilidad: `python -m empleobot` sin argumentos ejecuta el bot.
        args = parser.parse_args(["run"] + (argv or []))
    handler = _COMMANDS.get(args.command)
    if handler is None:
        parser.print_help()
        return 2
    try:
        return int(handler(args) or 0)
    except ConfigError as exc:
        print(f"✗ Configuración inválida: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.", file=sys.stderr)
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

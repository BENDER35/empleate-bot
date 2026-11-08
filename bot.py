#!/usr/bin/env python3
"""Compatibilidad con la versión 1 de EmpleoBot.

``python bot.py`` ejecuta una sesión normal. Acepta los mismos argumentos que
``python -m empleobot run`` (por ejemplo ``--dry-run`` o ``--headed``) y sigue
exponiendo ``main`` para el panel web.

La implementación real está en el paquete ``empleobot``.
"""

from __future__ import annotations

import sys

from empleobot.cli import main as _cli_main
from empleobot.runner import Runner, run_session

__all__ = ["main", "run_bot", "Runner", "run_session"]


def run_bot(stop_flag: dict | None = None) -> None:
    """Ejecuta una sesión; compatible con el hilo del panel antiguo."""
    from empleobot.config import load_config
    from empleobot.logging_setup import setup_logging

    config = load_config()
    setup_logging(config.get("log_level", "INFO"))
    stop = (lambda: bool(stop_flag and stop_flag.get("stop"))) if stop_flag is not None else None
    Runner(config, stop_event=stop).run()


def main() -> int:
    argv = sys.argv[1:]
    # La versión 1 usaba --reset-config en la raíz.
    if "--reset-config" in argv:
        from empleobot.config import restaurar_config_fabrica
        from empleobot.paths import config_file

        keep = "--keep-credentials" in argv
        restaurar_config_fabrica(preservar_credenciales=keep)
        print(f"✓ Configuración restaurada en {config_file()}")
        return 0
    return _cli_main(["run"] + argv)


if __name__ == "__main__":
    raise SystemExit(main())

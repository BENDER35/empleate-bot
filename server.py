#!/usr/bin/env python3
"""Compatibilidad: inicia el panel web de EmpleoBot.

La implementación vive en ``empleobot/web.py``.
"""

from __future__ import annotations

import sys

from empleobot.cli import main as cli_main


def main() -> int:
    argv = sys.argv[1:]
    return cli_main(["serve"] + argv)


if __name__ == "__main__":
    raise SystemExit(main())

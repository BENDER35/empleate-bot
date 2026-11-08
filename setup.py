#!/usr/bin/env python3
"""
setup.py — Instalador y verificador del entorno para EmpleoBot.
Ejecutar una sola vez antes del primer uso.
"""

import subprocess
import sys

def run(cmd):
    print(f"  → {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"    ✗ Error: {result.stderr.strip()}")
        return False
    print(f"    ✓ OK")
    return True

def main():
    print("=" * 55)
    print("  EmpleoBot — Configuración del entorno")
    print("=" * 55)
    print()

    print("[1/3] Comprobando Python...")
    v = sys.version_info
    if v.major < 3 or v.minor < 9:
        print(f"  ✗ Se requiere Python 3.9+. Tienes {v.major}.{v.minor}")
        sys.exit(1)
    print(f"  ✓ Python {v.major}.{v.minor}.{v.micro}")
    print()

    print("[2/3] Instalando dependencias Python...")
    run([sys.executable, "-m", "pip", "install", "playwright", "flask",
         "--break-system-packages", "--quiet"])
    print()

    print("[3/3] Instalando navegadores Playwright (Chromium)...")
    run([sys.executable, "-m", "playwright", "install", "chromium"])
    print()

    print("=" * 55)
    print("  ✅ Todo listo. Ahora ejecuta:")
    print()
    print("     python3 server.py")
    print()
    print("  Y abre http://localhost:5000 en tu navegador.")
    print()
    print("  Otros comandos útiles:")
    print("     python3 configurador.py   ← editar config.json en el navegador")
    print("     python3 uninstall.py      ← desinstalar el entorno")
    print("=" * 55)

if __name__ == "__main__":
    main()

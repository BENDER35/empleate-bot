#!/usr/bin/env python3
"""
uninstall.py — Desinstala el entorno de EmpleoBot.

Elimina las dependencias instaladas por setup.py (playwright y flask), los
navegadores descargados por Playwright y los archivos temporales/caché del
proyecto. Los archivos de configuración e historial se conservan por defecto
para no borrar datos sin querer.

Ejemplos:
    python3 uninstall.py                # modo interactivo
    python3 uninstall.py -y             # sin preguntas, conserva config.json e historial
    python3 uninstall.py --purge        # elimina también config.json y el historial
    python3 uninstall.py --keep-deps    # solo navegadores y archivos
    python3 uninstall.py --keep-browser # no tocar los navegadores de Playwright

Los archivos fuente (bot.py, server.py, index.html, etc.) no se eliminan.
"""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

CONFIG_FILE = BASE_DIR / "config.json"
CANDIDATURAS_FILE = BASE_DIR / "candidaturas.json"
LOG_FILE = BASE_DIR / "bot.log"
STATUS_FILE = BASE_DIR / "status.json"
PYCACHE_DIR = BASE_DIR / "__pycache__"

PAQUETES = ["playwright", "flask"]
SCRIPTS_PROYECTO = {"server.py", "bot.py", "configurador.py"}

_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(texto: str, codigo: str) -> str:
    return f"\033[{codigo}m{texto}\033[0m" if _COLOR else texto


def titulo(texto: str) -> None:
    print(_c(texto, "1;36"))


def ok(texto: str) -> None:
    print(_c(f"  ✓ {texto}", "32"))


def aviso(texto: str) -> None:
    print(_c(f"  ! {texto}", "33"))


def error(texto: str) -> None:
    print(_c(f"  ✗ {texto}", "31"))


def preguntar(texto: str, por_defecto: bool = True) -> bool:
    sufijo = "[S/n]" if por_defecto else "[s/N]"
    while True:
        try:
            respuesta = input(f"{texto} {sufijo} ").strip().lower()
        except EOFError:
            return por_defecto
        if not respuesta:
            return por_defecto
        if respuesta in ("s", "si", "sí", "y", "yes"):
            return True
        if respuesta in ("n", "no"):
            return False
        print("  Responde 's' o 'n'.")


def es_venv() -> bool:
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


def _estado_proceso(pid: int) -> str:
    """Devuelve el estado de /proc/<pid>/stat ('Z' = zombi), o '' si no existe."""
    try:
        datos = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        return datos.rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return ""


def procesos_del_proyecto() -> list:
    """Busca procesos de server.py, bot.py o configurador.py de esta carpeta."""
    encontrados = []
    proc = Path("/proc")
    if not proc.is_dir():
        return encontrados

    for entrada in proc.iterdir():
        if not entrada.name.isdigit():
            continue
        pid = int(entrada.name)
        if pid == os.getpid():
            continue

        try:
            crudo = (entrada / "cmdline").read_bytes()
            if not crudo:
                continue
            args = [a.decode("utf-8", "replace") for a in crudo.split(b"\0") if a]
            cwd = Path(os.readlink(entrada / "cwd"))
        except OSError:
            continue

        for arg in args:
            ruta = Path(arg)
            if not ruta.is_absolute():
                ruta = cwd / ruta
            try:
                ruta = ruta.resolve()
            except OSError:
                continue
            if ruta.parent == BASE_DIR and ruta.name in SCRIPTS_PROYECTO:
                encontrados.append((pid, ruta.name, " ".join(args)))
                break

    return encontrados


def detener_procesos(procesos: list) -> bool:
    todo_ok = True
    for pid, script, comando in procesos:
        print(f"  → Deteniendo PID {pid} ({script})…")
        if _estado_proceso(pid) in ("", "Z"):
            aviso("el proceso ya no está en ejecución")
            continue

        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            aviso("el proceso ya no existe")
            continue
        except PermissionError as exc:
            error(f"sin permiso para detenerlo: {exc}")
            todo_ok = False
            continue

        detenido = False
        for _ in range(25):  # hasta 5 segundos
            time.sleep(0.2)
            if _estado_proceso(pid) in ("", "Z"):
                detenido = True
                break

        if detenido:
            ok(f"detenido: {comando[:90]}")
            continue

        try:
            os.kill(pid, signal.SIGKILL)
            time.sleep(0.3)
            ok(f"detenido forzosamente (SIGKILL): {comando[:90]}")
        except OSError as exc:
            error(f"no se pudo detener el PID {pid}: {exc}")
            todo_ok = False

    return todo_ok


def ejecutar(comando: list, descripcion: str) -> bool:
    print(f"  → {descripcion}")
    print(_c(f"    $ {' '.join(comando)}", "2"))
    try:
        resultado = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        error("la operación superó los 5 minutos")
        return False
    except OSError as exc:
        error(str(exc))
        return False

    salida = (resultado.stdout or "").strip()
    errores = (resultado.stderr or "").strip()

    if salida:
        for linea in salida.splitlines()[-10:]:
            print(f"      {linea}")
    if errores and resultado.returncode != 0:
        for linea in errores.splitlines()[-5:]:
            print(_c(f"      {linea}", "31"))

    if resultado.returncode == 0:
        ok("hecho")
        return True

    error(f"el comando terminó con código {resultado.returncode}")
    return False


# ── Navegadores de Playwright ─────────────────────────────────────────────────

def _playwright_disponible():
    try:
        resultado = subprocess.run(
            [sys.executable, "-m", "playwright", "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, ""

    if resultado.returncode != 0:
        return False, ""

    salida = (resultado.stdout or resultado.stderr or "").strip().splitlines()
    return True, salida[0] if salida else ""


def _limpiar_cache_navegadores_manual() -> bool:
    """Fallback: borra solo Chromium/ffmpeg de la caché de Playwright."""
    cache = Path.home() / ".cache" / "ms-playwright"
    if not cache.is_dir():
        aviso("no se encontró la caché de Playwright")
        return True

    candidatos = sorted(
        p
        for p in cache.iterdir()
        if p.is_dir() and (p.name.startswith("chromium") or p.name.startswith("ffmpeg"))
    )
    if not candidatos:
        aviso(f"no hay navegadores Chromium en {cache}")
        return True

    print(f"  → Eliminando navegadores de la caché: {cache}")
    todo_ok = True
    for carpeta in candidatos:
        try:
            shutil.rmtree(carpeta)
            ok(f"eliminada {carpeta.name}")
        except OSError as exc:
            error(f"{carpeta.name}: {exc}")
            todo_ok = False
    return todo_ok


def desinstalar_navegadores() -> bool:
    disponible, version = _playwright_disponible()

    if disponible:
        print(f"  → Playwright detectado: {version}")
        if ejecutar(
            [sys.executable, "-m", "playwright", "uninstall"],
            "Eliminando navegadores descargados por Playwright",
        ):
            return True
        aviso("la CLI de Playwright falló; se intentará limpiar la caché manualmente")
    else:
        aviso("Playwright ya no está disponible como módulo; se revisará la caché")

    return _limpiar_cache_navegadores_manual()


# ── Paquetes Python ───────────────────────────────────────────────────────────

def desinstalar_paquetes() -> bool:
    base = [sys.executable, "-m", "pip", "uninstall", "-y", *PAQUETES]

    # En Python del sistema (PEP 668) hace falta el flag; en un venv no.
    comandos = []
    if not es_venv():
        comandos.append(base + ["--break-system-packages"])
    comandos.append(base)

    for indice, comando in enumerate(comandos):
        if ejecutar(comando, "Desinstalando paquetes Python: " + ", ".join(PAQUETES)):
            # pip no elimina dependencias transitivas (greenlet, pyee, etc.).
            aviso("las dependencias transitivas (greenlet, pyee…) no se tocan")
            return True
        if indice < len(comandos) - 1:
            aviso("reintentando sin --break-system-packages…")

    return False


# ── Archivos locales ──────────────────────────────────────────────────────────

def eliminar(ruta: Path, etiqueta: str) -> bool:
    if not ruta.exists():
        return True
    try:
        if ruta.is_dir():
            shutil.rmtree(ruta)
        else:
            ruta.unlink()
        print(f"    ✓ {etiqueta}: {ruta}")
        return True
    except OSError as exc:
        print(f"    ✗ {etiqueta}: {exc}")
        return False


def limpiar_archivos(borrar_config: bool, borrar_historial: bool) -> bool:
    print("  → Eliminando caché y archivos temporales…")
    todo_ok = True

    for ruta, etiqueta in (
        (PYCACHE_DIR, "Caché Python"),
        (BASE_DIR / ".pytest_cache", "Caché de tests"),
        (LOG_FILE, "Log del bot"),
        (STATUS_FILE, "Estado del bot"),
    ):
        todo_ok = eliminar(ruta, etiqueta) and todo_ok

    if borrar_config:
        todo_ok = eliminar(CONFIG_FILE, "Configuración") and todo_ok
        todo_ok = eliminar(CONFIG_FILE.with_name(CONFIG_FILE.name + ".tmp"), "Configuración temporal") and todo_ok
    else:
        aviso("config.json conservado (puedes borrarlo a mano)")

    if borrar_historial:
        todo_ok = eliminar(CANDIDATURAS_FILE, "Historial de candidaturas") and todo_ok
    else:
        aviso("candidaturas.json conservado (puedes borrarlo a mano)")

    return todo_ok


# ── Programa principal ────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Desinstala el entorno de EmpleoBot (dependencias, navegadores y caché)."
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="No hacer preguntas. Conserva config.json y candidaturas.json.",
    )
    parser.add_argument(
        "--purge",
        action="store_true",
        help="Elimina también config.json (credenciales) y candidaturas.json (historial).",
    )
    parser.add_argument(
        "--keep-deps",
        action="store_true",
        help="No desinstalar los paquetes Python playwright y flask.",
    )
    parser.add_argument(
        "--keep-browser",
        action="store_true",
        help="No eliminar los navegadores descargados por Playwright.",
    )
    args = parser.parse_args()

    print()
    titulo("=" * 62)
    titulo("  EmpleoBot — Desinstalación del entorno")
    titulo("=" * 62)
    print(f"  Directorio: {BASE_DIR}")
    print(f"  Python:     {sys.version.split()[0]} ({'venv' if es_venv() else 'sistema'})")
    print()

    procesos = procesos_del_proyecto()
    if procesos:
        aviso(f"Se detectaron {len(procesos)} proceso(s) del proyecto en ejecución:")
        for pid, script, comando in procesos:
            print(f"      PID {pid}: {comando[:100]}")
    else:
        print("  No hay procesos del bot o del servidor en ejecución.")

    detener = bool(procesos)
    borrar_navegadores = not args.keep_browser
    desinstalar_deps = not args.keep_deps
    borrar_config = bool(args.purge)
    borrar_historial = bool(args.purge)

    if not args.yes:
        print()
        if procesos:
            detener = preguntar("¿Detener los procesos del proyecto antes de continuar?", True)
        if borrar_navegadores:
            borrar_navegadores = preguntar(
                "¿Eliminar los navegadores descargados por Playwright?", True
            )
        if desinstalar_deps:
            desinstalar_deps = preguntar(
                "¿Desinstalar los paquetes Python playwright y flask?", True
            )
        borrar_config = preguntar(
            "¿Eliminar config.json (contiene tus credenciales)?",
            borrar_config,
        )
        borrar_historial = preguntar(
            "¿Eliminar candidaturas.json (historial de candidaturas)?",
            borrar_historial,
        )

    # ── Resumen antes de ejecutar ────────────────────────────────────────────
    print()
    titulo("  Plan de desinstalación")
    if detener and procesos:
        print(f"    • Detener {len(procesos)} proceso(s) del proyecto")
    if borrar_navegadores:
        print("    • Eliminar navegadores de Playwright (Chromium, ffmpeg…)")
    else:
        print("    · Conservar navegadores de Playwright")
    if desinstalar_deps:
        print("    • Desinstalar paquetes Python: playwright, flask")
    else:
        print("    · Conservar paquetes Python")
    print("    • Eliminar __pycache__, bot.log y status.json")
    if borrar_config:
        print("    • Eliminar config.json (credenciales)")
    else:
        print("    · Conservar config.json")
    if borrar_historial:
        print("    • Eliminar candidaturas.json (historial)")
    else:
        print("    · Conservar candidaturas.json")
    print()

    if not args.yes and not preguntar("¿Continuar con la desinstalación?", True):
        print("  Desinstalación cancelada.")
        return 0

    print()
    fallos = []

    if detener and procesos:
        if not detener_procesos(procesos):
            fallos.append("detener procesos")
        print()

    if borrar_navegadores:
        if not desinstalar_navegadores():
            fallos.append("navegadores de Playwright")
        print()

    if desinstalar_deps:
        if not desinstalar_paquetes():
            fallos.append("paquetes Python")
        print()

    if not limpiar_archivos(borrar_config, borrar_historial):
        fallos.append("archivos locales")

    print()
    titulo("=" * 62)
    if fallos:
        titulo("  Desinstalación terminada con incidencias")
        print("  Revisa: " + ", ".join(fallos))
        print("  Puedes volver a ejecutar el script o completar esos pasos a mano.")
    else:
        titulo("  ✅ Desinstalación completada")
    titulo("=" * 62)

    if not borrar_config:
        print(f"  · config.json conservado en: {CONFIG_FILE}")
    if not borrar_historial:
        print(f"  · Historial conservado en:   {CANDIDATURAS_FILE}")
    print("  · Los archivos fuente del proyecto no se han eliminado.")
    print("    Puedes borrar esta carpeta manualmente si ya no la necesitas.")
    print()

    return 1 if fallos else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  Desinstalación interrumpida por el usuario.")
        sys.exit(130)

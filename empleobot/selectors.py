"""Selectores configurables para el portal.

Los selectores viven en ``selectors.json`` para poder actualizarlos sin tocar
el código cuando el portal cambie su HTML. Cada grupo admite una lista de
alternativas; se usa la primera que exista y sea visible.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

from .paths import PACKAGE_DIR

log = logging.getLogger("empleobot")

DEFAULT_SELECTORS_FILE = PACKAGE_DIR / "selectors.json"


class SelectorError(RuntimeError):
    """No se encontró ningún selector válido."""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_selectors(path: str | Path | None = None) -> dict[str, Any]:
    """Carga los selectores por defecto y aplica un fichero de usuario opcional."""
    try:
        defaults = json.loads(DEFAULT_SELECTORS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:  # pragma: no cover - defensivo
        raise SelectorError(f"No se pudieron cargar los selectores por defecto: {exc}") from exc

    if not path:
        return defaults

    file = Path(path).expanduser()
    if not file.exists():
        raise SelectorError(f"No se encontró el fichero de selectores: {file}")
    try:
        custom = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SelectorError(f"Selectores inválidos en {file}: {exc}") from exc
    if not isinstance(custom, dict):
        raise SelectorError("El fichero de selectores debe contener un objeto JSON.")
    return _deep_merge(defaults, custom)


class Selectors:
    def __init__(self, data: dict[str, Any] | None = None, path: str | Path | None = None):
        self.data = data if data is not None else load_selectors(path)

    def get(self, group: str, key: str) -> list[str]:
        value = self.data.get(group, {}).get(key, [])
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            return [str(item) for item in value if str(item).strip()]
        return []

    def first(self, group: str, key: str) -> str:
        values = self.get(group, key)
        if not values:
            raise SelectorError(f"No hay selectores para {group}.{key}")
        return values[0]

    def find(self, page, group: str, key: str, root=None):
        """Devuelve el primer locator que exista, aunque no sea visible."""
        base = root if root is not None else page
        selectors = self.get(group, key)
        for selector in selectors:
            try:
                locator = base.locator(selector)
                if locator.count() > 0:
                    return locator.first
            except Exception:
                continue
        return None

    def find_visible(self, page, group: str, key: str, root=None, timeout_ms: int = 0):
        """Devuelve el primer locator visible; espera hasta ``timeout_ms``."""
        import time

        base = root if root is not None else page
        selectors = self.get(group, key)
        if not selectors:
            return None
        deadline = time.monotonic() + max(0, timeout_ms) / 1000.0
        while True:
            for selector in selectors:
                try:
                    locator = base.locator(selector).first
                    if locator.count() > 0 and locator.is_visible():
                        return locator
                except Exception:
                    continue
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.25)

    def any_visible(self, page, group: str, key: str, root=None) -> bool:
        return self.find_visible(page, group, key, root=root) is not None

    def describe(self, group: str, key: str) -> str:
        return " | ".join(self.get(group, key))


def save_selectors(data: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path

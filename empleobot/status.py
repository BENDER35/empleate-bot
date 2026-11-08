"""Estado de la sesión compartido entre el bot y el panel web."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import legacy_status_file, status_file

_LOCK = threading.RLock()


def _default() -> dict[str, Any]:
    return {
        "estado": "idle",
        "mensaje": "Bot detenido.",
        "timestamp": "",
    }


class StatusStore:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path).expanduser() if path else status_file()

    def read(self) -> dict[str, Any]:
        with _LOCK:
            data = self._read_file(self.path)
            if data is None:
                # Compatibilidad con versiones anteriores (status.json en la raíz).
                legacy = self._read_file(legacy_status_file())
                if legacy is not None:
                    return legacy
                return _default()
            return data

    @staticmethod
    def _read_file(path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def write(self, estado: str, mensaje: str, **extra: Any) -> dict[str, Any]:
        data: dict[str, Any] = {
            "estado": estado,
            "mensaje": mensaje,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        data.update(extra)
        with _LOCK:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent)
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, ensure_ascii=False, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_name, self.path)
            finally:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        return data

    def set_idle(self, mensaje: str = "Bot detenido.") -> dict[str, Any]:
        return self.write("idle", mensaje)

    def set_error(self, mensaje: str, **extra: Any) -> dict[str, Any]:
        return self.write("error", mensaje, **extra)

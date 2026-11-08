"""Login fiable y persistencia de sesión para Empléate.

La autenticación se comprueba contra el endpoint oficial
``/empleate/open/pueweb/islogged``, no por la URL. Así se evita el falso
positivo que tenía la versión 1 cuando la URL dejaba de contener ``login``.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import config_fabrica
from .logging_setup import register_secret
from .paths import session_file
from .selectors import Selectors

log = logging.getLogger("empleobot")


class AuthError(RuntimeError):
    """No se pudo iniciar sesión o la sesión no es válida."""


def _mask_user(user: str) -> str:
    if not user:
        return ""
    if len(user) <= 2:
        return "*" * len(user)
    return user[:2] + "*" * max(3, len(user) - 2)


class AuthManager:
    def __init__(
        self,
        config: dict[str, Any] | None = None,
        selectors: Selectors | None = None,
        session_path: str | Path | None = None,
    ):
        self.config = config or config_fabrica()
        self.selectors = selectors or Selectors()
        configured = str(self.config.get("session_path") or "").strip()
        if session_path:
            self.session_path = Path(session_path).expanduser()
        elif configured:
            self.session_path = Path(configured).expanduser()
        else:
            self.session_path = session_file()
        self.islogged_path = str(
            self.config.get("portal", {}).get(
                "islogged_path", "/empleate/open/pueweb/islogged"
            )
        )

    # ── Persistencia ────────────────────────────────────────────────────────

    def load_session(self) -> dict[str, Any] | None:
        if not self.config.get("persistir_sesion", True):
            return None
        if not self.session_path.exists():
            return None
        try:
            data = json.loads(self.session_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.warning("Sesión guardada ilegible; se ignorará: %s", self.session_path)
            return None
        if not isinstance(data, dict) or not isinstance(data.get("storage_state"), dict):
            return None
        return data

    def context_options(self) -> dict[str, Any]:
        options: dict[str, Any] = {}
        session = self.load_session()
        if session:
            options["storage_state"] = session["storage_state"]
            log.info("Sesión previa cargada desde %s", self.session_path)
        return options

    def restore_session_storage(self, context) -> None:
        """Reinyecta sessionStorage, que Playwright no guarda en storage_state."""
        session = self.load_session()
        if not session:
            return
        values = session.get("session_storage") or {}
        if not isinstance(values, dict) or not values:
            return
        payload = json.dumps({str(k): str(v) for k, v in values.items()})
        script = f"""
        (() => {{
          const data = {payload};
          try {{
            for (const [key, value] of Object.entries(data)) {{
              sessionStorage.setItem(key, value);
            }}
          }} catch (error) {{ /* almacenamiento no disponible */ }}
        }})();
        """
        context.add_init_script(script=script)

    def save_session(self, context, page) -> None:
        try:
            storage = context.storage_state()
            try:
                session_storage = page.evaluate(
                    "() => Object.fromEntries(Object.entries(sessionStorage))"
                )
            except Exception:
                session_storage = {}
            data = {
                "version": 1,
                "saved_at": datetime.now().isoformat(timespec="seconds"),
                "user_hint": _mask_user(
                    self.config.get("credenciales", {}).get("usuario", "")
                ),
                "storage_state": storage,
                "session_storage": session_storage,
            }
            self.session_path.parent.mkdir(parents=True, exist_ok=True)
            self.session_path.parent.chmod(0o700)
            fd, tmp_name = tempfile.mkstemp(
                prefix=self.session_path.name + ".",
                suffix=".tmp",
                dir=str(self.session_path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, ensure_ascii=False, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_name, self.session_path)
                try:
                    os.chmod(self.session_path, 0o600)
                except OSError:
                    pass
            finally:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            log.info("Sesión guardada en %s", self.session_path)
        except Exception as exc:
            log.warning("No se pudo guardar la sesión: %s", exc)

    def clear_session(self) -> None:
        try:
            self.session_path.unlink(missing_ok=True)
        except OSError:
            pass

    # ── Comprobación de autenticación ───────────────────────────────────────

    def is_authenticated(self, page) -> bool:
        """Comprueba la sesión contra el servidor y, si falla, contra el DOM."""
        try:
            result = page.evaluate(
                """async (path) => {
                  try {
                    const response = await fetch(path, {
                      credentials: 'include',
                      headers: { 'Accept': 'application/json' },
                    });
                    if (!response.ok) return null;
                    const data = await response.json();
                    const value = data && Object.prototype.hasOwnProperty.call(data, 'response')
                      ? data.response : data;
                    return !!(value === true || value === 1 || value === '1' || value === 'true');
                  } catch (error) {
                    return null;
                  }
                }""",
                self.islogged_path,
            )
            if result is not None:
                return bool(result)
        except Exception:
            pass

        # Fallback: sessionStorage de la propia SPA.
        try:
            stored = page.evaluate(
                """() => {
                  try {
                    const raw = sessionStorage.getItem('pue.isAuthenticated');
                    return raw === null ? null : JSON.parse(raw);
                  } catch (error) { return null; }
                }"""
            )
            if stored is not None:
                return bool(stored) and str(stored) not in {"0", "False", "false"}
        except Exception:
            pass

        # Fallback final: indicadores visibles.
        if self.selectors.any_visible(page, "auth", "indicators"):
            return True
        if self.selectors.any_visible(page, "login", "entry"):
            return False
        return False

    def wait_until_authenticated(self, page, timeout_s: float) -> bool:
        deadline = time.monotonic() + max(1.0, timeout_s)
        while time.monotonic() < deadline:
            if self.is_authenticated(page):
                return True
            time.sleep(1.0)
        return False

    # ── Login ───────────────────────────────────────────────────────────────

    def _open_login_modal(self, page) -> None:
        user = self.selectors.find_visible(page, "login", "user", timeout_ms=1500)
        if user is not None:
            return
        entry = self.selectors.find_visible(page, "login", "entry", timeout_ms=8000)
        if entry is None:
            raise AuthError(
                "No se encontró el botón ENTRAR del portal. Ejecuta "
                "`python -m empleobot diagnose` para revisar los selectores."
            )
        try:
            entry.click()
        except Exception:
            entry.click(force=True)
        if self.selectors.find_visible(page, "login", "user", timeout_ms=10000) is None:
            raise AuthError("El formulario de login no apareció tras pulsar ENTRAR.")

    def _login_error(self, page) -> str:
        for selector in self.selectors.get("login", "error"):
            try:
                locator = page.locator(selector).first
                if locator.count() > 0 and locator.is_visible():
                    text = locator.inner_text(timeout=1000).strip()
                    if text:
                        return text
            except Exception:
                continue
        try:
            form = page.locator("#login-form")
            if form.count() > 0:
                text = form.inner_text(timeout=1000).strip()
                for needle in ("incorrect", "no válid", "no valid", "error"):
                    if needle in text.lower():
                        return text[:300]
        except Exception:
            pass
        return ""

    def login(
        self,
        page,
        *,
        manual: bool = False,
        timeout_s: float | None = None,
    ) -> bool:
        """Inicia sesión. Devuelve True si la sesión queda autenticada."""
        usuario = str(self.config.get("credenciales", {}).get("usuario", "")).strip()
        contrasena = str(self.config.get("credenciales", {}).get("contrasena", ""))
        if contrasena:
            register_secret(contrasena)

        if self.is_authenticated(page):
            log.info("La sesión ya está autenticada.")
            return True

        if manual:
            return self.manual_login(page, timeout_s=timeout_s)

        if not usuario or not contrasena:
            raise AuthError(
                "Faltan credenciales. Configura usuario y contraseña en config.json "
                "o ejecuta `python -m empleobot login` para guardar la sesión."
            )

        log.info("Iniciando sesión como %s…", _mask_user(usuario))
        self._open_login_modal(page)

        user_input = self.selectors.find_visible(page, "login", "user", timeout_ms=5000)
        pass_input = self.selectors.find_visible(page, "login", "password", timeout_ms=5000)
        if user_input is None or pass_input is None:
            raise AuthError("No se encontraron los campos de usuario/contraseña.")

        user_input.fill(usuario)
        pass_input.fill(contrasena)
        time.sleep(0.4)

        # Enter dispara ng-submit; el botón real está oculto.
        try:
            pass_input.press("Enter")
        except Exception:
            pass

        timeout = float(timeout_s or self.config.get("timeout_login_s", 35))
        deadline = time.monotonic() + timeout
        last_error = ""
        while time.monotonic() < deadline:
            if self.is_authenticated(page):
                log.info("Login correcto.")
                time.sleep(1.0)
                self.save_session(page.context, page)
                return True
            error = self._login_error(page)
            if error:
                last_error = error
                # Dar una última oportunidad por si el error es transitorio.
                if time.monotonic() + 3 >= deadline:
                    break
            time.sleep(1.0)

        # Segundo intento: pulsar el submit oculto/label.
        try:
            submit = page.locator("#submit-form")
            if submit.count() > 0:
                submit.click(force=True)
        except Exception:
            try:
                page.locator("label[for='submit-form']").first.click(force=True)
            except Exception:
                pass

        if self.wait_until_authenticated(page, min(10, timeout)):
            log.info("Login correcto tras el segundo intento.")
            time.sleep(1.0)
            self.save_session(page.context, page)
            return True

        if not last_error:
            last_error = self._login_error(page)
        raise AuthError(
            "Login fallido. Comprueba usuario/contraseña."
            + (f" Mensaje del portal: {last_error}" if last_error else "")
        )

    def manual_login(self, page, *, timeout_s: float | None = None) -> bool:
        """Espera a que la persona inicie sesión en un navegador visible."""
        timeout = float(timeout_s or self.config.get("timeout_login_manual_s", 300))
        log.warning(
            "LOGIN MANUAL: inicia sesión en la ventana del navegador. "
            "Esperando hasta %s segundos…",
            int(timeout),
        )
        if self.is_authenticated(page):
            self.save_session(page.context, page)
            return True
        try:
            self._open_login_modal(page)
        except AuthError:
            pass
        if self.wait_until_authenticated(page, timeout):
            log.info("Login manual detectado.")
            time.sleep(1.0)
            self.save_session(page.context, page)
            return True
        raise AuthError("Tiempo de espera para login manual agotado.")

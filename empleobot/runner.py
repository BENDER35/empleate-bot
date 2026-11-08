"""Orquestador de una sesión completa de búsqueda e inscripción."""

from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Callable

from .auth import AuthError, AuthManager
from .config import config_summary
from .models import ApplicationResult, Offer, SessionSummary
from .portal import (
    apply_to_offer,
    collect_offers,
    go_to_search,
    human_pause,
)
from .selectors import Selectors
from .status import StatusStore
from .storage import Storage

log = logging.getLogger("empleobot")


class Runner:
    """Ejecuta una sesión del bot y deja constancia real de cada candidatura."""

    def __init__(
        self,
        config: dict[str, Any],
        *,
        selectors: Selectors | None = None,
        storage: Storage | None = None,
        status: StatusStore | None = None,
        stop_event: Callable[[], bool] | None = None,
        manual_login: bool = False,
    ):
        self.config = config
        self.selectors = selectors or Selectors(
            path=str(config.get("selectores_file") or "") or None
        )
        self.storage = storage or Storage(
            path=str(config.get("db_path") or "") or None
        )
        self.status = status or StatusStore(
            path=str(config.get("status_path") or "") or None
        )
        self.stop_event = stop_event or (lambda: False)
        self.manual_login = manual_login

    # ── Utilidades ──────────────────────────────────────────────────────────

    def _stopped(self) -> bool:
        try:
            return bool(self.stop_event())
        except Exception:
            return False

    def _publish(self, state: str, message: str, summary: SessionSummary, **extra: Any) -> None:
        payload: dict[str, Any] = {
            "aplicadas": summary.applied,
            "total": summary.applied,
            "simuladas": summary.simulated,
            "omitidas": summary.skipped,
            "errores": summary.errors,
            "consideradas": summary.considered,
        }
        if summary.run_id is not None:
            payload["run_id"] = summary.run_id
        payload.update(extra)
        try:
            self.status.write(state, message, **payload)
        except Exception as exc:  # pragma: no cover - defensivo
            log.debug("No se pudo publicar el estado: %s", exc)

    # ── Sesión ──────────────────────────────────────────────────────────────

    def run(self) -> SessionSummary:
        from playwright.sync_api import sync_playwright

        self.storage.initialize()
        dry_run = bool(self.config.get("modo_simulacion", False))
        summary = SessionSummary(
            started_at=datetime.now().isoformat(timespec="seconds")
        )
        summary.run_id = self.storage.start_run(dry_run=dry_run)

        max_apps = int(self.config.get("max_candidaturas_por_sesion", 20))
        max_pages = int(self.config.get("max_paginas", 5))
        headless = bool(self.config.get("headless", True))
        manual = self.manual_login or not headless

        log.info(
            "Sesión iniciada%s. Máximo %s candidaturas, %s páginas.",
            " (simulación)" if dry_run else "",
            max_apps,
            max_pages,
        )
        log.debug("Configuración efectiva: %s", config_summary(self.config))

        self._publish(
            "running",
            "Iniciando navegador…" if not dry_run else "Simulación: iniciando navegador…",
            summary,
        )

        auth = AuthManager(self.config, self.selectors)
        seen: set[str] = set()
        finished_ok = False

        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=False if manual else headless,
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled",
                    ],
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

                portal = self.config.get("portal", {})
                base_url = str(portal.get("base_url", "https://empleate.gob.es")).rstrip("/")
                try:
                    page.goto(f"{base_url}/empleo/", wait_until="domcontentloaded", timeout=60000)
                except Exception as exc:
                    raise AuthError(f"No se pudo abrir el portal: {exc}") from exc

                self._publish(
                    "running",
                    "Iniciando sesión…" if not dry_run else "Simulación: iniciando sesión…",
                    summary,
                )
                auth.login(page, manual=manual)

                if self.config.get("persistir_sesion", True):
                    auth.save_session(context, page)

                completed = False
                for page_index in range(max_pages):
                    if self._stopped():
                        summary.message = "Sesión detenida por el usuario."
                        break
                    if summary.applied + summary.simulated >= max_apps:
                        break

                    try:
                        go_to_search(page, self.config, self.selectors, page_index)
                    except Exception as exc:
                        log.warning("No se pudo cargar la página %s: %s", page_index + 1, exc)
                        summary.errors += 1
                        break

                    offers = collect_offers(page, self.selectors)
                    offers = [offer for offer in offers if offer.offer_id not in seen]
                    if not offers:
                        log.info("No hay más ofertas en la página %s.", page_index + 1)
                        completed = True
                        break

                    log.info("Página %s: %s ofertas nuevas.", page_index + 1, len(offers))
                    for offer in offers:
                        if self._stopped():
                            break
                        if summary.applied + summary.simulated >= max_apps:
                            break
                        seen.add(offer.offer_id)
                        result = self._process_offer(
                            page, offer, summary, dry_run, auth, context
                        )
                        self._account(result, summary)
                        if result.status in {"applied", "simulated"}:
                            human_pause(
                                self.config,
                                "pausa_candidatura_min_s",
                                "pausa_candidatura_max_s",
                            )

                    if self._stopped() or summary.applied + summary.simulated >= max_apps:
                        break
                    human_pause(self.config, "pausa_min_s", "pausa_max_s")

                if self._stopped():
                    summary.message = "Sesión detenida por el usuario."
                elif completed or summary.applied or summary.simulated:
                    summary.message = self._summary_message(summary, dry_run)
                else:
                    summary.message = "No se encontraron ofertas nuevas para procesar."

                try:
                    if self.config.get("persistir_sesion", True):
                        auth.save_session(context, page)
                except Exception:
                    pass
                context.close()
                browser.close()
                finished_ok = True

        except AuthError as exc:
            summary.errors += 1
            summary.message = f"Error de autenticación: {exc}"
            log.error(summary.message)
            self._finish(summary, "error", summary.message)
            raise
        except Exception as exc:
            summary.errors += 1
            summary.message = f"Error inesperado: {exc}"
            log.exception("Error inesperado durante la sesión")
            self._finish(summary, "error", summary.message)
            raise
        finally:
            if not finished_ok and not summary.message:
                summary.message = "Sesión interrumpida."

        summary.finished_at = datetime.now().isoformat(timespec="seconds")
        state = "done"
        if summary.errors and summary.applied == 0 and summary.simulated == 0:
            state = "error"
        self._finish(summary, state, summary.message)
        return summary

    def _process_offer(
        self,
        page,
        offer: Offer,
        summary: SessionSummary,
        dry_run: bool,
        auth: AuthManager,
        context,
    ) -> ApplicationResult:
        summary.considered += 1

        if self.storage.has_applied(offer.offer_id):
            log.info("Omitida (ya inscrita en una sesión anterior): %s", offer.title)
            return ApplicationResult(
                offer_id=offer.offer_id,
                title=offer.title,
                url=offer.url,
                status="already_applied",
                note="Ya inscrita según el historial local.",
            )

        self._publish(
            "running",
            f"Procesando oferta {summary.considered}: {offer.title[:90]}",
            summary,
            oferta_actual=offer.title[:200],
            oferta_id=offer.offer_id,
        )

        result = apply_to_offer(
            page, offer, self.config, self.selectors, dry_run=dry_run
        )

        # Si el portal nos devuelve al login, renovamos la sesión una vez.
        if result.status == "failed" and "sesi" in result.note.lower() and not dry_run:
            try:
                log.warning("Posible sesión caducada; reintentando login…")
                auth.login(page, manual=self.manual_login or not self.config.get("headless", True))
                auth.save_session(context, page)
                result = apply_to_offer(
                    page, offer, self.config, self.selectors, dry_run=dry_run
                )
            except Exception as exc:
                log.warning("No se pudo renovar la sesión: %s", exc)

        try:
            self.storage.record(result)
        except Exception as exc:
            log.warning("No se pudo guardar la candidatura %s: %s", offer.offer_id, exc)

        return result

    def _account(self, result: ApplicationResult, summary: SessionSummary) -> None:
        if result.status == "applied":
            summary.applied += 1
        elif result.status == "simulated":
            summary.simulated += 1
        elif result.status in {"skipped", "already_applied", "external"}:
            summary.skipped += 1
        else:
            summary.errors += 1

        self._publish(
            "running",
            self._summary_message(summary, bool(self.config.get("modo_simulacion", False))),
            summary,
        )

    @staticmethod
    def _summary_message(summary: SessionSummary, dry_run: bool) -> str:
        if dry_run:
            base = (
                f"Simulación en curso. {summary.simulated} formularios completados, "
                f"{summary.skipped} omitidas, {summary.errors} errores."
            )
        else:
            base = (
                f"Sesión en curso. {summary.applied} candidaturas enviadas, "
                f"{summary.skipped} omitidas, {summary.errors} errores."
            )
        return base

    def _finish(self, summary: SessionSummary, state: str, message: str) -> None:
        try:
            if summary.run_id is not None:
                self.storage.finish_run(summary.run_id, summary, status=state)
        except Exception as exc:
            log.debug("No se pudo cerrar la ejecución: %s", exc)
        self._publish(state, message, summary)


def run_session(config: dict[str, Any], **kwargs: Any) -> SessionSummary:
    return Runner(config, **kwargs).run()

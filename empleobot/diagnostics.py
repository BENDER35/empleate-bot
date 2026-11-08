"""Diagnóstico del portal en modo lectura.

Comprueba conectividad, autenticación, selectores y estructura de las ofertas
sin enviar ninguna candidatura. Los resultados se guardan en ``diagnostico/``
para poder revisarlos cuando el portal cambie.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from .auth import AuthManager
from .config import config_summary
from .paths import diagnostics_dir
from .portal import build_search_url, collect_offers, dismiss_overlays
from .selectors import Selectors

log = logging.getLogger("empleobot")

_SELECTOR_CHECKS = [
    ("login", "entry"),
    ("login", "user"),
    ("login", "password"),
    ("login", "submit"),
    ("auth", "indicators"),
    ("search", "input"),
    ("search", "offer_links"),
    ("offer", "title"),
    ("offer", "inscribe"),
    ("offer", "unsubscribe"),
    ("offer", "modal"),
    ("offer", "profile"),
    ("offer", "cover_letter"),
    ("offer", "document"),
    ("offer", "answer1"),
    ("offer", "answer2"),
    ("offer", "answer3"),
    ("offer", "answer4"),
    ("offer", "accept"),
    ("offer", "accept_step1"),
    ("offer", "cancel"),
]


def _selector_report(page, selectors: Selectors) -> dict[str, Any]:
    report: dict[str, Any] = {}
    for group, key in _SELECTOR_CHECKS:
        item: dict[str, Any] = {"selectors": selectors.get(group, key)}
        found = None
        for selector in item["selectors"]:
            try:
                locator = page.locator(selector)
                if locator.count() > 0:
                    item["matched"] = selector
                    item["count"] = locator.count()
                    try:
                        item["visible"] = locator.first.is_visible()
                    except Exception:
                        item["visible"] = None
                    found = selector
                    break
            except Exception:
                continue
        if found is None:
            item["matched"] = None
            item["count"] = 0
            item["visible"] = False
        report[f"{group}.{key}"] = item
    return report


def _snapshot(page, report: dict[str, Any], name: str, screenshots: list[str]) -> None:
    try:
        directory = diagnostics_dir()
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        html_path = directory / f"{stamp}-{name}.html"
        html_path.write_text(page.content(), encoding="utf-8")
        report.setdefault("html", []).append(str(html_path))
        try:
            image_path = directory / f"{stamp}-{name}.png"
            page.screenshot(path=str(image_path), full_page=True)
            screenshots.append(str(image_path))
        except Exception:
            pass
    except Exception as exc:
        log.debug("No se pudo guardar la instantánea %s: %s", name, exc)


def run_diagnostics(
    config: dict[str, Any],
    *,
    selectors: Selectors | None = None,
    offers_to_open: int | None = None,
    save: bool = True,
) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    selectors = selectors or Selectors(
        path=str(config.get("selectores_file") or "") or None
    )
    auth = AuthManager(config, selectors)
    portal = config.get("portal", {})
    base_url = str(portal.get("base_url", "https://empleate.gob.es")).rstrip("/")
    open_count = (
        int(offers_to_open)
        if offers_to_open is not None
        else int(config.get("diagnostico", {}).get("max_ofertas_inspeccion", 3))
    )
    screenshots: list[str] = []
    report: dict[str, Any] = {
        "version": __version__,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "config": config_summary(config),
        "portal": {
            "base_url": base_url,
            "home": f"{base_url}/empleo/",
            "search": build_search_url(config, 0),
            "islogged": str(portal.get("islogged_path", "/empleate/open/pueweb/islogged")),
        },
        "authenticated": None,
        "login_modal": {},
        "search": {},
        "offers": [],
        "selectors": {},
        "screenshots": screenshots,
        "html": [],
        "ok": False,
        "notes": [],
    }

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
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
            page.wait_for_timeout(3000)
            dismiss_overlays(page, selectors)

            report["authenticated"] = auth.is_authenticated(page)
            try:
                report["session_storage"] = page.evaluate(
                    "() => Object.fromEntries(Object.entries(sessionStorage))"
                )
            except Exception:
                report["session_storage"] = {}

            report["selectors"] = _selector_report(page, selectors)
            _snapshot(page, report, "home", screenshots)

            # Abrir el modal de login solo si no hay sesión; es una acción inocua.
            if not report["authenticated"]:
                entry = selectors.find_visible(page, "login", "entry", timeout_ms=8000)
                if entry is not None:
                    try:
                        entry.click()
                        page.wait_for_timeout(1500)
                        report["login_modal"] = {
                            "visible": True,
                            "user": selectors.find_visible(
                                page, "login", "user", timeout_ms=5000
                            )
                            is not None,
                            "password": selectors.find_visible(
                                page, "login", "password", timeout_ms=5000
                            )
                            is not None,
                        }
                        _snapshot(page, report, "login-modal", screenshots)
                        cancel = selectors.find_visible(
                            page, "login", "cancel", timeout_ms=1000
                        )
                        if cancel is None:
                            cancel = selectors.find_visible(
                                page, "login", "entry", timeout_ms=1000
                            )
                        if cancel is not None and cancel is not entry:
                            pass
                    except Exception as exc:
                        report["login_modal"] = {"visible": False, "error": str(exc)}
                else:
                    report["notes"].append(
                        "No se encontró el botón ENTRAR; revisa login.entry en selectors.json."
                    )

            # Búsqueda
            search_url = build_search_url(config, 0)
            try:
                page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(4000)
                dismiss_overlays(page, selectors)
                offers = collect_offers(page, selectors)
                report["search"] = {
                    "url": search_url,
                    "offers_found": len(offers),
                    "sample": [offer.__dict__ for offer in offers[:15]],
                    "no_results_visible": selectors.any_visible(
                        page, "search", "no_results"
                    ),
                }
                _snapshot(page, report, "search", screenshots)
                report["selectors"].update(
                    {
                        f"search.{key}": value
                        for key, value in _selector_report(page, selectors).items()
                        if key.startswith("search.")
                    }
                )
            except Exception as exc:
                report["search"] = {"url": search_url, "error": str(exc)}

            # Ofertas: inspección de solo lectura.
            samples = report.get("search", {}).get("sample", [])[: max(0, open_count)]
            for item in samples:
                offer_report: dict[str, Any] = {
                    "offer_id": item.get("offer_id", ""),
                    "url": item.get("url", ""),
                }
                try:
                    page.goto(item["url"], wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(3500)
                    dismiss_overlays(page, selectors)
                    title = selectors.find_visible(page, "offer", "title", timeout_ms=8000)
                    offer_report["title"] = (
                        title.inner_text(timeout=3000).strip() if title else ""
                    )
                    offer_report["has_inscribe"] = (
                        selectors.find_visible(page, "offer", "inscribe", timeout_ms=1500)
                        is not None
                    )
                    offer_report["already_applied"] = (
                        selectors.find_visible(
                            page, "offer", "unsubscribe", timeout_ms=800
                        )
                        is not None
                    )
                    _snapshot(page, report, f"oferta-{item.get('offer_id')}", screenshots)
                    if offer_report["has_inscribe"]:
                        try:
                            inscribe = selectors.find_visible(
                                page, "offer", "inscribe", timeout_ms=3000
                            )
                            inscribe.click()
                            page.wait_for_timeout(1200)
                            offer_report["modal"] = {
                                "visible": selectors.find_visible(
                                    page, "offer", "modal", timeout_ms=5000
                                )
                                is not None,
                                "step1": selectors.find_visible(
                                    page, "offer", "step1", timeout_ms=2000
                                )
                                is not None,
                                "step2": selectors.find_visible(
                                    page, "offer", "step2", timeout_ms=2000
                                )
                                is not None,
                                "profile": selectors.find_visible(
                                    page, "offer", "profile", timeout_ms=2000
                                )
                                is not None,
                                "cover_letter": selectors.find_visible(
                                    page, "offer", "cover_letter", timeout_ms=2000
                                )
                                is not None,
                                "document": selectors.find_visible(
                                    page, "offer", "document", timeout_ms=2000
                                )
                                is not None,
                                "answer4": selectors.find_visible(
                                    page, "offer", "answer4", timeout_ms=2000
                                )
                                is not None,
                            }
                            _snapshot(
                                page,
                                report,
                                f"modal-{item.get('offer_id')}",
                                screenshots,
                            )
                            cancel = selectors.find_visible(
                                page, "offer", "cancel", timeout_ms=2000
                            )
                            if cancel is not None:
                                cancel.click(force=True)
                                page.wait_for_timeout(500)
                        except Exception as exc:
                            offer_report["modal_error"] = str(exc)
                except Exception as exc:
                    offer_report["error"] = str(exc)
                report["offers"].append(offer_report)

            report["ok"] = bool(report.get("search", {}).get("offers_found"))
            if not report["authenticated"]:
                report["notes"].append(
                    "Sesión anónima: las ofertas se pueden ver, pero no inscribirse. "
                    "Ejecuta `python -m empleobot login` para guardar una sesión."
                )
            if not report["ok"]:
                report["notes"].append(
                    "No se encontraron ofertas. Revisa palabra_clave, provincia o selectores."
                )
        except Exception as exc:
            report["error"] = str(exc)
            log.exception("El diagnóstico falló")
            try:
                _snapshot(page, report, "error", screenshots)
            except Exception:
                pass
        finally:
            try:
                context.close()
                browser.close()
            except Exception:
                pass

    if save:
        try:
            directory = diagnostics_dir()
            directory.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            path = directory / f"diagnostico-{stamp}.json"
            path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            report["report_path"] = str(path)
            latest = directory / "ultimo.json"
            latest.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception as exc:
            log.warning("No se pudo guardar el diagnóstico: %s", exc)

    return report


def summarize(report: dict[str, Any]) -> str:
    lines = [
        f"Diagnóstico EmpleoBot {report.get('version', '')}",
        f"  Fecha: {report.get('generated_at', '')}",
        f"  Autenticado: {'sí' if report.get('authenticated') else 'no'}",
        f"  Búsqueda: {report.get('search', {}).get('url', '')}",
        f"  Ofertas encontradas: {report.get('search', {}).get('offers_found', 0)}",
    ]
    if report.get("login_modal"):
        modal = report["login_modal"]
        lines.append(
            "  Modal de login: "
            + (
                f"visible (usuario={modal.get('user')}, contraseña={modal.get('password')})"
                if modal.get("visible")
                else f"no visible {modal.get('error', '')}".strip()
            )
        )
    missing = [
        key
        for key, item in report.get("selectors", {}).items()
        if not item.get("matched") and not key.startswith("offer.accept")
    ]
    if missing:
        lines.append("  Selectores sin coincidencia: " + ", ".join(sorted(missing)))
    lines.append(f"  Ofertas inspeccionadas: {len(report.get('offers', []))}")
    for note in report.get("notes", []):
        lines.append(f"  Nota: {note}")
    if report.get("error"):
        lines.append(f"  Error: {report['error']}")
    if report.get("report_path"):
        lines.append(f"  Informe: {report['report_path']}")
    return "\n".join(lines)

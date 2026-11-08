"""Automatización del portal Empléate: búsqueda, ofertas e inscripción."""

from __future__ import annotations

import logging
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlparse

from .models import ApplicationResult, Offer
from .provinces import province_code
from .paths import diagnostics_dir
from .selectors import Selectors

log = logging.getLogger("empleobot")


class PortalError(RuntimeError):
    """Error de navegación o de estructura del portal."""


class QuestionnaireRequired(PortalError):
    """La oferta exige respuestas que no están configuradas."""


class OfferUnavailable(PortalError):
    """La oferta ya no está disponible o no admite inscripción."""


def human_pause(config: dict[str, Any], min_key: str, max_key: str) -> None:
    ritmo = config.get("ritmo", {})
    minimum = float(ritmo.get(min_key, 1.5))
    maximum = float(ritmo.get(max_key, 4.0))
    time.sleep(random.uniform(minimum, max(maximum, minimum)))


def build_search_url(config: dict[str, Any], page_index: int = 0) -> str:
    """Construye la URL real del buscador (página 0-based)."""
    portal = config.get("portal", {})
    base = str(portal.get("base_url", "https://empleate.gob.es")).rstrip("/")
    path = str(portal.get("search_path", "/empleo/#/trabajo"))
    keyword = str(config.get("filtros", {}).get("palabra_clave") or "*").strip() or "*"
    url = f"{base}{path}?search={quote_plus(keyword)}&pag={max(0, int(page_index))}"
    code = config.get("filtros", {}).get("provincia_codigo") or ""
    if not code:
        code = province_code(config.get("filtros", {}).get("provincia", ""))
    if code:
        url += f"&provincia={quote_plus(str(code))}"
    return url


def _visible(page, locator) -> bool:
    try:
        return locator.count() > 0 and locator.first.is_visible()
    except Exception:
        return False


def dismiss_overlays(page, selectors: Selectors) -> None:
    """Cierra cookies, encuestas y modales que puedan tapar los botones."""
    candidates = [
        "a.cc-cookie-accept",
        "button.close:has-text('Close')",
        "button.close:has-text('×')",
        "button:has-text('Cerrar')",
        "button:has-text('Cancelar')",
    ]
    for selector in candidates:
        try:
            locator = page.locator(selector).first
            if _visible(page, locator):
                locator.click(force=True, timeout=2000)
                time.sleep(0.3)
        except Exception:
            continue
    # La encuesta usa un botón con clase goToEnc y un modal propio.
    try:
        survey = page.locator(".modal.in button.close, .modal.show button.close").first
        if _visible(page, survey):
            survey.click(force=True, timeout=2000)
            time.sleep(0.3)
    except Exception:
        pass


def go_to_search(
    page,
    config: dict[str, Any],
    selectors: Selectors,
    page_index: int = 0,
    *,
    retries: int = 3,
) -> str:
    url = build_search_url(config, page_index)
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            log.info("Buscando ofertas (página %s): %s", page_index + 1, url)
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            dismiss_overlays(page, selectors)
            wait_for_results(page, selectors, timeout_ms=20000)
            return url
        except Exception as exc:
            last_error = exc
            log.warning("Intento %s/%s de búsqueda fallido: %s", attempt, retries, exc)
            time.sleep(2 + attempt * 2)
    raise PortalError(f"No se pudo cargar el buscador: {last_error}")


def wait_for_results(page, selectors: Selectors, timeout_ms: int = 20000) -> None:
    deadline = time.monotonic() + timeout_ms / 1000.0
    while time.monotonic() < deadline:
        try:
            count = page.locator(selectors.first("search", "offer_links")).count()
            if count > 0:
                return
        except Exception:
            pass
        if selectors.any_visible(page, "search", "no_results"):
            return
        time.sleep(0.5)


def collect_offers(page, selectors: Selectors) -> list[Offer]:
    """Extrae ofertas visibles del listado, deduplicadas por ID numérico."""
    script = """
    (selector) => {
      const nodes = Array.from(document.querySelectorAll(selector));
      const seen = new Set();
      const offers = [];
      for (const node of nodes) {
        const href = node.href || '';
        const text = (node.textContent || '').replace(/\\s+/g, ' ').trim();
        if (!href.includes('#/oferta/') || text.length < 2) continue;
        if (node.offsetParent === null && getComputedStyle(node).position !== 'fixed') {
          // Los duplicados ocultos de la tarjeta no aportan nada.
          if (offers.some((item) => item.href === href)) continue;
        }
        const clean = href.split('?')[0];
        const parts = clean.split('/').filter(Boolean);
        const last = parts[parts.length - 1] || '';
        const match = last.match(/(\\d{5,})/);
        if (!match) continue;
        const offerId = match[1];
        if (seen.has(offerId)) continue;
        seen.add(offerId);
        offers.push({ offer_id: offerId, title: text.slice(0, 300), url: href });
      }
      return offers;
    }
    """
    try:
        raw = page.evaluate(script, selectors.first("search", "offer_links"))
    except Exception as exc:
        log.warning("No se pudieron leer las ofertas: %s", exc)
        return []
    offers = [Offer.from_dict(item) for item in raw if isinstance(item, dict)]
    return [offer for offer in offers if offer.offer_id and offer.url]


def _wait_offer_detail(page, selectors: Selectors, timeout_ms: int = 20000) -> bool:
    deadline = time.monotonic() + timeout_ms / 1000.0
    while time.monotonic() < deadline:
        if selectors.find_visible(page, "offer", "title", timeout_ms=500) is not None:
            return True
        if selectors.any_visible(page, "offer", "not_found"):
            return False
        time.sleep(0.5)
    return False


def open_offer(page, offer: Offer, selectors: Selectors, *, retries: int = 2) -> str:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            page.goto(offer.url, wait_until="domcontentloaded", timeout=60000)
            dismiss_overlays(page, selectors)
            if not _wait_offer_detail(page, selectors):
                raise OfferUnavailable("La oferta no está disponible o redirige a 404.")
            title_locator = selectors.find_visible(page, "offer", "title", timeout_ms=3000)
            title = title_locator.inner_text(timeout=3000).strip() if title_locator else offer.title
            return title or offer.title
        except Exception as exc:
            last_error = exc
            log.warning("Intento %s/%s abriendo oferta %s: %s", attempt, retries, offer.offer_id, exc)
            time.sleep(2)
    raise PortalError(f"No se pudo abrir la oferta {offer.offer_id}: {last_error}")


def get_company(page, selectors: Selectors) -> str:
    locator = selectors.find_visible(page, "offer", "company", timeout_ms=1000)
    if locator is None:
        return ""
    try:
        return locator.inner_text(timeout=1000).strip()[:200]
    except Exception:
        return ""


def is_already_applied(page, selectors: Selectors) -> bool:
    if selectors.any_visible(page, "offer", "unsubscribe"):
        return True
    # Si el botón de inscribirse está oculto y hay rastro de inscripción.
    inscribe = selectors.find_visible(page, "offer", "inscribe", timeout_ms=500)
    if inscribe is None:
        for selector in selectors.get("offer", "success"):
            try:
                locator = page.locator(selector).first
                if locator.count() > 0 and locator.is_visible():
                    return True
            except Exception:
                continue
    return False


def has_inscribe_button(page, selectors: Selectors) -> bool:
    return selectors.find_visible(page, "offer", "inscribe", timeout_ms=2000) is not None


def _click(locator) -> None:
    try:
        locator.click(timeout=8000)
    except Exception:
        locator.click(force=True, timeout=8000)


def _select_question(page, selector: str, configured: str, strategy: str, *, label: str) -> str:
    """Selecciona una opción de un <select> oculto por el plugin chosen."""
    try:
        page.wait_for_function(
            """(sel) => {
              const el = document.querySelector(sel);
              return !!(el && el.options && el.options.length > 1);
            }""",
            arg=selector,
            timeout=12000,
        )
    except Exception as exc:
        raise QuestionnaireRequired(f"No se cargaron las opciones de {label}: {exc}") from exc

    options = page.evaluate(
        """(sel) => Array.from(document.querySelector(sel).options).map((o, index) => ({
          index, value: o.value, label: (o.textContent || '').trim()
        }))""",
        selector,
    )
    options = [
        option
        for option in options
        if str(option.get("value", "")).strip() or str(option.get("label", "")).strip()
    ]
    if not options:
        raise QuestionnaireRequired(f"La pregunta {label} no tiene opciones.")

    chosen = None
    if configured:
        wanted = configured.strip().lower()
        for option in options:
            if str(option.get("value", "")).strip().lower() == wanted:
                chosen = option
                break
            if str(option.get("label", "")).strip().lower() == wanted:
                chosen = option
                break
            if wanted in str(option.get("label", "")).strip().lower():
                chosen = option
                break
    if chosen is None:
        if strategy != "primer_opcion":
            raise QuestionnaireRequired(
                f"La oferta exige responder «{label}» y no hay respuesta configurada."
            )
        chosen = options[0]
        log.warning("Pregunta %s sin respuesta configurada; se usa la primera opción.", label)

    locator = page.locator(selector).first
    for kwargs in (
        {"label": chosen["label"]},
        {"value": chosen["value"]},
        {"index": chosen["index"]},
    ):
        try:
            locator.select_option(force=True, timeout=5000, **kwargs)
            return str(chosen.get("label") or chosen.get("value") or "")
        except Exception:
            continue
    raise QuestionnaireRequired(f"No se pudo seleccionar una opción en {label}.")


def _fill_questionnaire(page, config: dict[str, Any], selectors: Selectors) -> None:
    step1 = selectors.find_visible(page, "offer", "step1", timeout_ms=1200)
    if step1 is None:
        return

    strategy = str(config.get("estrategia_cuestionario", "omitir"))
    answers = config.get("respuestas", {})
    for index in (1, 2, 3):
        selector = f"#answer{index}"
        try:
            exists = page.locator(selector).count() > 0
        except Exception:
            exists = False
        if not exists:
            continue
        # Solo es una pregunta real si tiene opciones cargadas.
        try:
            option_count = page.evaluate(
                "(sel) => document.querySelector(sel)?.options?.length || 0", selector
            )
        except Exception:
            option_count = 0
        if option_count <= 1:
            continue
        _select_question(
            page,
            selector,
            str(answers.get(f"answer{index}", "")),
            strategy,
            label=f"answer{index}",
        )
        time.sleep(0.3)

    answer4 = page.locator("#answer4")
    try:
        if answer4.count() > 0 and answer4.first.is_visible():
            configured = str(answers.get("answer4", "")).strip()
            if not configured and strategy != "primer_opcion":
                raise QuestionnaireRequired(
                    "La oferta exige una respuesta escrita (answer4) y no está configurada."
                )
            answer4.first.fill(configured or "Sin comentarios")
            time.sleep(0.3)
    except QuestionnaireRequired:
        raise
    except Exception:
        pass

    next_button = selectors.find_visible(page, "offer", "accept_step1", timeout_ms=5000)
    if next_button is None:
        raise PortalError("No se encontró el botón Siguiente del cuestionario.")
    _click(next_button)
    time.sleep(1.0)


def _select_profile(page, config: dict[str, Any], selectors: Selectors) -> None:
    selector = "#groupAccountFilter"
    try:
        page.wait_for_function(
            """(sel) => {
              const el = document.querySelector(sel);
              return !!(el && el.options && el.options.length > 0);
            }""",
            arg=selector,
            timeout=12000,
        )
    except Exception as exc:
        raise PortalError(f"No se cargaron los perfiles/CV: {exc}") from exc

    options = page.evaluate(
        """(sel) => Array.from(document.querySelector(sel).options).map((o, index) => ({
          index, value: o.value, label: (o.textContent || '').trim()
        }))""",
        selector,
    )
    options = [
        option
        for option in options
        if str(option.get("value", "")).strip() and str(option.get("label", "")).strip()
    ]
    if not options:
        raise PortalError("La cuenta no tiene ningún perfil/CV para inscribirse.")

    wanted = str(config.get("perfil_cv", "")).strip().lower()
    chosen = None
    if wanted:
        for option in options:
            if wanted == str(option.get("label", "")).strip().lower() or wanted == str(
                option.get("value", "")
            ).strip().lower():
                chosen = option
                break
    if chosen is None:
        chosen = options[0]
        if len(options) > 1:
            log.warning(
                "Hay %s perfiles/CV; se usa «%s». Configura 'perfil_cv' para elegir otro.",
                len(options),
                chosen.get("label"),
            )

    locator = page.locator(selector).first
    for kwargs in (
        {"label": chosen["label"]},
        {"value": chosen["value"]},
        {"index": chosen["index"]},
    ):
        try:
            locator.select_option(force=True, timeout=5000, **kwargs)
            return
        except Exception:
            continue
    raise PortalError("No se pudo seleccionar el perfil/CV.")


def _fill_cover_letter(page, config: dict[str, Any]) -> None:
    letter = str(config.get("carta_presentacion", "")).strip()
    if not letter:
        return
    locator = page.locator("#coverLetter")
    try:
        if locator.count() > 0:
            locator.first.fill(letter, timeout=5000)
            time.sleep(0.3)
    except Exception as exc:
        log.warning("No se pudo rellenar la carta de presentación: %s", exc)


def _upload_cv(page, config: dict[str, Any]) -> None:
    raw_path = str(config.get("cv_path", "")).strip()
    if not raw_path:
        return
    path = Path(raw_path).expanduser()
    if not path.exists():
        log.warning("CV configurado pero no encontrado: %s", path)
        return
    locator = page.locator("#documentos")
    try:
        if locator.count() > 0:
            locator.first.set_input_files(str(path), timeout=10000)
            log.info("CV adjuntado: %s", path.name)
            time.sleep(0.5)
    except Exception as exc:
        log.warning("No se pudo adjuntar el CV: %s", exc)


def _modal_visible(page, selectors: Selectors) -> bool:
    return selectors.find_visible(page, "offer", "modal", timeout_ms=500) is not None


def _modal_error(page, selectors: Selectors) -> str:
    for selector in selectors.get("offer", "error"):
        try:
            locator = page.locator(selector).first
            if locator.count() > 0 and locator.is_visible():
                text = locator.inner_text(timeout=1000).strip()
                if text:
                    return text[:400]
        except Exception:
            continue
    return ""


def _verify_after_submit(page, offer: Offer, selectors: Selectors) -> tuple[bool, str]:
    """Recarga la oferta y comprueba que la inscripción quedó registrada."""
    try:
        page.goto(offer.url, wait_until="domcontentloaded", timeout=60000)
        dismiss_overlays(page, selectors)
        _wait_offer_detail(page, selectors, timeout_ms=15000)
        if is_already_applied(page, selectors):
            return True, ""
        error = _modal_error(page, selectors)
        return False, error or "El portal no muestra la inscripción como realizada."
    except Exception as exc:
        return False, f"No se pudo verificar la inscripción: {exc}"


def capture_screenshot(page, config: dict[str, Any], name: str) -> str:
    if not config.get("diagnostico", {}).get("capturas", True):
        return ""
    try:
        directory = diagnostics_dir()
        directory.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", name)[:80] or "captura"
        path = directory / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{safe}.png"
        page.screenshot(path=str(path), full_page=True)
        return str(path)
    except Exception as exc:
        log.debug("No se pudo guardar la captura: %s", exc)
        return ""


def apply_to_offer(
    page,
    offer: Offer,
    config: dict[str, Any],
    selectors: Selectors,
    *,
    dry_run: bool = False,
) -> ApplicationResult:
    """Intenta inscribirse en una oferta y devuelve el resultado real."""
    title = offer.title
    company = ""
    try:
        title = open_offer(page, offer, selectors)
        company = get_company(page, selectors)

        if is_already_applied(page, selectors):
            log.info("Ya inscrito en: %s", title)
            return ApplicationResult(
                offer_id=offer.offer_id,
                title=title,
                company=company,
                url=offer.url,
                status="already_applied",
                note="La oferta ya figuraba como inscrita.",
            )

        inscribe = selectors.find_visible(page, "offer", "inscribe", timeout_ms=3000)
        if inscribe is None:
            note = "La oferta no tiene botón de inscripción (puede ser externa o estar cerrada)."
            log.info("%s | %s", title, note)
            return ApplicationResult(
                offer_id=offer.offer_id,
                title=title,
                company=company,
                url=offer.url,
                status="external",
                note=note,
            )

        log.info("Inscribiéndose en: %s%s", title, " (simulación)" if dry_run else "")
        _click(inscribe)
        if selectors.find_visible(page, "offer", "modal", timeout_ms=12000) is None:
            raise PortalError("No apareció el modal de inscripción.")

        _fill_questionnaire(page, config, selectors)
        _select_profile(page, config, selectors)
        _fill_cover_letter(page, config)
        _upload_cv(page, config)

        if dry_run:
            capture_screenshot(page, config, f"simulacion-{offer.offer_id}")
            cancel = selectors.find_visible(page, "offer", "cancel", timeout_ms=3000)
            if cancel is not None:
                _click(cancel)
            return ApplicationResult(
                offer_id=offer.offer_id,
                title=title,
                company=company,
                url=offer.url,
                status="simulated",
                note="Formulario completado sin enviar (modo simulación).",
            )

        accept = selectors.find_visible(page, "offer", "accept", timeout_ms=8000)
        if accept is None:
            raise PortalError("No se encontró el botón Aceptar del formulario.")
        _click(accept)

        # Esperar la confirmación visible antes de recargar.
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if is_already_applied(page, selectors):
                break
            error = _modal_error(page, selectors)
            if error:
                capture_screenshot(page, config, f"error-{offer.offer_id}")
                return ApplicationResult(
                    offer_id=offer.offer_id,
                    title=title,
                    company=company,
                    url=offer.url,
                    status="failed",
                    note=error,
                )
            time.sleep(0.75)

        ok, note = _verify_after_submit(page, offer, selectors)
        if ok:
            log.info("✓ Candidatura confirmada: %s", title)
            return ApplicationResult(
                offer_id=offer.offer_id,
                title=title,
                company=company,
                url=offer.url,
                status="applied",
                note="Inscripción verificada en la oferta.",
            )

        capture_screenshot(page, config, f"sin-confirmar-{offer.offer_id}")
        return ApplicationResult(
            offer_id=offer.offer_id,
            title=title,
            company=company,
            url=offer.url,
            status="failed",
            note=note or "No se pudo confirmar la inscripción.",
        )

    except QuestionnaireRequired as exc:
        log.warning("Oferta omitida por cuestionario: %s | %s", title, exc)
        return ApplicationResult(
            offer_id=offer.offer_id,
            title=title,
            company=company,
            url=offer.url,
            status="skipped",
            note=str(exc),
        )
    except OfferUnavailable as exc:
        log.info("Oferta no disponible: %s | %s", title, exc)
        return ApplicationResult(
            offer_id=offer.offer_id,
            title=title,
            company=company,
            url=offer.url,
            status="external",
            note=str(exc),
        )
    except Exception as exc:
        log.warning("Error procesando %s: %s", title or offer.offer_id, exc)
        capture_screenshot(page, config, f"error-{offer.offer_id}")
        return ApplicationResult(
            offer_id=offer.offer_id,
            title=title,
            company=company,
            url=offer.url,
            status="failed",
            note=str(exc)[:400],
        )

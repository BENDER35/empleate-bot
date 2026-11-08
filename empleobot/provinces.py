"""Provincias españolas y su código INE usado por el buscador de Empléate."""

from __future__ import annotations

import unicodedata

PROVINCES: dict[str, str] = {
    "A Coruña": "15",
    "Álava": "01",
    "Albacete": "02",
    "Alicante": "03",
    "Almería": "04",
    "Asturias": "33",
    "Ávila": "05",
    "Badajoz": "06",
    "Baleares": "07",
    "Barcelona": "08",
    "Burgos": "09",
    "Cáceres": "10",
    "Cádiz": "11",
    "Cantabria": "39",
    "Castellón": "12",
    "Ceuta": "51",
    "Ciudad Real": "13",
    "Córdoba": "14",
    "Cuenca": "16",
    "Girona": "17",
    "Granada": "18",
    "Guadalajara": "19",
    "Guipúzcoa": "20",
    "Huelva": "21",
    "Huesca": "22",
    "Jaén": "23",
    "La Rioja": "26",
    "Las Palmas": "35",
    "León": "24",
    "Lleida": "25",
    "Lugo": "27",
    "Madrid": "28",
    "Málaga": "29",
    "Melilla": "52",
    "Murcia": "30",
    "Navarra": "31",
    "Ourense": "32",
    "Palencia": "34",
    "Pontevedra": "36",
    "Salamanca": "37",
    "Santa Cruz de Tenerife": "38",
    "Segovia": "40",
    "Sevilla": "41",
    "Soria": "42",
    "Tarragona": "43",
    "Teruel": "44",
    "Toledo": "45",
    "Valencia": "46",
    "Valladolid": "47",
    "Vizcaya": "48",
    "Zamora": "49",
    "Zaragoza": "50",
}

_ALIASES = {
    "alava": "Álava",
    "araba": "Álava",
    "asturias": "Asturias",
    "principado de asturias": "Asturias",
    "baleares": "Baleares",
    "illes balears": "Baleares",
    "islas baleares": "Baleares",
    "castellon": "Castellón",
    "castello": "Castellón",
    "coruna": "A Coruña",
    "la coruna": "A Coruña",
    "a coruna": "A Coruña",
    "girona": "Girona",
    "gerona": "Girona",
    "guipuzcoa": "Guipúzcoa",
    "gipuzkoa": "Guipúzcoa",
    "lleida": "Lleida",
    "lerida": "Lleida",
    "ourense": "Ourense",
    "orense": "Ourense",
    "rioja": "La Rioja",
    "la rioja": "La Rioja",
    "santa cruz de tenerife": "Santa Cruz de Tenerife",
    "tenerife": "Santa Cruz de Tenerife",
    "vizcaya": "Vizcaya",
    "bizkaia": "Vizcaya",
    "madrid": "Madrid",
    "malaga": "Málaga",
    "cadiz": "Cádiz",
    "cordoba": "Córdoba",
    "jaen": "Jaén",
    "leon": "León",
    "avila": "Ávila",
    "almeria": "Almería",
}


def _normalize(value: str) -> str:
    text = unicodedata.normalize("NFD", value.strip().lower())
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn")


def province_code(name: str | None) -> str:
    """Devuelve el código INE de una provincia o una cadena vacía."""
    if not name:
        return ""
    raw = name.strip()
    if raw.isdigit():
        return raw.zfill(2)
    normalized = _normalize(raw)
    for province, code in PROVINCES.items():
        if _normalize(province) == normalized:
            return code
    alias = _ALIASES.get(normalized)
    if alias:
        return PROVINCES[alias]
    return ""


def province_name(code: str | None) -> str:
    if not code:
        return ""
    code = code.zfill(2)
    for province, value in PROVINCES.items():
        if value == code:
            return province
    return ""

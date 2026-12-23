"""Lectura pura de lo que responden las fuentes (E6, M-01, M-02 y M-04), sin red.

- Fechas: `Last-Modified` (RFC 9110), Banxico (`dd/mm/aaaa`), `LASTUPDATE` del INEGI
  (`dd/mm/aaaa hh:mm:ss a. m.`, hora del centro de México) y periodos del INEGI (`2025`, `2025/03`).
- **Sobre de API** (`veta-api-1`): lo que baja M-02 se guarda en bronce tal como llegó, cada respuesta
  completa dentro de un sobre que dice dónde están los registros. El filtro RT-13 lee los nombres de campo
  de esos registros, como lee el encabezado de un CSV.
- **Enlaces de una página** (M-04): los `href` y las rutas entre comillas que trae la página (la CNBV lista
  sus archivos en un arreglo de JavaScript), resueltos contra la página; se elige el que cumple el patrón y,
  si el patrón tiene un grupo, el de valor mayor (por ejemplo, `202603`). No se ejecuta JavaScript.
"""

import re
from calendar import monthrange
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote, urljoin

FORMATO_SOBRE = "veta-api-1"
# El centro de México no tiene horario de verano desde 2022.
HORA_CENTRO = timezone(timedelta(hours=-6))

_LASTUPDATE = re.compile(
    r"(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2}):(\d{2})\s*([ap])\.?\s*m\.?", re.IGNORECASE
)
_PERIODO = re.compile(r"(\d{4})(?:/(\d{1,2}))?")
_RUTA_ENTRE_COMILLAS = re.compile(r"""["']((?:https?://|/)[^"'\s<>]+)["']""")


def fecha_http(texto: str | None) -> datetime | None:
    if not texto:
        return None
    try:
        fecha = parsedate_to_datetime(texto)
    except (TypeError, ValueError):
        return None
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)


def fecha_banxico(texto: str | None) -> date | None:
    try:
        dia, mes, anio = (int(p) for p in str(texto).split("/"))
        return date(anio, mes, dia)
    except ValueError:
        return None


def fecha_lastupdate(texto: str | None) -> datetime | None:
    coincide = _LASTUPDATE.search(texto or "")
    if not coincide:
        return None
    dia, mes, anio, hora, minuto, segundo = (int(g) for g in coincide.groups()[:6])
    hora = hora % 12 + (12 if coincide.group(7).lower() == "p" else 0)
    try:
        return datetime(anio, mes, dia, hora, minuto, segundo, tzinfo=HORA_CENTRO)
    except ValueError:
        return None


def corte_de_periodo(periodo: str | None) -> date | None:
    """Último día del periodo: `2025` → 31 dic 2025; `2025/03` → 31 mar 2025."""
    coincide = _PERIODO.fullmatch((periodo or "").strip())
    if not coincide:
        return None
    anio = int(coincide.group(1))
    if coincide.group(2) is None:
        return date(anio, 12, 31)
    mes = int(coincide.group(2))
    if not 1 <= mes <= 12:
        return None
    return date(anio, mes, monthrange(anio, mes)[1])


def sobre(api: str, consultas: Sequence[tuple[str, Any]], rutas_registros: Sequence[str]) -> dict[str, Any]:
    """Arma el sobre que va a bronce: cada consulta con su URL (ya sin secretos) y su respuesta intacta."""
    return {
        "formato": FORMATO_SOBRE,
        "api": api,
        "rutas_registros": list(rutas_registros),
        "consultas": [{"url": url, "respuesta": respuesta} for url, respuesta in consultas],
    }


def _recorrer(valor: Any, partes: Sequence[str]) -> Iterable[Any]:
    if isinstance(valor, list):
        for elemento in valor:
            yield from _recorrer(elemento, partes)
        return
    if not partes:
        yield valor
        return
    if isinstance(valor, Mapping) and partes[0] in valor:
        yield from _recorrer(valor[partes[0]], partes[1:])


def registros(respuesta: Any, ruta: str) -> list[Mapping[str, Any]]:
    """Objetos que hay en la ruta (`bmx.series.datos`); las listas del camino se recorren solas."""
    return [r for r in _recorrer(respuesta, [p for p in ruta.split(".") if p]) if isinstance(r, Mapping)]


def columnas_de_sobre(contenido: Any) -> dict[str, list[str]]:
    """Nombres de campo por ruta de registros (solo los de valor simple), en orden de aparición.

    Lanza ValueError si no es un sobre `veta-api-1` o si ninguna ruta trae registros.
    """
    if not isinstance(contenido, Mapping) or contenido.get("formato") != FORMATO_SOBRE:
        raise ValueError("El JSON no es un sobre de API de VETA (veta-api-1)")
    tablas: dict[str, list[str]] = {}
    for ruta in contenido.get("rutas_registros") or ():
        vistos: dict[str, None] = {}
        for consulta in contenido.get("consultas") or ():
            for registro in registros(consulta.get("respuesta"), str(ruta)):
                for llave, valor in registro.items():
                    if not isinstance(valor, Mapping | list):
                        vistos.setdefault(str(llave))
        if vistos:
            tablas[str(ruta)] = list(vistos)
    if not tablas:
        raise ValueError("El sobre no trae registros en ninguna de sus rutas")
    return tablas


class _Enlaces(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.href: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            self.href.extend(v for k, v in attrs if k.lower() == "href" and v)


def enlaces(html: str, base: str) -> list[str]:
    """Primero los `href`, luego las rutas entre comillas del resto de la página; sin repetir."""
    lector = _Enlaces()
    lector.feed(html)
    crudos = [h.strip() for h in lector.href] + _RUTA_ENTRE_COMILLAS.findall(html)
    return list(dict.fromkeys(urljoin(base, h) for h in crudos if h))


def elegir_enlace(candidatos: Iterable[str], patron: str, elegir: str = "mayor") -> str | None:
    """El enlace que cumple el patrón. Con un grupo y `mayor`, el de grupo mayor (números como números)."""
    compilado = re.compile(patron)
    hallados: list[tuple[str, str]] = []
    for url in dict.fromkeys(candidatos):
        coincide = compilado.search(unquote(url))
        if coincide:
            hallados.append((url, coincide.group(1) if compilado.groups else ""))
    if not hallados:
        return None
    if elegir == "primero":
        return hallados[0][0]
    if elegir == "ultimo" or not compilado.groups:
        return hallados[-1][0]

    def llave(par: tuple[str, str]) -> tuple[int, int | str]:
        return (0, int(par[1])) if par[1].isdigit() else (1, par[1])

    return max(hallados, key=llave)[0]

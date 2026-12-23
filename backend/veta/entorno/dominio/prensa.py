"""Reglas puras de la prensa (IC-09), portadas del prototipo sin cambiar su comportamiento.

- `comun/gnews.py`: búsqueda RSS de Google News por tramo (`after:`/`before:`), título sin « - Medio»,
  fecha en UTC y resolución del enlace del agregador con el mismo mecanismo que la página de Google News (no
  documentado: puede dejar de funcionar; si falla, la nota queda `sin_url` y va a la cola de lectura manual).
- `comun/wp.py`: API pública de WordPress (`/wp-json/wp/v2/posts`) con el término entre comillas, paginada.
- `comun/util.py` y `1_prensa/p2_textos.py`: bloqueo (401, 403, 429, 503 o verificación humana en el HTML;
  nunca se evade) y texto corto (menos de `min_palabras_texto`).
- `1_prensa/p1_recolectar.py`: tramos de `dias_tramo` días; con 95 resultados o más, el tramo está saturado.

Sin red: el adaptador trae los bytes.
"""

import email.utils
import html
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

GN_RSS = "https://news.google.com/rss/search?q={q}&hl=es-419&gl=MX&ceid=MX:es-419"
GN_ARTICULO = "https://news.google.com/rss/articles/{art}"
GN_BATCH = "https://news.google.com/_/DotsSplashUi/data/batchexecute"
GN_CONTENIDO_BATCH = "application/x-www-form-urlencoded;charset=UTF-8"
CODIGOS_BLOQUEO = frozenset({401, 403, 429, 503})
TRAMO_SATURADO = 95
WP_POR_PAGINA = 50


@dataclass(frozen=True)
class PiezaEncontrada:
    """Una nota que devolvió una búsqueda. WordPress trae el cuerpo (`html`); Google News, solo el enlace."""

    mecanismo: str
    titulo: str
    medio: str
    fecha_publicacion: datetime | None
    url: str = ""
    enlace_agregador: str = ""
    html: str | None = None


@dataclass(frozen=True)
class Descarga:
    """Lo que respondió el sitio del medio. `robots_permitido` solo informa (decisión del 6 nov, E6)."""

    codigo: int
    url: str
    cuerpo: bytes
    robots_permitido: bool | None


class PrensaBloqueada(Exception):
    """El sitio niega el acceso o pide verificación humana. No se evade: la nota va a la cola manual."""


def tramos(desde: date, hasta: date, dias: int) -> list[tuple[date, date]]:
    """Tramos [a, b) de `dias` días que cubren [desde, hasta); el último puede ser más corto."""
    salida: list[tuple[date, date]] = []
    a = desde
    while a < hasta:
        b = min(a + timedelta(days=dias), hasta)
        salida.append((a, b))
        a = b
    return salida


def url_busqueda_gn(consulta: str, desde: date, hasta: date) -> str:
    q = f"{consulta} after:{desde.isoformat()} before:{hasta.isoformat()}"
    return GN_RSS.format(q=urllib.parse.quote(q))


def _fecha_rss(texto: str | None) -> datetime | None:
    try:
        return email.utils.parsedate_to_datetime(texto or "").astimezone(UTC)
    except (TypeError, ValueError):
        return None


def leer_rss_gn(cuerpo: bytes) -> list[PiezaEncontrada]:
    raiz = ET.fromstring(cuerpo)  # noqa: S314
    piezas = []
    for item in raiz.iter("item"):
        fuente = item.find("source")
        medio = (fuente.text or "").strip() if fuente is not None else ""
        titulo = (item.findtext("title") or "").strip()
        if medio and titulo.endswith(" - " + medio):
            titulo = titulo[: -len(medio) - 3]
        piezas.append(
            PiezaEncontrada(
                mecanismo="google_news",
                titulo=titulo,
                medio=medio,
                fecha_publicacion=_fecha_rss(item.findtext("pubDate")),
                enlace_agregador=(item.findtext("link") or "").strip(),
            )
        )
    return piezas


def id_articulo_gn(enlace: str) -> str:
    return urllib.parse.urlparse(enlace).path.rstrip("/").split("/")[-1]


def peticion_resolver_gn(pagina: str, articulo: str) -> bytes | None:
    """Cuerpo del POST que pide la URL del medio, armado con las firmas de la página del artículo.
    `None` si la página no las trae (Google cambió el mecanismo)."""
    firma = re.search(r'data-n-a-sg="([^"]+)"', pagina)
    marca = re.search(r'data-n-a-ts="([^"]+)"', pagina)
    if not (firma and marca):
        return None
    req = [
        "Fbv4je",
        f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
        f'"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{articulo}",{marca.group(1)},"{firma.group(1)}"]',
    ]
    return ("f.req=" + urllib.parse.quote(json.dumps([[req]]))).encode()


def leer_resolucion_gn(cuerpo: bytes) -> str:
    """URL del medio en la respuesta de `batchexecute`; cadena vacía si no viene."""
    try:
        datos = json.loads(cuerpo.decode("utf-8").split("\n\n")[1])[:-2]
        url = json.loads(datos[0][2])[1]
    except (IndexError, KeyError, TypeError, ValueError, UnicodeDecodeError):
        return ""
    return url if isinstance(url, str) else ""


def url_busqueda_wp(
    sitio: str, termino: str, desde: date, hasta: date, pagina: int, por_pagina: int = WP_POR_PAGINA
) -> str:
    params = {
        "search": f'"{termino}"',
        "after": f"{desde.isoformat()}T00:00:00",
        "before": f"{hasta.isoformat()}T00:00:00",
        "per_page": por_pagina,
        "page": pagina,
        "orderby": "date",
        "order": "asc",
        "_fields": "id,date,link,title,content",
    }
    return f"https://{sitio}/wp-json/wp/v2/posts?" + urllib.parse.urlencode(params)


def total_paginas_wp(encabezado: str | None) -> int:
    try:
        return max(1, int(encabezado or 1))
    except ValueError:
        return 1


def leer_wp(cuerpo: bytes, medio: str) -> list[PiezaEncontrada]:
    """Entradas de la API de WordPress. La fecha de WordPress no trae zona: se guarda como la publica el sitio
    (hora local del medio), igual que el prototipo."""
    piezas = []
    for entrada in json.loads(cuerpo.decode("utf-8-sig")):
        try:
            fecha: datetime | None = datetime.fromisoformat(entrada["date"])
        except (KeyError, TypeError, ValueError):
            fecha = None
        piezas.append(
            PiezaEncontrada(
                mecanismo="wordpress",
                titulo=html.unescape(entrada["title"]["rendered"]),
                medio=medio,
                fecha_publicacion=fecha,
                url=entrada["link"],
                html=entrada["content"]["rendered"],
            )
        )
    return piezas


def parece_bloqueo(cuerpo: bytes) -> bool:
    """Verificación humana de Cloudflare en el HTML (el prototipo la trata como bloqueo)."""
    return b"Just a moment" in cuerpo[:5000] or b"cf-chl" in cuerpo[:20000]


def es_bloqueo(codigo: int, cuerpo: bytes) -> bool:
    return codigo in CODIGOS_BLOQUEO or parece_bloqueo(cuerpo)


def estado_por_palabras(palabras: int, minimo: int) -> str:
    """`ok` o `texto_corto` (muro de pago o nota que solo trae video: va a la cola de lectura manual)."""
    return "ok" if palabras >= minimo else "texto_corto"

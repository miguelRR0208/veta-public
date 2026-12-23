"""Liga al original de una cita (E9, sesión 4; decisión del 11 nov para el reporte semanal). Código puro.

- **Video de YouTube** con localizador `hh:mm:ss`: la liga lleva `t=<segundos>` y abre en ese minuto.
- **Prensa** con localizador `§n`: la liga lleva un fragmento de texto (`#:~:text=`) con el inicio del
  párrafo citado, para que el navegador lo resalte. Se usa el texto del párrafo (no la afirmación, que puede
  ser paráfrasis).
- Lo demás: la liga tal cual. Nunca una liga a VETA local (el reporte sale del equipo).
"""

import re
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from veta.entorno.dominio.video import segundos

_MINUTO = re.compile(r"^\d{2}:\d{2}:\d{2}$")
_YOUTUBE = ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be")
PALABRAS_FRAGMENTO = 8


def _fragmento(parrafo: str) -> str:
    palabras = " ".join(parrafo.split()).split(" ")[:PALABRAS_FRAGMENTO]
    # En la directiva de fragmento el guion es separador: va codificado (`quote` no lo codifica).
    return quote(" ".join(palabras), safe="").replace("-", "%2D")


def enlace_original(url: str, localizador: str, parrafo: str | None = None) -> str:
    if not url:
        return ""
    partes = urlsplit(url)
    if _MINUTO.match(localizador) and partes.netloc.lower() in _YOUTUBE:
        consulta = [(k, v) for k, v in parse_qsl(partes.query) if k != "t"]
        consulta.append(("t", str(segundos(localizador))))
        return urlunsplit(partes._replace(query=urlencode(consulta), fragment=""))
    if localizador.startswith("§") and parrafo and parrafo.strip():
        return urlunsplit(partes._replace(fragment=f":~:text={_fragmento(parrafo)}"))
    return url

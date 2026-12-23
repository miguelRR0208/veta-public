"""Reglas de la salida a la red (E6, RT-06, R1, R9): qué se puede consultar y cómo se identifica VETA.

Cálculo puro, sin red:

- **Esquema:** solo HTTPS. HTTP solo hacia el propio equipo (servidor local de las pruebas) y solo si la
  configuración lo permite.
- **Dominios bloqueados** (IEEZ, DERFE): nunca se consultan solos. Cuenta el dominio y sus subdominios.
- **robots.txt** según RFC 9309: si responde 2xx se obedecen sus reglas; si no existe (4xx) todo se
  permite; si el servidor falla (5xx) o no responde, se asume que todo está prohibido.
- **Secretos fuera de los textos:** un token que viaja en la URL (INEGI) se reemplaza por `***` antes de
  escribir la URL en un error, una ficha o una respuesta grabada.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

HOSTS_LOCALES = frozenset({"127.0.0.1", "localhost", "::1"})
OCULTO = "***"


def host_de(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def normalizar_dominio(dominio: str) -> str:
    return dominio.strip().lower().rstrip(".").removeprefix("www.")


def dominio_bloqueado(url: str, bloqueados: Iterable[str]) -> str | None:
    """El dominio bloqueado que corresponde a la URL (el mismo o uno de sus subdominios), o `None`."""
    host = host_de(url)
    for dominio in bloqueados:
        d = normalizar_dominio(dominio)
        if d and (host == d or host.endswith("." + d)):
            return d
    return None


def esquema_permitido(url: str, *, permitir_local: bool = False) -> bool:
    partes = urlsplit(url)
    if partes.scheme == "https":
        return bool(partes.hostname)
    return partes.scheme == "http" and permitir_local and host_de(url) in HOSTS_LOCALES


def a_uri(url: str) -> str:
    """Codifica lo que no es ASCII (`/Inclusión/…` → `/Inclusi%C3%B3n/…`) sin tocar lo ya codificado."""
    p = urlsplit(url)
    seguros = "/%:@!$&'()*+,;=-._~"
    return urlunsplit(
        (
            p.scheme,
            p.netloc.encode("idna").decode("ascii") if not p.netloc.isascii() else p.netloc,
            quote(p.path, safe=seguros),
            quote(p.query, safe=seguros + "?"),
            quote(p.fragment, safe=seguros),
        )
    )


def url_robots(url: str) -> str:
    partes = urlsplit(url)
    return f"{partes.scheme}://{partes.netloc}/robots.txt"


@dataclass(frozen=True)
class Robots:
    """Lo que dijo el robots.txt de un sitio. `texto=None` con `todo_prohibido=False` = no existe."""

    texto: str | None
    todo_prohibido: bool = False


def interpretar_robots(codigo: int | None, texto: str | None) -> Robots:
    """RFC 9309, sección 2.3.1: 2xx se lee; 4xx = sin restricciones; 5xx o sin respuesta = prohibido."""
    if codigo is None or codigo >= 500:
        return Robots(None, todo_prohibido=True)
    if 200 <= codigo < 300:
        return Robots(texto or "")
    return Robots(None)


def _lector(texto: str) -> RobotFileParser:
    lector = RobotFileParser()
    lector.parse(texto.splitlines())
    lector.modified()  # sin esto, RobotFileParser responde «no» a todo (no sabe que ya leyó)
    return lector


def robots_permite(robots: Robots, agente: str, url: str) -> bool:
    if robots.todo_prohibido:
        return False
    if robots.texto is None:
        return True
    return _lector(robots.texto).can_fetch(agente, url)


def retraso_robots(robots: Robots, agente: str) -> float | None:
    """`Crawl-delay` que el sitio pide a este agente (segundos), si lo pide."""
    if robots.texto is None:
        return None
    retraso = _lector(robots.texto).crawl_delay(agente)
    return float(retraso) if retraso is not None else None


def ocultar_secretos(texto: str, secretos: Iterable[str]) -> str:
    for secreto in secretos:
        if secreto:
            texto = texto.replace(secreto, OCULTO)
    return texto

"""Salida a la red y originales de bronce para otros módulos (E10, sesión 3; patrón de ADR-039).

La recolección del discurso (`entorno`) usa el cliente HTTP común de E6 (certificados verificados, dominios
bloqueados, espera entre peticiones; `robots.txt` solo avisa) y el almacén de bronce por huella, sin importar
los adaptadores de `ingesta`. `IngestaConfig.ready()` conecta las implementaciones.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol

from veta.ingesta.puertos.bronce import ArchivoGuardado
from veta.ingesta.puertos.revision import ErrorRevision as ErrorRed
from veta.ingesta.puertos.revision import RevisionEnPausa as AccesoDetenido

__all__ = [
    "AccesoDetenido",
    "ArchivoGuardado",
    "ClienteWeb",
    "CopiasPorTranscribir",
    "ErrorRed",
    "RespuestaWeb",
]


class RespuestaWeb(Protocol):
    @property
    def url(self) -> str: ...

    @property
    def codigo(self) -> int: ...

    @property
    def cuerpo(self) -> bytes | None: ...

    def encabezado(self, nombre: str) -> str | None: ...


class ClienteWeb(Protocol):
    """Lanza `ErrorRed` (red, servidor, certificado) o `AccesoDetenido` (dominio bloqueado o esquema no
    permitido); un 4xx o 5xx llega como respuesta con su código."""

    notas: list[str]

    def obtener(self, url: str, *, encabezados: Mapping[str, str] | None = None) -> RespuestaWeb: ...

    def enviar(
        self, url: str, datos: bytes, *, encabezados: Mapping[str, str] | None = None
    ) -> RespuestaWeb: ...

    def permitido_por_robots(self, url: str) -> bool: ...

    def exigir_permiso(self, url: str) -> None:
        """Esquema y dominios bloqueados (`AccesoDetenido`) antes de que otro programa salga a la red
        (E10: yt-dlp hace sus propias peticiones)."""
        ...


class RegistroCorridas(Protocol):
    def registrar(
        self,
        fuente: str,
        conjunto: str,
        nombre: str,
        contenido: bytes,
        *,
        obtenido_por: str,
        ficha: Mapping[str, object],
    ) -> int: ...

    def leer(self, ruta: str) -> bytes: ...

    def ultima(self, fuente: str, conjunto: str) -> tuple[int, dict[str, object]] | None: ...


class CopiasPorTranscribir(Protocol):
    """Copias temporales de audio o video propio (E10): viven en bronce solo hasta transcribirse, fallar o
    cancelarse, y no se guardan por huella (se borran)."""

    def guardar(self, nombre: str, contenido: bytes) -> str: ...

    def ruta_local(self, ruta: str) -> Path: ...

    def borrar(self, ruta: str) -> None: ...


FabricaCliente = Callable[[float | None], ClienteWeb]
GuardarOriginal = Callable[[str, bytes], ArchivoGuardado]

_fabrica: FabricaCliente | None = None
_guardar: GuardarOriginal | None = None
_corridas: RegistroCorridas | None = None
_copias: CopiasPorTranscribir | None = None


def configurar(
    fabrica: FabricaCliente | None,
    guardar: GuardarOriginal | None,
    corridas: RegistroCorridas | None = None,
    copias: CopiasPorTranscribir | None = None,
) -> None:
    global _fabrica, _guardar, _corridas, _copias
    _fabrica, _guardar, _corridas, _copias = fabrica, guardar, corridas, copias


def copias_por_transcribir() -> CopiasPorTranscribir:
    if _copias is None:
        raise RuntimeError("Las copias por transcribir no están configuradas (IngestaConfig.ready)")
    return _copias


def _registro() -> RegistroCorridas:
    if _corridas is None:
        raise RuntimeError("El registro de corridas no está configurado (IngestaConfig.ready)")
    return _corridas


def registrar_corrida(
    fuente: str,
    conjunto: str,
    nombre: str,
    contenido: bytes,
    *,
    obtenido_por: str,
    ficha: Mapping[str, object],
) -> int:
    """Registra una corrida propia de VETA (la recolección del discurso) como versión del conjunto, con su
    manifiesto en bronce (linaje, RT-02). Queda procesada: sus hechos los escribe el módulo que la corrió."""
    return _registro().registrar(fuente, conjunto, nombre, contenido, obtenido_por=obtenido_por, ficha=ficha)


def ultima_corrida(fuente: str, conjunto: str) -> tuple[int, dict[str, object]] | None:
    """(versión, ficha) de la corrida más reciente del conjunto, si hay."""
    return _registro().ultima(fuente, conjunto)


def leer_original(ruta: str) -> bytes:
    """Bytes de un original de bronce (la ruta que devolvió `guardar_original`)."""
    return _registro().leer(ruta)


def cliente_web(espera_minima_s: float | None = None) -> ClienteWeb:
    """Un cliente nuevo con los valores del sistema (la espera entre peticiones al mismo sitio se puede
    ajustar; nunca la verificación de certificados ni los dominios bloqueados)."""
    if _fabrica is None:
        raise RuntimeError("El cliente HTTP común no está configurado (IngestaConfig.ready)")
    return _fabrica(espera_minima_s)


def guardar_original(nombre: str, contenido: bytes) -> ArchivoGuardado:
    """Guarda un original en bronce por su huella SHA-256 (solo lectura; si ya existe, no se duplica)."""
    if _guardar is None:
        raise RuntimeError("El almacén de bronce no está configurado (IngestaConfig.ready)")
    return _guardar(nombre, contenido)

"""Puertos de las propuestas automáticas de números para la captura de encuestas (E8, sesión 6)."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from veta.entorno.dominio.propuestas_encuesta import (
    ActorConocido,
    FragmentoTexto,
    ResultadoConocido,
    TablaPdf,
)


@dataclass(frozen=True)
class EncuestaParaMedir:
    clave: str
    fragmentos: list[FragmentoTexto]  # la nota que la difundió
    resultados: list[ResultadoConocido]
    estudio_ruta: str | None


class FuentesPropuestas(Protocol):
    def actores(self) -> list[ActorConocido]: ...

    def fragmentos(self, doc_id: str) -> list[FragmentoTexto] | None:
        """Los fragmentos de la nota (texto representante, anonimizado); None si el documento no existe."""
        ...

    def para_medir(self) -> list[EncuestaParaMedir]:
        """Las encuestas vigentes con nota, sus resultados registrados y su estudio, si lo tienen."""
        ...


class LectorPdf(Protocol):
    def paginas(self, contenido: bytes) -> list[str]: ...

    def tablas(self, contenido: bytes) -> list[TablaPdf]: ...


class Ocr(Protocol):
    def disponible(self) -> bool: ...

    def paginas(self, contenido: bytes, numeros: Sequence[int]) -> dict[int, str]:
        """Texto leído por OCR de esas páginas del PDF (desde 1)."""
        ...

    def imagen(self, contenido: bytes) -> str: ...


@dataclass(frozen=True)
class PropuestaIA:
    actor: str | None
    metrica: str | None
    valor: Decimal
    referencia: str  # el fragmento («§12») del que el modelo dice que sale
    etiqueta: str = ""


class AsistenteIA(Protocol):
    """Un modelo que propone filas a partir del texto público de la nota (R7, RT-12). `modelo` es None cuando
    no hay ninguno conectado (fase 1, por omisión): entonces no se llama. Sirve para un modelo local, una API
    gratuita o un puente MCP; el adaptador decide cómo hablar con él."""

    modelo: str | None

    def proponer(
        self, fragmentos: Sequence[FragmentoTexto], actores: Sequence[str], metricas: Sequence[str]
    ) -> list[PropuestaIA]: ...

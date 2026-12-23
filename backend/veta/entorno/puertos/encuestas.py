"""Puerto de la captura de encuestas y de la bandeja de posibles encuestas (E8, sesión 4)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from veta.entorno.dominio.captura_encuestas import (
    Casa,
    CatalogosEncuesta,
    Deteccion,
    EntradaFicha,
    EntradaResultado,
)


@dataclass(frozen=True)
class EncuestaRegistrada:
    clave: str
    casa: str  # nombre como se guardó
    fecha: date | None  # la de la serie: fin del levantamiento o publicación de la nota
    origen: str  # veta (capturada aquí) o paquete
    vigente: bool


@dataclass(frozen=True)
class TextoPorRevisar:
    """Un texto de plata (nota recolectada o del paquete) que aún no pasó por el detector."""

    texto_id: int
    doc_id: str
    fecha: date | None
    texto: str  # titular y fragmentos (ya anonimizados, ADR-033)
    encuesta: str | None  # la encuesta que ya lo usa como su nota, si hay


@dataclass(frozen=True)
class PosibleNueva:
    texto_id: int
    deteccion: Deteccion
    encuesta: str | None  # ligada desde el inicio (la nota ya es de una encuesta registrada)


@dataclass(frozen=True)
class PosibleLeida:
    posible_id: int
    doc_id: str
    titulo: str
    fecha: date | None
    medio: str | None
    medio_propio: bool
    url: str
    terminos: tuple[str, ...]
    casas: tuple[str, ...]
    porcentajes: int
    estado: str  # pendiente, capturada, ya_registrada, descartada
    encuesta: str | None
    motivo_descarte: str
    revisado_en: datetime | None


@dataclass(frozen=True)
class Estudio:
    nombre: str
    ruta: str
    sha256: str
    paginas: int


class RepositorioEncuestas(Protocol):
    def casas(self) -> list[Casa]: ...

    def catalogos(self) -> CatalogosEncuesta: ...

    def encuestas(self) -> list[EncuestaRegistrada]: ...

    def fecha_documento(self, doc_id: str) -> date | None:
        """La fecha de la nota en `oro.documento`; None si no existe."""
        ...

    def resultados_previos(self, clave: str) -> dict[tuple[str, str, str], str]: ...

    def guardar(
        self,
        clave: str,
        ficha: EntradaFicha,
        resultados: Sequence[EntradaResultado],
        ids: Sequence[str],
        escenarios_nuevos: Mapping[str, str],
        version_id: int,
        usuario_id: int | None,
    ) -> None:
        """Crea o corrige una encuesta capturada en VETA. Lo que ya no viene queda `vigente = false`."""
        ...

    def retirar(self, clave: str, version_id: int, usuario_id: int | None) -> None: ...

    def anotar(
        self,
        clave: str,
        *,
        coincide_medio: str | None,
        registrada_ante: str | None,
        registro_evidencia: str | None,
        usuario_id: int | None,
    ) -> None: ...

    def adjuntar_estudio(self, clave: str, estudio: Estudio, usuario_id: int | None) -> None: ...

    def estudio(self, clave: str) -> Estudio | None: ...

    def por_revisar(self) -> list[TextoPorRevisar]: ...

    def guardar_posibles(self, nuevas: Sequence[PosibleNueva]) -> int: ...

    def posibles(self, estado: str | None) -> list[PosibleLeida]: ...

    def posible(self, posible_id: int) -> PosibleLeida | None: ...

    def resolver_posible(
        self, posible_id: int, estado: str, encuesta: str | None, motivo: str, usuario_id: int | None
    ) -> None: ...

    def posible_pendiente_de(self, doc_id: str) -> int | None: ...

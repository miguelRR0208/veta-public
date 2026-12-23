"""Puertos de lectura de la evidencia del discurso (ADR-012, ADR-014).

Lo que `hallazgos` y la API le piden a `entorno`.

Son tipos de lectura simples, sin Django. Una evidencia es cualquier hecho que sostiene un hallazgo; el visor
la abre hasta el documento, el párrafo o el minuto de donde sale, con el medio propio marcado (R8).
"""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

TIPOS_DE_ENTORNO = (
    "afirmacion",
    "propuesta",
    "cifra_citada",
    "encuesta",
    "encuesta_resultado",
    "trayectoria",
    # E10, sesión 2: una señal de demanda ciudadana se abre en el visor (no es evidencia de hallazgos).
    "senal_ciudadana",
    # 9 dic 2026: lo que se dice de un actor (contrato 1.3); evidencia de hallazgos del paquete.
    "percepcion",
)


@dataclass(frozen=True)
class Ubicacion:
    """Dónde está un id de negocio: su tipo de evidencia (D-48) y su llave en la tabla de hechos."""

    tipo: str
    referencia_id: int
    clave: str


@dataclass(frozen=True)
class ActorLeido:
    clave: str
    nombre: str
    tipo: str


@dataclass(frozen=True)
class DocumentoLeido:
    doc_id: str
    tipo: str
    titulo: str
    fecha: date
    fecha_dudosa: bool
    url: str
    formato: str
    medio: str
    medio_propio: bool
    texto_disponible: bool


@dataclass(frozen=True)
class FragmentoLeido:
    localizador: str
    texto: str
    dudoso: bool
    destacado: bool


@dataclass(frozen=True)
class EvidenciaLeida:
    tipo: str
    clave: str
    resumen: str
    vigente: bool
    fecha: date | None = None
    actor: ActorLeido | None = None
    # Campos propios del tipo, en el orden en que se muestran (nombre estable, valor en texto).
    datos: tuple[tuple[str, str | None], ...] = ()
    documento: DocumentoLeido | None = None
    localizador: str | None = None
    contexto: tuple[FragmentoLeido, ...] = ()
    relacionadas: tuple[tuple[str, str], ...] = ()
    fuente_url: str | None = None
    estado_verificacion: str | None = None


@dataclass(frozen=True)
class ActorConteo:
    actor: ActorLeido
    afirmaciones: int
    en_medio_propio: int
    documentos: int


@dataclass(frozen=True)
class TemaConteo:
    clave: str
    descripcion: str
    afirmaciones: int
    actores: tuple[ActorConteo, ...]


@dataclass(frozen=True)
class AfirmacionLeida:
    afirmacion_id: str
    actor: ActorLeido
    tema: str
    tipo: str
    forma: str
    texto: str
    localizador: str
    estado_verificacion: str
    documento: DocumentoLeido


@dataclass(frozen=True)
class DiscursoMunicipio:
    cvegeo: str
    afirmaciones: int
    documentos: int
    actores: int
    en_medio_propio: int
    primera_fecha: date | None
    ultima_fecha: date | None
    temas: tuple[TemaConteo, ...] = field(default_factory=tuple)
    recientes: tuple[AfirmacionLeida, ...] = field(default_factory=tuple)


class LectorEvidencia(Protocol):
    def ubicar(self, ids: Collection[str]) -> list[Ubicacion]:
        """Dónde está cada id (solo hechos vigentes); un id puede salir en más de una tabla."""
        ...

    def temas(self) -> dict[str, int]:
        """Clave → llave de los temas de discurso vigentes."""
        ...

    def evidencia(self, tipo: str, clave: str) -> EvidenciaLeida | None: ...

    def documento(self, doc_id: str) -> DocumentoLeido | None: ...


class LectorDiscurso(Protocol):
    def discurso_municipio(self, cvegeo: str, limite: int) -> DiscursoMunicipio: ...

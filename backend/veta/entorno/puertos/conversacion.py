"""Puerto de lectura de la conversación del Módulo 3 (E9, sesión 2): tipos simples, sin Django.

Todo se lee de lo que hay en la base en cada momento (captura de VETA más paquetes; decisión del 11 nov). Las
fechas son las de publicación del documento.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from veta.entorno.dominio.conversacion import Mencion
from veta.entorno.dominio.parametros import ParametrosRecoleccion


@dataclass(frozen=True)
class PropuestaLeida:
    clave: str
    actor: str
    tema: str
    concrecion: str
    descripcion: str
    afirmaciones: tuple[str, ...]
    municipios: tuple[str, ...]
    primera: date | None  # publicación de la primera afirmación ligada
    ultima: date | None


@dataclass(frozen=True)
class DetalleMencion:
    """Lo necesario para citar una afirmación: texto, forma, documento, medio, fecha y localizador."""

    clave: str
    actor: str
    tipo: str
    tema: str
    forma: str
    texto: str
    localizador: str
    estado_verificacion: str
    documento: str
    titulo: str
    medio: str
    medio_propio: bool
    url: str
    fecha: date
    # E9, sesión 4 (reporte semanal): liga al original (YouTube con t=, prensa con fragmento de texto) y los
    # nombres de los municipios de la afirmación.
    enlace: str = ""
    municipios: tuple[str, ...] = ()


@dataclass(frozen=True)
class TextoPrensa:
    documento: str
    fecha: date
    medio: str
    medio_propio: bool
    titulo: str
    url: str
    texto: str  # sin el titular, como lo compara la depuración


@dataclass(frozen=True)
class CatalogoConversacion:
    temas: dict[str, str]  # clave → descripción (vigentes)
    temas_con_ambito: frozenset[str]
    orden_concrecion: dict[str, int]


@dataclass(frozen=True)
class AnuncioLeido:
    anuncio_id: str
    actor: str
    anunciante: str
    pagado_por: str
    fecha_inicio: date
    fecha_fin: date | None
    gasto_minimo: Decimal | None
    gasto_maximo: Decimal | None
    moneda: str
    tema: str | None
    resumen: str
    url_biblioteca: str
    capturado_en: date
    plataformas: tuple[str, ...]


@dataclass(frozen=True)
class VisitaDeActor:
    evento_id: str
    fecha: date
    fecha_es_publicacion: bool  # la fecha es la de la nota, no la del evento (R11)
    tipo: str
    cvegeo: str | None
    localidad: str | None
    acompana: bool  # el actor aparece como acompañante
    doc_id: str
    titulo: str | None
    url: str | None
    medio: str | None
    medio_propio: bool


@dataclass(frozen=True)
class VisitasDeActor:
    """Visitas públicas de un actor. Las lee gira (dueño de `oro.evento`); se conectan desde fuera de los dos
    módulos (`config/conexiones.py`) porque gira y entorno son independientes (decisión del 11 nov)."""

    total: int
    municipios: tuple[tuple[str, int], ...]
    con_fecha_de_publicacion: int
    primera: date | None
    ultima: date | None
    visitas: tuple[VisitaDeActor, ...]


FuenteVisitas = Callable[[str, date | None, date | None], VisitasDeActor]


@dataclass(frozen=True)
class PercepcionLeida:
    """Una percepción vigente de un documento vigente (`lectura.percepcion`, contrato 1.3): qué se dice de
    un actor, partido o gobierno, con su tono y quién lo dice por categoría. El tono lo asigna quien extrae
    la nota (con su cita literal), no VETA. Sin notas ni URL (R5): la referencia es medio, título y fecha."""

    id: int
    sobre: str
    sobre_nombre: str
    sobre_tipo: str  # actor, partido o gobierno
    tono: str  # favorable, desfavorable, mixto
    quien: str  # ciudadania, organizacion, politico, columnista, medio, partido_propio
    tema: str
    tema_descripcion: str
    asunto: str
    cita: str
    cita_verificada: bool
    fecha: date
    documento_tipo: str
    documento_titulo: str
    medio: str
    medio_propio: bool
    cvegeo: str | None


class LectorConversacion(Protocol):
    def menciones(self, desde: date | None, hasta: date | None) -> list[Mencion]:
        """Afirmaciones vigentes publicadas en el periodo (extremos incluidos; None = sin límite)."""
        ...

    def detalle(self, claves: Sequence[str]) -> list[DetalleMencion]: ...

    def propuestas(self) -> list[PropuestaLeida]:
        """Propuestas consolidadas vigentes, con las afirmaciones que las sostienen."""
        ...

    def catalogo(self) -> CatalogoConversacion: ...

    def textos_prensa(self, desde: date | None, hasta: date | None) -> list[TextoPrensa]:
        """Todos los textos de prensa de plata publicados en el periodo, del paquete y de VETA."""
        ...

    def parametros_boletin(self) -> ParametrosRecoleccion: ...

    def anuncios(self, actor: str | None, desde: date | None, hasta: date | None) -> list[AnuncioLeido]:
        """Anuncios vigentes activos en algún día del periodo."""
        ...

    def marcas(self, campana_id: int) -> dict[tuple[str, str], str]:
        """(objeto_tipo, objeto_clave) → estado de la marca de revisión de la campaña."""
        ...

    def percepciones(
        self, desde: date | None, hasta: date | None, municipio: str | None = None
    ) -> list[PercepcionLeida]:
        """Percepciones vigentes publicadas en el periodo (extremos incluidos; None = sin límite) y, con
        `municipio`, solo las de ese municipio."""
        ...

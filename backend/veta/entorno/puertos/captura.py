"""Puertos de la captura por fragmento y la demanda ciudadana (E10, sesión 2).

Tipos de lectura simples, sin Django, y lo que los casos de uso necesitan guardar o leer. Ningún tipo lleva
nombres de personas del público (R5): los fragmentos ya vienen anonimizados y las marcas del detector son
posiciones.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol

from veta.entorno.dominio.captura import (
    AfirmacionEvaluada,
    EntradaAfirmacion,
    EntradaPercepcion,
    EntradaSenal,
    Marca,
    PercepcionEvaluada,
)
from veta.entorno.dominio.lotes import DocumentoParaLote

# ------------------------------------------------------------------------------------------------ lectura


@dataclass(frozen=True)
class Opcion:
    clave: str
    nombre: str
    grupo: str | None = None  # tipo de actor o ámbito del tema


@dataclass(frozen=True)
class OpcionesCaptura:
    """Lo que el formulario ofrece en listas cerradas (dominios y catálogos de `entorno`)."""

    temas: tuple[Opcion, ...]
    blancos: tuple[Opcion, ...]
    formas: tuple[Opcion, ...]
    tipos: tuple[Opcion, ...]
    concreciones: tuple[Opcion, ...]
    confianzas: tuple[Opcion, ...]
    tipos_senal: tuple[Opcion, ...]
    formulada_por: tuple[Opcion, ...]
    sectores: tuple[Opcion, ...] = ()  # E9 (RF-M3-10)
    # C-62: asuntos ya usados en demanda y percepción vigentes (clave = nombre = asunto; grupo = tema).
    asuntos: tuple[Opcion, ...] = ()
    tonos_percepcion: tuple[Opcion, ...] = ()
    quien_percepcion: tuple[Opcion, ...] = ()


@dataclass(frozen=True)
class LoteResumen:
    lote_id: str
    tipo: str
    estado: str
    palabras: int
    documentos: int
    pendientes: int
    afirmaciones: int
    senales: int
    creado_en: date


@dataclass(frozen=True)
class FragmentoCaptura:
    localizador: str
    texto: str
    dudoso: bool


@dataclass(frozen=True)
class AfirmacionCapturada:
    afirmacion_id: str
    actor: str
    localizador: str
    forma: str
    texto: str
    tema: str
    tipo: str
    concrecion: str
    estado_verificacion: str
    coincidencia: Decimal | None
    municipios: tuple[str, ...]
    blancos: tuple[str, ...]
    mencionados: tuple[str, ...]
    propuestos: tuple[tuple[str, str], ...]
    cifras: int = 0
    sectores: tuple[str, ...] = ()  # E9


@dataclass(frozen=True)
class SenalCapturada:
    senal_id: int
    tipo: str
    tema: str
    cvegeo: str
    formulada_por: str
    localizador: str | None
    asunto: str = ""


@dataclass(frozen=True)
class PercepcionCapturada:
    percepcion_id: int
    localizador: str | None
    cvegeo: str | None  # None = estatal
    sobre: str
    tono: str
    quien: str
    tema: str
    asunto: str
    cita: str
    cita_coincide: bool


@dataclass(frozen=True)
class DocumentoEnLote:
    doc_id: str
    orden: int
    estado: str
    solo_titular: bool
    tipo: str
    titulo: str
    fecha: date
    fecha_dudosa: bool
    url: str
    medio: str
    medio_propio: bool
    palabras: int
    fragmentos: tuple[FragmentoCaptura, ...]
    marcas: tuple[Marca, ...]
    afirmaciones: tuple[AfirmacionCapturada, ...] = field(default=())
    senales: tuple[SenalCapturada, ...] = field(default=())
    percepciones: tuple[PercepcionCapturada, ...] = field(default=())


@dataclass(frozen=True)
class LoteDetalle:
    resumen: LoteResumen
    documentos: tuple[DocumentoEnLote, ...]


@dataclass(frozen=True)
class CandidatoLote:
    """Un texto de plata que puede entrar a un lote (VETA-origen: viene de `bronce.documento_crudo`)."""

    documento_texto_id: int
    tipo_lote: str
    documento: DocumentoParaLote


@dataclass(frozen=True)
class SenalesMunicipio:
    """Demanda ciudadana agregada de un municipio (RF-M2-04). Es señal de quien publica, no encuesta."""

    cvegeo: str
    desde: date | None
    senales: int
    documentos: int
    en_medio_propio: int  # documentos de medio propio (R8)
    primera_fecha: date | None
    ultima_fecha: date | None
    temas: tuple["TemaDemanda", ...]
    meses: tuple[tuple[str, int, int], ...]  # (AAAA-MM, documentos, de medio propio)
    recientes: tuple["SenalReciente", ...]


@dataclass(frozen=True)
class TemaDemanda:
    clave: str
    descripcion: str
    ambito: str | None
    documentos: int
    en_medio_propio: int
    por_tipo: tuple[tuple[str, int], ...]  # (tipo de señal, documentos)


@dataclass(frozen=True)
class SenalReciente:
    senal_id: int
    tipo: str
    tema: str
    tema_descripcion: str
    formulada_por: str
    fecha: date
    doc_id: str
    titulo: str
    medio: str
    medio_propio: bool
    localizador: str | None


# ------------------------------------------------------------------------------------------------ puertos


class RepositorioCaptura(Protocol):
    def opciones(self) -> OpcionesCaptura: ...

    # --- lotes
    def candidatos(self) -> list[CandidatoLote]:
        """Textos de plata de VETA (con original en bronce) con su relevancia, representante y palabras."""
        ...

    def ya_leidos_con_texto(self) -> set[str]: ...

    def ya_en_lote(self) -> set[str]: ...

    def ids_de_lotes(self) -> list[str]: ...

    def crear_lote(
        self,
        lote_id: str,
        tipo: str,
        piezas: Sequence[tuple[int, int]],
        titulares: Sequence[int],
        usuario_id: int | None,
    ) -> tuple[bool, list[str]]:
        """Crea el lote con sus documentos (`documento_texto_id`, palabras) y sube cada uno a `oro.documento`
        (con la versión de su texto). Devuelve si lo creó (no, si ningún documento con texto pudo entrar) y
        los avisos (por ejemplo, una pieza sin medio no entra)."""
        ...

    def lotes(self) -> list[LoteResumen]: ...

    def lote(self, lote_id: str) -> LoteDetalle | None: ...

    def documento(self, lote_id: str, doc_id: str) -> DocumentoEnLote | None: ...

    def estado_de_lote(self, lote_id: str) -> str | None: ...

    # --- afirmaciones
    def ids_de_afirmaciones(self, lote_id: str) -> list[str]: ...

    def guardar_afirmacion(
        self,
        lote_id: str,
        doc_id: str,
        afirmacion_id: str,
        entrada: EntradaAfirmacion,
        evaluada: AfirmacionEvaluada,
        usuario_id: int | None,
    ) -> None: ...

    def afirmacion_de_lote(self, afirmacion_id: str) -> tuple[str, str, bool] | None:
        """(lote_id, doc_id, vigente) de una afirmación capturada en VETA; None si no existe o se
        importó."""
        ...

    def retirar_afirmacion(self, afirmacion_id: str) -> None: ...

    # --- señales
    def guardar_senales(
        self,
        lote_id: str,
        doc_id: str,
        entrada: EntradaSenal,
        municipios: Sequence[str],
        usuario_id: int | None,
    ) -> list[int]: ...

    def senal_de_lote(self, senal_id: int) -> tuple[str, str, bool] | None: ...

    def retirar_senal(self, senal_id: int) -> None: ...

    # --- percepciones
    def guardar_percepcion(
        self,
        lote_id: str,
        doc_id: str,
        entrada: EntradaPercepcion,
        evaluada: PercepcionEvaluada,
        usuario_id: int | None,
    ) -> int: ...

    def percepcion_de_lote(self, percepcion_id: int) -> tuple[str, str, bool] | None:
        """(lote_id, doc_id, vigente) de una percepción de un lote; None si no existe."""
        ...

    def retirar_percepcion(self, percepcion_id: int) -> None: ...

    # --- documentos y lote
    def marcar_documento(self, lote_id: str, doc_id: str, estado: str) -> None: ...

    def vigentes_en_documento(self, lote_id: str, doc_id: str) -> int:
        """Afirmaciones, señales y percepciones vigentes del documento en ese lote."""
        ...

    def guardar_fragmento(
        self,
        lote_id: str,
        doc_id: str,
        localizador: str,
        texto: str,
        marcas: Sequence[Marca],
        reemplazos: int,
    ) -> None:
        """Texto anonimizado nuevo de un fragmento y las marcas que quedan del documento."""
        ...

    def cambiar_estado_lote(self, lote_id: str, estado: str) -> None: ...


class LectorDemanda(Protocol):
    def demanda_municipio(self, cvegeo: str, desde: date | None, limite: int) -> SenalesMunicipio: ...


@dataclass(frozen=True)
class CampoPropuesto:
    """Lo que sugiere un asistente para un campo del formulario (R7: queda marcado y se revisa)."""

    campo: str
    valor: str
    modelo: str


class PropuestaDeCampos(Protocol):
    """Puerto para conectar después un modelo local (Ollama u otro) que sugiera campos de la captura. El
    adaptador de la fase 1 no propone nada; cuando se conecte uno, cada uso va a `operacion.uso_ia`
    (RT-12)."""

    def proponer(self, texto_fragmento: str, tipo_documento: str) -> list[CampoPropuesto]: ...

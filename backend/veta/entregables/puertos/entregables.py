"""Puertos de entregables (E5, sesión 3; ADR-007, ADR-014): lo que el exportador lee y con qué imprime.

Tipos simples, sin Django. Lo que se lee son tablas de otros módulos (lectura, oro y la campaña) por SQL,
como hace `gira` con el discurso: entregables no importa sus adaptadores (reglas de la arquitectura).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from veta.entregables.dominio.entregable import Cita, Fuente, HallazgoParaEntregable, Solicitud, Tabla


@dataclass(frozen=True)
class Ajustes:
    """Lo que el entregable toma de la configuración vigente de la campaña."""

    fecha_jornada: date | None = None
    dias_veda: int = 3
    pesos: Mapping[str, Decimal] = field(default_factory=dict)  # por componente del índice de prioridad
    version_parametros: int | None = None


@dataclass(frozen=True)
class CifraBasica:
    indicador: str  # nombre del indicador
    valor: Decimal | None
    unidad: str
    periodo: str
    version_id: int


@dataclass(frozen=True)
class MunicipioLeido:
    cvegeo: str
    nombre: str
    cabecera: str | None
    area_km2: Decimal | None
    localidades: int | None  # del ITER; vacío si no está cargado (nunca cero por omisión)
    poblacion: CifraBasica | None
    version_id: int | None  # la del marco geoestadístico del que sale la superficie


@dataclass(frozen=True)
class DestacadoLeido:
    indicador_clave: str
    indicador: str
    regla: str
    explicacion: str
    marcas: tuple[str, ...]
    version_id: int
    necesidad: bool  # el indicador es de necesidad para la campaña


@dataclass(frozen=True)
class CitableLeido:
    tema: str
    frase: str
    version_ids: tuple[int, ...]  # la del valor y la del periodo anterior, si lo hay
    fuente: str = ""  # E11: institución y conjunto del valor
    periodo: str = ""  # E11: periodo del valor


# --- resumen informativo (E11, sesión 3)


@dataclass(frozen=True)
class ActorDiscurso:
    nombre: str
    afirmaciones: int
    en_medio_propio: int


@dataclass(frozen=True)
class CitaDiscurso:
    actor: str
    texto: str
    forma: str
    tipo: str
    medio: str
    medio_propio: bool
    fecha: date  # de publicación del documento
    localizador: str
    enlace: str | None


@dataclass(frozen=True)
class DiscursoLeido:
    """Lo que se dice en el municipio: afirmaciones vigentes que lo nombran, de todo lo capturado."""

    afirmaciones: int
    documentos: int
    en_medio_propio: int
    primera: date | None
    ultima: date | None
    actores: tuple[ActorDiscurso, ...]  # de más a menos afirmaciones
    temas: tuple[tuple[str, int], ...]  # (tema, afirmaciones), de más a menos
    citas: tuple[CitaDiscurso, ...]  # las más recientes


@dataclass(frozen=True)
class DemandaTemaLeida:
    tema: str
    documentos: int
    en_medio_propio: int


@dataclass(frozen=True)
class DemandaMunicipioLeida:
    meses: int  # 0 = todo lo registrado
    desde: date | None
    hasta: date
    documentos: int
    en_medio_propio: int
    temas: tuple[DemandaTemaLeida, ...]  # de más a menos documentos


@dataclass(frozen=True)
class VisitaInformativa:
    fecha: date
    fecha_es_publicacion: bool
    tipo: str
    medio: str | None
    medio_propio: bool
    temas: tuple[str, ...]


@dataclass(frozen=True)
class VisitasLeidas:
    """Las visitas del candidato al municipio (encabeza o acompaña), de la más reciente a la más antigua."""

    actor: str | None
    visitas: tuple[VisitaInformativa, ...]


@dataclass(frozen=True)
class EvidenciaLeida:
    tipo: str
    clave: str
    referencia_id: int


@dataclass(frozen=True)
class HallazgoLeido(HallazgoParaEntregable):
    oracion: str
    tipo: str
    tipo_nombre: str
    tipo_orden: int
    caducidad: date
    marcas: tuple[str, ...]
    evidencia: tuple[EvidenciaLeida, ...]


@dataclass(frozen=True)
class CitaLeida:
    cita: Cita
    version_id: int | None = None  # la evidencia es un dato con versión de bronce
    medio: str | None = None  # la evidencia es un documento de un medio


@dataclass(frozen=True)
class ElectoralLeido:
    """La elección de referencia más reciente de la campaña en el municipio, con su segmento."""

    eleccion: str
    version_id: int
    ganador: str | None
    porcentaje_ganador: Decimal | None
    estimado: bool
    segmento: str | None
    porcentaje_campana: Decimal | None  # ponderado con las elecciones de referencia (E4)
    incompleto: bool


@dataclass(frozen=True)
class PrioridadLeida:
    cvegeo: str
    nombre: str
    segmento: str | None
    indice: Decimal | None
    componentes: Mapping[str, Decimal | None]
    cobertura: str | None
    estimado: bool
    incompleto: bool


@dataclass(frozen=True)
class EscenarioLeido:
    id: int
    nombre: str
    eleccion: str
    version_id: int
    partidos: tuple[str, ...]
    transferencias: Mapping[str, str]
    reparto: str
    supuestos: str


@dataclass(frozen=True)
class ResultadoLeido:
    nivel: str
    clave: str
    nombre: str
    gana: bool
    margen_votos: Decimal
    estimado: bool


@dataclass(frozen=True)
class FuerzaLeida:
    """Una candidatura de un actor (IEEZ, `importar_candidaturas`) con su resultado (E9, ficha de rival)."""

    eleccion: str  # cargo y año
    demarcacion: str  # nombre del municipio, «Distrito local n» o el estado
    nombre_candidatura: str
    partidos: tuple[str, ...]
    porcentaje: Decimal | None  # fracción de 0 a 1 de la votación de la demarcación
    primero: bool
    estimado: bool
    version_id: int


@dataclass(frozen=True)
class ExportacionLeida:
    id: int
    campana_id: int
    solicitud: Solicitud
    estado: str  # encolada · lista · fallida
    fuentes: tuple[str, ...]
    creado_en: datetime
    solicitado_por: int | None
    ruta: str | None = None
    sha256: str | None = None
    bytes: int | None = None
    terminado_en: datetime | None = None
    error: str | None = None


class LectorEntregables(Protocol):
    def campana(self, campana_id: int) -> str | None:
        """El nombre de la campaña; vacío si no existe o no es del contexto."""
        ...

    def municipio(self, cvegeo: str) -> MunicipioLeido | None: ...

    def destacados(self, campana_id: int, cvegeo: str) -> list[DestacadoLeido]: ...

    def citables(self, cvegeo: str) -> list[CitableLeido]:
        """Los datos citables vigentes y revisados del territorio."""
        ...

    def hallazgos(
        self, campana_id: int, *, cvegeo: str | None = None, ids: tuple[str, ...] | None = None
    ) -> list[HallazgoLeido]:
        """Con `ids`, esos (en cualquier estado, para decir cuál no se puede exportar). Sin `ids`, los
        revisados y vigentes, y con `cvegeo` solo los que tocan a ese municipio."""
        ...

    def hallazgos_de_actor(self, campana_id: int, actor: str) -> list[HallazgoLeido]:
        """Los revisados y vigentes que tocan a un actor (por su clave; E9, ficha de rival)."""
        ...

    def fuerza_electoral(self, actor: str) -> list[FuerzaLeida]:
        """Sus candidaturas cargadas con el porcentaje de quien lo postuló en esa demarcación."""
        ...

    def cita(self, evidencia: EvidenciaLeida) -> CitaLeida | None: ...

    def electoral(self, campana_id: int, cvegeo: str) -> ElectoralLeido | None: ...

    def prioridades(self, campana_id: int) -> list[PrioridadLeida]: ...

    def versiones_diagnostico(self, campana_id: int) -> list[int]:
        """Las versiones de los datos con que se calcularon segmentos y prioridad."""
        ...

    def escenario(self, campana_id: int, escenario_id: int) -> EscenarioLeido | None: ...

    def resultados_escenario(self, campana_id: int, escenario_id: int) -> list[ResultadoLeido]: ...

    def fuentes(self, version_ids: Iterable[int]) -> list[Fuente]: ...

    # E11, sesión 3: resumen informativo
    def temas_citables(self, cve_ent: str) -> list[str]:
        """Los temas con algún dato citable revisado en la entidad (estatal o de otro municipio): los que el
        municipio no tiene se dicen en una línea, sin poner el dato estatal."""
        ...

    def discurso(self, cvegeo: str) -> DiscursoLeido: ...

    def demanda(self, campana_id: int, cvegeo: str, hoy: date) -> DemandaMunicipioLeida:
        """La demanda del municipio en el periodo de la campaña (`meses_demanda`)."""
        ...

    def visitas(self, campana_id: int, cvegeo: str) -> VisitasLeidas: ...


class RepositorioExportaciones(Protocol):
    def crear(self, campana_id: int, solicitud: Solicitud, usuario_id: int | None) -> int: ...

    def leer(self, campana_id: int, exportacion_id: int) -> ExportacionLeida | None: ...

    def listar(self, campana_id: int, limite: int) -> list[ExportacionLeida]: ...

    def terminar(
        self,
        exportacion_id: int,
        *,
        ruta: str,
        sha256: str,
        bytes_: int,
        fuentes: tuple[str, ...],
        ahora: datetime,
        versiones: tuple[int, ...] = (),
    ) -> None: ...

    def fallar(self, exportacion_id: int, error: str, ahora: datetime) -> None: ...


class Impresor(Protocol):
    def imprimir(self, datos: Mapping[str, object], formato: str) -> bytes:
        """PDF carta o PNG vertical de la vista de impresión de la SPA con esos datos."""
        ...


class Tabulador(Protocol):
    def tabular(
        self, tabla: Tabla, *, formato: str, encabezado: tuple[str, ...], acerca: Mapping[str, str]
    ) -> bytes:
        """CSV o Excel: la marca y las fuentes arriba de la tabla; en Excel, también la hoja «Acerca de»."""
        ...


class Almacen(Protocol):
    def guardar(self, campana_id: int, nombre: str, contenido: bytes) -> str:
        """Escribe el archivo y devuelve su ruta."""
        ...

    def borrar(self, ruta: str) -> None: ...


class Cola(Protocol):
    def encolar(self, exportacion_id: int, campana_id: int, usuario_id: int | None) -> None:
        """Pide al trabajador que genere el archivo cuando se confirme la transacción."""
        ...

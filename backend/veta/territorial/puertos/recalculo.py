"""Puertos del recálculo por campaña (E4): segmentos, prioridad y escenarios en tablas de lectura con
seguridad por fila. Tipos simples y fracciones exactas; los adaptadores redondean al guardar."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from typing import Protocol

from veta.territorial.dominio.escenarios import ResultadoEscenario
from veta.territorial.dominio.prioridad import Afinidad, Componentes
from veta.territorial.dominio.segmentacion import ResultadoReferencia, Segmentacion


@dataclass(frozen=True)
class ResultadoTerritorial:
    nivel: str  # estado, municipio o seccion
    clave: str
    municipio: str | None
    resultado: ResultadoReferencia


@dataclass(frozen=True)
class ListasNominales:
    por_seccion: dict[str, int] = field(default_factory=dict)
    por_municipio: dict[str, int] = field(default_factory=dict)
    fecha_corte: date | None = None


@dataclass(frozen=True)
class IndicadorDeNecesidad:
    clave: str
    sentido: str
    ambito: str | None


@dataclass(frozen=True)
class CoberturaLeida:
    clasificacion: str
    ambitos_propuesta: frozenset[str]
    documentos_base: int
    minimo_documentos: int
    base_suficiente: bool
    periodo_inicio: date
    periodo_fin: date


@dataclass(frozen=True)
class FilaSegmento:
    nivel: str
    clave: str
    municipio: str | None
    lista_nominal: int | None
    segmentacion: Segmentacion


@dataclass(frozen=True)
class FilaPrioridad:
    cvegeo: str
    segmento: str | None
    componentes: Componentes
    necesidad_marcada: bool
    indice: Fraction | None
    afinidad: Afinidad | None
    cobertura: CoberturaLeida | None
    estimado: bool
    incompleto: bool
    quejas_documentos: int = 0


@dataclass(frozen=True)
class EscenarioGuardado:
    id: int
    nombre: str
    eleccion_id: int
    partidos: tuple[str, ...]
    transferencias: dict[str, Fraction]
    reparto: str
    supuestos: str


@dataclass(frozen=True)
class FilaEscenario:
    nivel: str
    clave: str
    resultado: ResultadoEscenario


class RepositorioLigas(Protocol):
    """Liga de `oro.partido` con su actor (ver `aplicacion/ligar_partidos.py`)."""

    def partidos_sin_liga(self) -> frozenset[str]: ...

    def actores_partido(self) -> dict[str, int]:
        """Clave → id de los actores de tipo `partido_coalicion`."""
        ...

    def ligar(self, ligas: Mapping[str, int]) -> None:
        """Pone el actor a cada sigla, solo si sigue sin actor."""
        ...


class RepositorioRecalculo(RepositorioLigas, Protocol):
    def partidos_por_actor(self) -> dict[int, frozenset[str]]: ...

    def claves_de_partidos(self) -> frozenset[str]: ...

    def referencias(self, campana_id: int) -> list[tuple[int, Fraction]]:
        """Elecciones de referencia de la campaña con su peso (0 a 100)."""
        ...

    def resultados_publicados(self, eleccion_id: int) -> list[ResultadoTerritorial]:
        """`lectura.resultado_territorio` (reparto proporcional) en estado, municipio y sección."""
        ...

    def listas_nominales(self, cve_ent: str) -> ListasNominales: ...

    def municipios(self, cve_ent: str) -> list[str]: ...

    def indicadores_de_necesidad(self, campana_id: int) -> list[IndicadorDeNecesidad]: ...

    def valores_municipales(self, indicador: str) -> dict[str, Fraction | None]:
        """Periodo más reciente; sin valor o con precisión baja (CV de 30% o más) = None."""
        ...

    def cobertura(self, campana_id: int) -> dict[str, CoberturaLeida]: ...

    def quejas(self, cve_ent: str, desde: date | None) -> dict[str, int]:
        """Documentos independientes con señales de demanda por municipio desde una fecha (E11)."""
        ...

    def versiones_de_datos(self, campana_id: int, elecciones: Sequence[int]) -> str: ...

    def clave_guardada(self, campana_id: int) -> str | None: ...

    def guardar(
        self,
        campana_id: int,
        parametros_id: int | None,
        clave: str,
        segmentos: Sequence[FilaSegmento],
        prioridades: Sequence[FilaPrioridad],
    ) -> None: ...

    def escenarios(self, campana_id: int) -> list[EscenarioGuardado]: ...

    def guardar_resultado_escenario(
        self,
        campana_id: int,
        escenario_id: int,
        parametros_id: int | None,
        rivales: Sequence[str],
        filas: Sequence[FilaEscenario],
    ) -> None: ...

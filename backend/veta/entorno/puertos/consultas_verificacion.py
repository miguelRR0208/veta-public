"""Puerto de lectura de encuestas, trayectoria y consistencia para la API (E8, sesión 2)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from veta.entorno.dominio.encuestas import FichaEncuesta, Resultado


@dataclass(frozen=True)
class EncuestaLeida:
    ficha: FichaEncuesta
    medio: str | None
    url_nota: str | None
    fuente_primaria_url: str | None
    notas: str
    id: int = 0  # llave de oro.encuesta (evidencia de los hallazgos)
    origen: str = "paquete"  # veta (capturada aquí: se corrige y se retira en VETA) o paquete
    doc_id: str | None = None  # nota que la difundió
    registro_evidencia: str = ""
    estudio: str | None = None  # nombre del estudio en PDF, si se adjuntó


@dataclass(frozen=True)
class RegistroLeido:
    registro_id: str
    fecha: date
    tipo: str
    descripcion: str
    autoria: str | None
    resultado: str | None
    sentido_voto: str | None
    fuente_oficial_url: str | None
    estado_verificacion: str
    temas: tuple[str, ...]  # de las afirmaciones ligadas
    fecha_precision: str = "dia"  # contrato 1.4: dia, mes o anio
    temas_fuente: tuple[str, ...] = ()  # contrato 1.4: el tema según la fuente oficial (p. ej. el SIL)


@dataclass(frozen=True)
class CifraLeida:
    cifra_id: str
    afirmacion_id: str
    doc_id: str
    fecha_cita: date
    url: str
    medio_propio: bool
    indicador_texto: str
    valor: Decimal
    valor_maximo: Decimal | None
    unidad: str
    periodo_referido: str | None
    periodo_inicio: date | None
    periodo_fin: date | None
    estado: str
    estado_origen: str
    motivo: str | None
    indicador: str | None
    valor_oficial: Decimal | None
    fuente_oficial: str | None
    cotejo: dict[str, Any]


class LectorVerificacion(Protocol):
    def encuestas(self) -> list[EncuestaLeida]: ...
    def resultados(self) -> list[Resultado]: ...
    def grupos_metrica(self) -> dict[str, str]: ...
    def escenarios(self) -> dict[str, str]: ...
    def actor(self, clave: str) -> tuple[str, str] | None:
        """(nombre, tipo) del actor, o None si no está en el catálogo."""
        ...

    def nombres_actores(self) -> dict[str, str]: ...
    def contendientes(self) -> frozenset[str]: ...
    def postulaciones(self) -> dict[tuple[str, str, str], str]:
        """(encuesta, escenario, candidato) → partido o coalición con que la encuesta lo plantea."""
        ...

    def nombres_temas(self) -> dict[str, str]: ...
    def trayectoria(self, actor: str) -> list[RegistroLeido]: ...
    def cifras(self, actor: str) -> list[CifraLeida]: ...

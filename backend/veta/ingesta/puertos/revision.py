"""Puertos de la revisión automática de fuentes (E6, RF-G-11, RT-01).

Un **revisor** por mecanismo (M-01 a M-05; sesiones 2 y 3) pregunta a la fuente si cambió y,
si cambió y se puede, baja el archivo. Nunca evade bloqueos: si un sitio solo abre en navegador, el revisor
devuelve `asistida` y la descarga es manual (M-03): se abre una descarga asistida con su aviso.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from veta.ingesta.dominio.planificacion import Huella


@dataclass(frozen=True)
class ConfigConjunto:
    """Lo que el planificador y los revisores necesitan de un conjunto (`bronce.conjunto`)."""

    id: int
    fuente: str
    nombre: str
    mecanismo: str
    ritmo: str
    permitido: bool
    revision_activa: bool
    punto_acceso: str
    estado_fuente: str
    configuracion: Mapping[str, Any] = field(default_factory=dict)
    campos_permitidos: tuple[str, ...] = ()
    secreto_token: str | None = None
    dias_entre_revisiones: int | None = None
    desfase_publicacion_dias: int = 0
    tolerancia_retraso_dias: int = 7
    max_intentos: int = 4
    ultima_huella: Huella | None = None  # de la última versión y la última revisión
    # Del último dato recibido; si la versión no la trae, su fecha de publicación y, si tampoco, el día en
    # que se registró (decisión del 6 nov: así un conjunto sin fecha de corte también se marca retrasado).
    fecha_corte: date | None = None
    proxima_revision: date | None = None  # la última que calculó el planificador


@dataclass(frozen=True)
class ArchivoObtenido:
    """Archivo que el revisor bajó a una carpeta temporal; el registrador lo copia a bronce."""

    ruta: Path
    nombre_original: str
    url_origen: str | None = None
    fecha_publicacion: date | None = None
    fecha_corte: date | None = None


@dataclass(frozen=True)
class ResultadoRevisor:
    huella: Huella
    archivo: ArchivoObtenido | None = None
    asistida: bool = False  # cambió, pero el archivo se baja a mano (M-03)
    codigo_http: int | None = None
    criterio: str | None = None  # cómo se detectó el cambio (etag, last_modified…)
    notas: tuple[str, ...] = ()  # avisos que no detienen (robots.txt); van a bronce.revision.error
    # M-03 (sesión 3): dónde bajar a mano el archivo nuevo y por qué no se baja solo.
    url_navegador: str | None = None
    motivo: str | None = None


class ErrorRevision(Exception):
    """Falla que vale la pena reintentar: red, servidor lento o respuesta inesperada. Sin secretos.

    Con `espera` y `cuenta_intento=False` es un límite de consultas de la fuente (Banxico): se vuelve a
    intentar pasada esa espera, sin gastar los reintentos normales.
    """

    def __init__(
        self,
        mensaje: str,
        codigo_http: int | None = None,
        *,
        espera: timedelta | None = None,
        cuenta_intento: bool = True,
    ) -> None:
        super().__init__(mensaje)
        self.codigo_http = codigo_http
        self.espera = espera
        self.cuenta_intento = cuenta_intento


class RevisionEnPausa(Exception):
    """No se debe preguntar a la fuente hasta que el operador cambie algo; no es una falla que se reintente.

    `tipo_aviso`: `configuracion_incompleta` (falta o sobra algo en la configuración, o la fuente rechazó
    el token) o `acceso_no_permitido` (dominio bloqueado o `robots.txt` lo prohíbe). Sin secretos.
    """

    def __init__(self, mensaje: str, tipo_aviso: str = "configuracion_incompleta") -> None:
        super().__init__(mensaje)
        self.tipo_aviso = tipo_aviso


class Revisor(Protocol):
    def revisar(self, conjunto: ConfigConjunto, secreto: str | None) -> ResultadoRevisor: ...


@dataclass(frozen=True)
class Registro:
    estado: str  # registrada, existente o rechazada
    version_id: int | None


class RegistradorVersiones(Protocol):
    """Registra en bronce lo que bajó un revisor (mismo camino que M-08: ficha, filtro y huella)."""

    def registrar(self, conjunto: ConfigConjunto, archivo: ArchivoObtenido, huella: Huella) -> Registro: ...


class Secretos(Protocol):
    def obtener(self, nombre: str) -> str | None: ...


@dataclass(frozen=True)
class RevisionHecha:
    conjunto_id: int
    momento: datetime
    resultado: str  # D-54
    huella: Huella = field(default_factory=Huella)
    criterio: str | None = None
    codigo_http: int | None = None
    error: str | None = None
    version_id: int | None = None
    intento: int = 1


class RepositorioRevision(Protocol):
    def conjuntos(self) -> list[ConfigConjunto]: ...

    def conjunto(self, conjunto_id: int) -> ConfigConjunto | None: ...

    def registrar_revision(self, revision: RevisionHecha) -> None: ...

    def cambiar_estado_fuente(self, conjunto_id: int, estado: str) -> None: ...

    def abrir_descarga_asistida(
        self,
        conjunto_id: int,
        url_navegador: str,
        motivo: str,
        metadata_modified: datetime | None,
        momento: datetime,
    ) -> bool:
        """Abre la descarga asistida de un cambio del catálogo (M-03); `False` si ya estaba abierta."""
        ...

    def fijar_proxima_revision(self, conjunto_id: int, fecha: date | None) -> None:
        """Copia en `bronce.conjunto.proxima_revision` la fecha que calculó el planificador (UI-11)."""
        ...

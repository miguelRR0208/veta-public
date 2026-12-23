"""Registro de una carga que hace otro módulo con su propia lógica (RT-18, RT-16; patrón de ADR-039).

Hay paquetes cuyas reglas son de otro módulo (el discurso es de `entorno`): ingesta no puede importarlas, pero
sí guarda lo que ingesta siempre guarda para que nada quede sin rastro:
- la corrida (`plata.carga`), única por versión y versión de reglas, así que repetirla no duplica nada;
- lo que dijo cada regla (`plata.validacion`), con el miembro del paquete y la fila;
- lo detenido, con el registro original, en la cuarentena para corregirlo;
- el estado de la versión: `procesada`, o `cuarentena` si alguna regla detuvo todo el archivo (y un aviso).

El otro módulo escribe sus propias tablas en la misma transacción. Aquí no se publica ningún evento: lo
publica quien importa. La implementación del ORM la conecta `IngestaConfig.ready()`.
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import Any, Protocol

from veta.ingesta.dominio.reglas import Accion, Alcance, Incidencia
from veta.ingesta.puertos.plata import CargaGuardada

from .procesar_version import Operacion

Transaccion = Callable[[], AbstractContextManager[Any]]

_ACCIONES = ("detener", "avisar")
_ALCANCES = ("valor", "registro", "archivo")


@dataclass(frozen=True)
class IncidenciaExterna:
    """Lo que una regla del otro módulo encontró, con textos simples.

    `miembro` es la tabla del paquete (por ejemplo `tablas/afirmaciones.csv`) y `fila` la fila de datos
    dentro de ella (la primera es la 2, la 1 es el encabezado). `registro` es la fila original, para la
    cuarentena.
    """

    regla: str
    detalle: str
    accion: str = "detener"
    alcance: str = "registro"
    miembro: str | None = None
    fila: int | None = None
    columna: str | None = None
    valor_leido: str | None = None
    umbral: str | None = None
    registro: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.accion not in _ACCIONES:
            raise ValueError(f"accion «{self.accion}» no válida; vale {', '.join(_ACCIONES)}")
        if self.alcance not in _ALCANCES:
            raise ValueError(f"alcance «{self.alcance}» no válido; vale {', '.join(_ALCANCES)}")
        if (
            self.accion == "detener"
            and self.alcance != "archivo"
            and (self.miembro is None or self.fila is None)
        ):
            raise ValueError("Un registro detenido necesita su miembro y su fila")

    @property
    def detiene_archivo(self) -> bool:
        return self.accion == "detener" and self.alcance == "archivo"

    @property
    def detiene_registro(self) -> bool:
        return self.accion == "detener" and self.alcance != "archivo"


@dataclass(frozen=True)
class ResultadoCargaExterna:
    id: int
    estado: str  # completa, parcial o detenida
    filas_leidas: int
    filas_cargadas: int
    filas_detenidas: int


class RepositorioCarga(Protocol):
    """Lo que este caso de uso necesita de plata (lo cumple el repositorio de plata del ORM)."""

    def carga_existente(self, version_id: int, regla_version: str) -> CargaGuardada | None: ...

    def iniciar_carga(self, version_id: int, regla_version: str) -> int: ...

    def guardar_validaciones(self, carga_id: int, incidencias: Sequence[Incidencia]) -> list[int]: ...

    def poner_en_cuarentena(self, validacion_id: int, registro: Mapping[str, Any]) -> None: ...

    def cerrar_carga(
        self, carga_id: int, *, estado: str, leidas: int, cargadas: int, detenidas: int
    ) -> CargaGuardada: ...

    def cambiar_estado_version(self, version_id: int, estado: str) -> None: ...


class Avisador(Protocol):
    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None: ...


class _RepoConfigurado(Protocol):
    def __call__(self) -> RepositorioCarga: ...


_fabrica: _RepoConfigurado | None = None


def configurar(fabrica: _RepoConfigurado) -> None:
    global _fabrica
    _fabrica = fabrica


def _repo(repo: RepositorioCarga | None) -> RepositorioCarga:
    if repo is not None:
        return repo
    if _fabrica is None:
        raise RuntimeError("Cargas externas sin configurar: IngestaConfig.ready() debe llamar a configurar()")
    return _fabrica()


def _resultado(carga: CargaGuardada) -> ResultadoCargaExterna:
    return ResultadoCargaExterna(
        carga.id, carga.estado, carga.filas_leidas, carga.filas_cargadas, carga.filas_detenidas
    )


def _incidencia(i: IncidenciaExterna) -> Incidencia:
    detalle = f"{i.miembro}: {i.detalle}" if i.miembro else i.detalle
    return Incidencia(
        regla=i.regla,
        accion=Accion(i.accion),
        alcance=Alcance(i.alcance),
        fila=i.fila,
        columna=i.columna,
        valor_leido=i.valor_leido,
        detalle=detalle,
        umbral=i.umbral,
        marca=None,
    )


def carga_existente(
    version_id: int, regla_version: str, *, repo: RepositorioCarga | None = None
) -> ResultadoCargaExterna | None:
    """La carga ya registrada para esa versión y esas reglas, si existe (así no se repite el trabajo)."""
    carga = _repo(repo).carga_existente(version_id, regla_version)
    return _resultado(carga) if carga else None


def registrar_carga_externa(
    version_id: int,
    regla_version: str,
    *,
    filas_leidas: int,
    filas_cargadas: int,
    incidencias: Sequence[IncidenciaExterna],
    repo: RepositorioCarga | None = None,
    operacion: Avisador | None = None,
    transaccion: Transaccion = nullcontext,
) -> ResultadoCargaExterna:
    repo = _repo(repo)
    operacion = operacion or Operacion()
    existente = repo.carga_existente(version_id, regla_version)
    if existente is not None:
        return _resultado(existente)

    with transaccion():
        carga_id = repo.iniciar_carga(version_id, regla_version)
        ids = repo.guardar_validaciones(carga_id, [_incidencia(i) for i in incidencias])

        primera_que_detiene_el_archivo = next((i for i in incidencias if i.detiene_archivo), None)
        if primera_que_detiene_el_archivo is not None:
            carga = repo.cerrar_carga(
                carga_id, estado="detenida", leidas=filas_leidas, cargadas=0, detenidas=0
            )
            repo.cambiar_estado_version(version_id, "cuarentena")
            operacion.emitir_aviso(
                "carga_detenida",
                f"La versión {version_id} no pasó a plata ({primera_que_detiene_el_archivo.regla}): "
                f"{primera_que_detiene_el_archivo.detalle}",
                referencia_tipo="bronce.version",
                referencia_id=version_id,
            )
            return _resultado(carga)

        detenidas: set[tuple[str | None, int | None]] = set()
        for incidencia, validacion_id in zip(incidencias, ids, strict=True):
            llave = (incidencia.miembro, incidencia.fila)
            if incidencia.detiene_registro and llave not in detenidas:
                detenidas.add(llave)
                repo.poner_en_cuarentena(
                    validacion_id,
                    {
                        "miembro": incidencia.miembro,
                        "fila": incidencia.fila,
                        "registro": dict(incidencia.registro or {}),
                    },
                )
        carga = repo.cerrar_carga(
            carga_id,
            estado="parcial" if detenidas else "completa",
            leidas=filas_leidas,
            cargadas=filas_cargadas,
            detenidas=len(detenidas),
        )
        repo.cambiar_estado_version(version_id, "procesada")
    return _resultado(carga)

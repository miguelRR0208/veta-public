"""Unidad: procesar una versión de bronce a plata con falsos (RT-18, ADR-015).

- Idempotente por versión más versión de reglas: correrlo dos veces no repite nada.
- Archivo detenido: nada pasa a plata, la versión queda en cuarentena y se avisa.
- Registro detenido: esa fila va a la cuarentena con su registro original; las demás pasan (carga parcial).
- Marcas de calidad: viajan con el valor, ligadas a la fila guardada.
- Sin procesador para el conjunto: la versión espera (sigue `recibida`) y no se crea carga.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.procesar_version import (
    Operacion,
    RegistroProcesadores,
    procesar_version,
)
from veta.ingesta.dominio.reglas import VERSION_REGLAS, Accion, Alcance, Incidencia
from veta.ingesta.puertos.plata import CargaGuardada, FilaPlata, Lote, VersionInfo


def _inc(
    regla: str, accion: Accion, alcance: Alcance, fila: int | None = None, columna: str | None = None
) -> Incidencia:
    return Incidencia(
        regla=regla,
        accion=accion,
        alcance=alcance,
        fila=fila,
        columna=columna,
        valor_leido=None,
        detalle=f"{regla} de prueba",
        umbral=None,
        marca="precision_baja" if accion is Accion.MARCAR else None,
    )


@dataclass
class ProcesadorFalso:
    lote: Lote
    tabla: str = "plata.prueba"
    guardadas: list[FilaPlata] = field(default_factory=list)

    def leer(self, ruta: Path) -> Lote:
        return self.lote

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        self.guardadas.extend(filas)
        return {f.fila_origen: 1000 + f.fila_origen for f in filas}


@dataclass
class RepoFalso:
    version: VersionInfo = field(
        default_factory=lambda: VersionInfo(7, ("F-01", "Prueba"), 3, "aa/a.zip", "recibida")
    )
    cargas: dict[tuple[int, str], CargaGuardada] = field(default_factory=dict)
    validaciones: list[Incidencia] = field(default_factory=list)
    cuarentena: list[tuple[int, Mapping[str, Any]]] = field(default_factory=list)
    marcas: list[tuple[str, int, str | None, str]] = field(default_factory=list)
    estados: list[str] = field(default_factory=list)

    def leer_version(self, version_id: int) -> VersionInfo:
        return self.version

    vigente: CargaGuardada | None = None

    def carga_existente(
        self, version_id: int, regla_version: str, procesador_version: str = "1"
    ) -> CargaGuardada | None:
        return self.cargas.get((version_id, regla_version))

    def carga_vigente(self, version_id: int) -> CargaGuardada | None:
        return self.vigente

    def iniciar_carga(
        self,
        version_id: int,
        regla_version: str,
        procesador_version: str = "1",
        columnas: tuple[str, ...] | None = None,
    ) -> int:
        return 40

    def guardar_validaciones(self, carga_id: int, incidencias: Sequence[Incidencia]) -> list[int]:
        self.validaciones.extend(incidencias)
        return list(range(500, 500 + len(incidencias)))

    def poner_en_cuarentena(self, validacion_id: int, registro: Mapping[str, Any]) -> None:
        self.cuarentena.append((validacion_id, registro))

    def marcar(
        self, carga_id: int, tabla: str, fila_id: int, columna: str | None, tipo: str, detalle: str
    ) -> None:
        self.marcas.append((tabla, fila_id, columna, tipo))

    def cerrar_carga(
        self, carga_id: int, *, estado: str, leidas: int, cargadas: int, detenidas: int
    ) -> CargaGuardada:
        carga = CargaGuardada(carga_id, estado, leidas, cargadas, detenidas)
        self.cargas[(self.version.id, VERSION_REGLAS)] = carga
        return carga

    def cambiar_estado_version(self, version_id: int, estado: str) -> None:
        self.estados.append(estado)


class OperacionFalsa(Operacion):
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []
        self.avisos: list[str] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        self.avisos.append(tipo)


def _lote(*incidencias: Incidencia) -> Lote:
    filas = [FilaPlata(n, f"3200{n}", {"POBTOT": n * 10}) for n in (2, 3, 4)]
    return Lote(
        filas_leidas=3,
        filas=filas,
        incidencias=list(incidencias),
        originales={f.fila_origen: {"CVEGEO": f.cvegeo, "POBTOT": str(f.valores["POBTOT"])} for f in filas},
    )


def _procesar(repo: RepoFalso, procesador: ProcesadorFalso | None, operacion: OperacionFalsa) -> Any:
    registro = RegistroProcesadores()
    if procesador is not None:
        registro.registrar(("F-01", "Prueba"), procesador)
    return procesar_version(
        7, repo=repo, procesadores=registro, raiz_bronce=Path("/bronce"), operacion=operacion
    )


def test_sin_incidencias_todo_pasa_y_se_avisa_por_evento() -> None:
    repo, procesador, operacion = RepoFalso(), ProcesadorFalso(_lote()), OperacionFalsa()

    r = _procesar(repo, procesador, operacion)

    assert (r.estado, r.carga.filas_leidas, r.carga.filas_cargadas, r.carga.filas_detenidas) == (
        "completa",
        3,
        3,
        0,
    )
    assert len(procesador.guardadas) == 3
    assert repo.estados == ["procesada"]
    (evento,) = operacion.eventos
    assert evento.nombre == "plata.conjunto_validado"
    assert evento.carga == {"version_id": 7, "carga_id": 40, "conjunto_id": 3, "estado": "completa"}
    # E6: la clave es la carga, para que un reproceso publique su propio evento.
    assert evento.clave_idempotencia == f"carga:{evento.carga['carga_id']}"


def test_un_registro_detenido_va_a_cuarentena_y_la_carga_queda_parcial() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()
    procesador = ProcesadorFalso(_lote(_inc("valor_ilegible", Accion.DETENER, Alcance.REGISTRO, fila=3)))

    r = _procesar(repo, procesador, operacion)

    assert (r.estado, r.carga.filas_cargadas, r.carga.filas_detenidas) == ("parcial", 2, 1)
    assert [f.fila_origen for f in procesador.guardadas] == [2, 4]
    assert repo.cuarentena == [(500, {"CVEGEO": "32003", "POBTOT": "30"})]
    assert [e.nombre for e in operacion.eventos] == ["plata.conjunto_validado"]


def test_un_archivo_detenido_no_pasa_nada_a_plata() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()
    procesador = ProcesadorFalso(
        _lote(_inc("columna_faltante", Accion.DETENER, Alcance.ARCHIVO, columna="POBTOT"))
    )

    r = _procesar(repo, procesador, operacion)

    assert (r.estado, r.carga.filas_cargadas) == ("detenida", 0)
    assert procesador.guardadas == []
    assert [i.regla for i in repo.validaciones] == ["columna_faltante"]
    assert repo.estados == ["cuarentena"]
    assert operacion.eventos == []
    assert operacion.avisos == ["carga_detenida"]


def test_las_marcas_se_ligan_a_la_fila_guardada() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()
    procesador = ProcesadorFalso(
        _lote(_inc("precision_baja", Accion.MARCAR, Alcance.VALOR, fila=4, columna="POBTOT"))
    )

    r = _procesar(repo, procesador, operacion)

    assert r.estado == "completa"
    assert repo.marcas == [("plata.prueba", 1004, "POBTOT", "precision_baja")]


def test_procesar_dos_veces_no_repite() -> None:
    repo, procesador, operacion = RepoFalso(), ProcesadorFalso(_lote()), OperacionFalsa()
    primero = _procesar(repo, procesador, operacion)

    segundo = _procesar(repo, procesador, operacion)

    assert segundo.estado == "existente"
    assert segundo.carga == primero.carga
    assert len(procesador.guardadas) == 3
    assert len(operacion.eventos) == 1


def test_sin_procesador_la_version_espera() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()

    r = _procesar(repo, None, operacion)

    assert (r.estado, r.carga) == ("sin_procesador", None)
    assert repo.estados == []
    assert operacion.eventos == []

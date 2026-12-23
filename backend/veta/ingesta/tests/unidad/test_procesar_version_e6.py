"""Unidad: lo que E6 suma a procesar una versión (reprocesar, cambio brusco, ruptura y cambio de formato).

- Una carga nueva con otra versión de procesador no es «existente»: se reprocesa.
- Si el reproceso se detiene y había carga vigente, la versión no pasa a cuarentena.
- Contra la versión anterior: cambio de formato avisa; ruptura declarada marca y no se compara; cambio
  brusco marca la fila y la variable.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from veta.ingesta.aplicacion.procesar_version import RegistroProcesadores, procesar_version
from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.reglas import VERSION_REGLAS, Accion, Alcance
from veta.ingesta.puertos.plata import CargaGuardada, FilaPlata, Lote, VersionInfo
from veta.ingesta.tests.unidad.test_procesar_version import OperacionFalsa, ProcesadorFalso, RepoFalso, _inc

ANTERIOR = VersionInfo(6, ("F-01", "Prueba"), 3, "aa/a0.csv", "procesada", fecha_corte=date(2025, 12, 1))
NUEVA = replace(
    VersionInfo(7, ("F-01", "Prueba"), 3, "aa/a.csv", "recibida"),
    version_anterior_id=6,
    fecha_corte=date(2026, 1, 1),
    umbral_cambio_brusco=Decimal(100),
    base_minima_cambio=Decimal(10),
)


@dataclass
class RepoConAnterior(RepoFalso):
    columnas_anteriores: tuple[str, ...] | None = ("CVEGEO", "POBTOT")
    versiones: dict[int, VersionInfo] = field(default_factory=lambda: {6: ANTERIOR, 7: NUEVA})

    def leer_version(self, version_id: int) -> VersionInfo:
        return self.versiones[version_id]

    def carga_vigente(self, version_id: int) -> CargaGuardada | None:
        if version_id == 6:
            return CargaGuardada(30, "completa", 3, 3, 0, self.columnas_anteriores)
        return self.vigente


@dataclass
class ProcesadorComparableFalso(ProcesadorFalso):
    version: str = "1"
    anteriores: list[FilaPlata] = field(default_factory=list)

    def comparables(self, filas: Sequence[FilaPlata]) -> Mapping[tuple[str, str], Decimal]:
        return {(str(f.cvegeo), "POBTOT"): Decimal(f.valores["POBTOT"]) for f in filas}

    def filas_de_carga(self, carga_id: int) -> Sequence[FilaPlata]:
        return self.anteriores


def _lote(valores: dict[str, int], columnas: tuple[str, ...] | None = ("CVEGEO", "POBTOT")) -> Lote:
    filas = [FilaPlata(n, cvegeo, {"POBTOT": v}) for n, (cvegeo, v) in enumerate(valores.items(), start=2)]
    return Lote(len(filas), filas, [], {f.fila_origen: {} for f in filas}, columnas)


def _procesar(repo: RepoFalso, procesador: ProcesadorFalso, operacion: OperacionFalsa) -> Any:
    registro = RegistroProcesadores()
    registro.registrar(("F-01", "Prueba"), procesador)
    return procesar_version(7, repo=repo, procesadores=registro, raiz_bronce=Path("/b"), operacion=operacion)


def test_otra_version_del_procesador_reprocesa() -> None:
    repo = RepoFalso()
    repo.cargas[(7, VERSION_REGLAS)] = CargaGuardada(40, "completa", 3, 3, 0)
    procesador = ProcesadorComparableFalso(_lote({"32001": 1}))

    assert _procesar(repo, procesador, OperacionFalsa()).estado == "existente"
    # El falso guarda por (versión, reglas): una versión de procesador distinta se simula sin esa llave.
    repo.cargas.clear()
    procesador.version = "2"
    assert _procesar(repo, procesador, OperacionFalsa()).estado == "completa"


def test_reproceso_detenido_conserva_la_carga_vigente() -> None:
    repo = RepoFalso(vigente=CargaGuardada(39, "completa", 3, 3, 0))
    lote = replace(_lote({"32001": 1}), incidencias=[_inc("ficha_faltante", Accion.DETENER, Alcance.ARCHIVO)])
    operacion = OperacionFalsa()
    assert _procesar(repo, ProcesadorFalso(lote), operacion).estado == "detenida"
    assert "cuarentena" not in repo.estados
    assert operacion.avisos == ["carga_detenida"]


def test_cambio_brusco_contra_la_version_anterior() -> None:
    anteriores = {"32001": 100, "32002": 100, "32003": 2}
    nuevos = {"32001": 250, "32002": 120, "32003": 6}
    procesador = ProcesadorComparableFalso(
        _lote(nuevos), anteriores=[FilaPlata(0, c, {"POBTOT": v}) for c, v in anteriores.items()]
    )
    repo = RepoConAnterior()

    assert _procesar(repo, procesador, OperacionFalsa()).estado == "completa"

    esperadas = {
        c
        for c, n in nuevos.items()
        if max(anteriores[c], n) >= NUEVA.base_minima_cambio  # type: ignore[operator]
        and (reglas.cambio_relativo(Decimal(anteriores[c]), Decimal(n)) or 0) >= NUEVA.umbral_cambio_brusco  # type: ignore[operator]
    }
    fila_de = {f.cvegeo: 1000 + f.fila_origen for f in procesador.lote.filas}
    assert {(fila, tipo) for _, fila, _, tipo in repo.marcas} == {
        (fila_de[c], "cambio_brusco") for c in esperadas
    }


def test_ruptura_declarada_marca_y_no_compara() -> None:
    procesador = ProcesadorComparableFalso(
        _lote({"32001": 250}), anteriores=[FilaPlata(0, "32001", {"POBTOT": 100})]
    )
    repo = RepoConAnterior()
    repo.versiones[7] = replace(NUEVA, rupturas=(date(2026, 1, 1),))
    _procesar(repo, procesador, OperacionFalsa())
    assert {tipo for *_, tipo in repo.marcas} == {"ruptura_metodologica"}


def test_cambio_de_formato_avisa() -> None:
    procesador = ProcesadorFalso(_lote({"32001": 1}, columnas=("CVEGEO", "POB_TOTAL")))
    operacion = OperacionFalsa()
    assert _procesar(RepoConAnterior(), procesador, operacion).estado == "completa"
    assert operacion.avisos == ["cambio_formato"]

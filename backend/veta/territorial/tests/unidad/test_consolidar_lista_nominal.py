"""Unidad: caso de uso que pasa la lista nominal por sección del DERFE de plata a oro (E3, commit 7), con
falsos para la plata, el repositorio, la carga y los eventos."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna
from veta.ingesta.aplicacion.consultas import LinajeVersion, ListaNominalLeida
from veta.territorial.aplicacion.consolidar_electoral import MarcoInexistente
from veta.territorial.aplicacion.consolidar_lista_nominal import (
    REGLA_LISTA,
    ListaParaGuardar,
    consolidar_lista_nominal,
)
from veta.territorial.aplicacion.consolidar_marco import ACUERDO_PROVISIONAL
from veta.territorial.puertos.electoral import SeccionDelMarco

VERSION = 9


class LectorFalso:
    def __init__(self, filas: list[ListaNominalLeida], fecha_corte: date | None = date(2025, 7, 3)) -> None:
        self.filas = filas
        self.fecha_corte = fecha_corte

    def es_lista_nominal(self, version_id: int) -> bool:
        return version_id == VERSION

    def lista_nominal(self, version_id: int) -> list[ListaNominalLeida]:
        return self.filas

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        return LinajeVersion(
            "F-18", "INE", "INE", "Libre uso", None, "lista", "l.xlsx", "a" * 64, 1, "M-08", None,
            self.fecha_corte, datetime(2026, 11, 2, tzinfo=UTC),
        )  # fmt: skip


class RepoFalso:
    def __init__(self, *, provisional: bool = True) -> None:
        self.provisional = provisional
        self.guardadas: list[ListaParaGuardar] = []
        self.fecha: date | None = None

    def marco_id(self, cve_ent: str, acuerdo: str) -> int | None:
        return 1 if self.provisional and acuerdo == ACUERDO_PROVISIONAL else None

    def secciones_del_marco(self, marco_id: int) -> dict[int, SeccionDelMarco]:
        return {
            114: SeccionDelMarco(10, "32009", 18),
            115: SeccionDelMarco(11, "32009", 18),
            116: SeccionDelMarco(12, "32009", 18),
        }

    def guardar_lista_nominal(
        self, fecha_corte: date, version_id: int, filas: Sequence[ListaParaGuardar]
    ) -> int:
        self.fecha = fecha_corte
        self.guardadas = list(filas)
        return len(filas)


class CargasFalsas:
    def __init__(self, *, existente: bool = False) -> None:
        self.existente = existente
        self.registradas: list[dict[str, Any]] = []

    def carga_existente(self, version_id: int, regla: str) -> bool:
        return self.existente

    def registrar(
        self,
        version_id: int,
        regla: str,
        *,
        filas_leidas: int,
        filas_cargadas: int,
        incidencias: Sequence[IncidenciaExterna],
    ) -> str:
        self.registradas.append(
            {
                "regla": regla,
                "leidas": filas_leidas,
                "cargadas": filas_cargadas,
                "incidencias": list(incidencias),
            }
        )
        return "completa"


class OperacionFalsa:
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True


def _filas() -> list[ListaNominalLeida]:
    return [
        ListaNominalLeida("32", None, 26181, 14443, 11738, 0),
        ListaNominalLeida("32", 114, 579, 296, 283, 0),
        ListaNominalLeida("32", 115, 656, 337, 319, 0),
        ListaNominalLeida("32", 999, 10, 5, 5, 0),
    ]


def _correr(lector: LectorFalso, repo: RepoFalso, cargas: CargasFalsas) -> tuple[Any, OperacionFalsa]:
    operacion = OperacionFalsa()
    resultado = consolidar_lista_nominal(
        VERSION, repo=repo, lector=lector, cargas=cargas, operacion=operacion
    )
    return resultado, operacion


def test_pasa_las_secciones_del_marco_y_avisa_lo_demas() -> None:
    repo, cargas = RepoFalso(), CargasFalsas()
    resultado, operacion = _correr(LectorFalso(_filas()), repo, cargas)

    assert resultado.secciones == 2
    assert repo.fecha == date(2025, 7, 3)
    assert repo.guardadas == [ListaParaGuardar(10, 579, 296, 283, 0), ListaParaGuardar(11, 656, 337, 319, 0)]
    (registrada,) = cargas.registradas
    assert (registrada["regla"], registrada["leidas"], registrada["cargadas"]) == (REGLA_LISTA, 4, 2)
    detalles = {i.regla: i.detalle for i in registrada["incidencias"]}
    assert "26,181" in detalles["clave_inexistente"]  # residentes en el extranjero (sección 0)
    assert "999" in detalles["seccion_fuera_del_marco"]
    assert "116" in detalles["territorio_faltante_o_duplicado"]  # sección del marco sin lista nominal
    assert all(i.accion == "avisar" for i in registrada["incidencias"])
    (evento,) = operacion.eventos
    assert evento.nombre == "oro.lista_nominal_actualizada"


def test_sin_fecha_de_corte_usa_la_de_obtencion_y_avisa() -> None:
    repo, cargas = RepoFalso(), CargasFalsas()
    _correr(LectorFalso(_filas()[1:3], fecha_corte=None), repo, cargas)
    assert repo.fecha == date(2026, 11, 2)
    assert any(i.regla == "ficha_faltante" for i in cargas.registradas[0]["incidencias"])


def test_sin_marco_provisional_se_reintenta() -> None:
    with pytest.raises(MarcoInexistente):
        _correr(LectorFalso(_filas()), RepoFalso(provisional=False), CargasFalsas())


def test_ya_consolidada_o_de_otro_conjunto_no_hace_nada() -> None:
    repo = RepoFalso()
    assert _correr(LectorFalso(_filas()), repo, CargasFalsas(existente=True))[0] is None
    otra = consolidar_lista_nominal(
        VERSION + 1, repo=repo, lector=LectorFalso(_filas()), cargas=CargasFalsas()
    )
    assert otra is None
    assert repo.guardadas == []

"""Unidad: consolidar las localidades en oro desde la plata del ITER 2020 (IC-15), con falsos."""

from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import LocalidadLeida
from veta.territorial.aplicacion.consolidar_localidades import (
    MunicipioInexistente,
    Operacion,
    consolidar_localidades,
)

LOCALIDADES = [
    LocalidadLeida("320010001", "32001", "Apozol", b"\x01", 2608),
    LocalidadLeida("320010002", "32001", "Achoquen", None, None),
]


@dataclass
class LectorFalso:
    es_iter: bool = True

    def es_iter2020(self, version_id: int) -> bool:
        return self.es_iter

    def localidades_del_iter(self, version_id: int) -> list[LocalidadLeida]:
        return LOCALIDADES


@dataclass
class RepoFalso:
    municipios: set[str] = field(default_factory=lambda: {"32001"})
    guardadas: dict[str, LocalidadLeida] = field(default_factory=dict)

    def municipios_existentes(self, claves: set[str]) -> set[str]:
        return claves & self.municipios

    def guardar_localidades(self, localidades: Sequence[LocalidadLeida], version_id: int) -> int:
        for localidad in localidades:
            self.guardadas[localidad.cvegeo] = localidad
        return len(localidades)


class OperacionFalsa(Operacion):
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True


def test_consolida_las_localidades_y_avisa() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()

    total = consolidar_localidades(9, lector=LectorFalso(), repo=repo, operacion=operacion)

    assert total == 2
    assert set(repo.guardadas) == {"320010001", "320010002"}
    (evento,) = operacion.eventos
    assert (evento.nombre, evento.carga, evento.clave_idempotencia) == (
        "oro.territorio_actualizado",
        {"version_id": 9, "localidades": 2},
        "territorio:9",
    )


def test_una_version_que_no_es_del_iter_se_ignora() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()
    assert (
        consolidar_localidades(9, lector=LectorFalso(es_iter=False), repo=repo, operacion=operacion) is None
    )
    assert repo.guardadas == {}


def test_sin_el_municipio_en_el_catalogo_no_se_escribe_nada() -> None:
    repo, operacion = RepoFalso(municipios=set()), OperacionFalsa()

    with pytest.raises(MunicipioInexistente, match="32001"):
        consolidar_localidades(9, lector=LectorFalso(), repo=repo, operacion=operacion)

    assert repo.guardadas == {}
    assert operacion.eventos == []

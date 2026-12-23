"""Unidad: consolidar el marco electoral provisional y sus secciones en oro desde la plata del INE (ADR-018,
ADR-027), con falsos.

Solo actúa con versiones de la capa de secciones del INE. Un marco por entidad, con el acuerdo provisional
(el `mgs_32` no dice de qué acuerdo sale), sus conteos y su vigencia desde la fecha de corte de la versión
(o la de obtención, si no hay corte). Toda sección cuelga de un municipio del catálogo.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import LinajeVersion, SeccionLeida
from veta.territorial.aplicacion.consolidar_localidades import MunicipioInexistente
from veta.territorial.aplicacion.consolidar_marco import (
    ACUERDO_PROVISIONAL,
    EVENTO_MARCO_ACTUALIZADO,
    Operacion,
    consolidar_marco_electoral,
)
from veta.territorial.puertos.electoral import MarcoParaGuardar

GEOM = b"\x01"


def _seccion(cve_ent: str, numero: int, mun: str, df: int, dl: int) -> SeccionLeida:
    return SeccionLeida(cve_ent, numero, f"{cve_ent}{mun}", df, dl, "2", GEOM)


SECCIONES = [
    _seccion("32", 114, "009", 1, 18),
    _seccion("32", 115, "009", 1, 18),
    _seccion("32", 1791, "056", 2, 1),
]


def _linaje(corte: date | None) -> LinajeVersion:
    return LinajeVersion(
        "F-18",
        "Instituto Nacional Electoral",
        "INE",
        "Libre uso",
        None,
        "mgs_32",
        "mgs_32.zip",
        "a" * 64,
        1,
        "M-08",
        None,
        corte,
        datetime(2026, 10, 31, 9, 0, tzinfo=UTC),
    )


@dataclass
class LectorFalso:
    es_ine: bool = True
    secciones: list[SeccionLeida] = field(default_factory=lambda: list(SECCIONES))
    corte: date | None = date(2025, 12, 15)

    def es_secciones_ine(self, version_id: int) -> bool:
        return self.es_ine

    def secciones_ine(self, version_id: int) -> list[SeccionLeida]:
        return self.secciones

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        return _linaje(self.corte)


@dataclass
class RepoFalso:
    municipios: set[str] = field(default_factory=lambda: {"32009", "32056", "14001"})
    marcos: dict[tuple[str, str], tuple[int, MarcoParaGuardar]] = field(default_factory=dict)
    secciones: dict[tuple[int, str, int], SeccionLeida] = field(default_factory=dict)

    def municipios_existentes(self, claves: set[str]) -> set[str]:
        return claves & self.municipios

    def guardar_marco(self, marco: MarcoParaGuardar) -> int:
        llave = (marco.cve_ent, marco.acuerdo)
        marco_id = self.marcos[llave][0] if llave in self.marcos else len(self.marcos) + 1
        self.marcos[llave] = (marco_id, marco)
        return marco_id

    def guardar_secciones(self, marco_id: int, secciones: Sequence[SeccionLeida]) -> int:
        for s in secciones:
            self.secciones[(marco_id, s.cve_ent, s.seccion)] = s
        return len(secciones)


class OperacionFalsa(Operacion):
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True


def _consolidar(lector: LectorFalso, repo: RepoFalso, operacion: Any = None) -> Any:
    return consolidar_marco_electoral(7, repo=repo, lector=lector, operacion=operacion or OperacionFalsa())


def test_una_version_que_no_es_del_ine_no_hace_nada() -> None:
    repo = RepoFalso()
    assert _consolidar(LectorFalso(es_ine=False), repo) is None
    assert repo.marcos == {}


def test_crea_el_marco_provisional_con_sus_conteos_y_vigencia() -> None:
    repo = RepoFalso()
    resultado = _consolidar(LectorFalso(), repo)

    ((marco_id, marco),) = repo.marcos.values()
    assert marco.acuerdo == ACUERDO_PROVISIONAL == "mgs_32 INE, sin acuerdo identificado"
    assert (marco.cve_ent, marco.vigente_desde, marco.version_id) == ("32", date(2025, 12, 15), 7)
    assert (marco.distritos_federales, marco.distritos_locales, marco.secciones) == (2, 2, 3)
    assert sorted(k[2] for k in repo.secciones) == [114, 115, 1791]
    assert {k[0] for k in repo.secciones} == {marco_id}
    assert resultado.secciones == 3


def test_sin_fecha_de_corte_la_vigencia_es_la_fecha_de_obtencion() -> None:
    repo = RepoFalso()
    _consolidar(LectorFalso(corte=None), repo)
    ((_, marco),) = repo.marcos.values()
    assert marco.vigente_desde == date(2026, 10, 31)


def test_un_marco_por_entidad() -> None:
    repo = RepoFalso()
    _consolidar(LectorFalso(secciones=[*SECCIONES, _seccion("14", 10, "001", 1, 1)]), repo)
    assert sorted(repo.marcos) == [("14", ACUERDO_PROVISIONAL), ("32", ACUERDO_PROVISIONAL)]


def test_una_seccion_de_un_municipio_que_no_esta_en_el_catalogo_no_deja_guardar_nada() -> None:
    repo = RepoFalso(municipios={"32009"})
    with pytest.raises(MunicipioInexistente, match="32056"):
        _consolidar(LectorFalso(), repo)
    assert repo.marcos == {}
    assert repo.secciones == {}


def test_es_idempotente() -> None:
    repo = RepoFalso()
    _consolidar(LectorFalso(), repo)
    _consolidar(LectorFalso(), repo)
    assert len(repo.marcos) == 1
    assert len(repo.secciones) == 3


def test_publica_que_el_marco_cambio() -> None:
    operacion = OperacionFalsa()
    _consolidar(LectorFalso(), RepoFalso(), operacion)
    (evento,) = operacion.eventos
    assert evento.nombre == EVENTO_MARCO_ACTUALIZADO == "oro.marco_electoral_actualizado"
    assert evento.carga == {"version_id": 7, "marcos": 1, "secciones": 3}

"""Unidad: llenar el ámbito urbano/rural de las localidades desde la capa `00l` (E7, Sesión 2).

Con lector y repositorio falsos. Solo actúa con versiones del Marco que traen filas `00l`; un
ámbito inválido o una localidad que no está en el catálogo detiene el llenado.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest

from veta.territorial.aplicacion.llenar_ambito import LlenadoImposible, llenar_ambito


@dataclass
class LectorFalso:
    es_marco: bool = True
    ambitos: list[tuple[str, str]] = field(
        default_factory=lambda: [("320010001", "urbana"), ("320010002", "rural")]
    )

    def es_marco_geoestadistico(self, version_id: int) -> bool:
        return self.es_marco

    def ambitos_00l(self, version_id: int) -> list[tuple[str, str]]:
        return self.ambitos


@dataclass
class RepoFalso:
    guardados: list[tuple[str, str]] = field(default_factory=list)
    existentes: set[str] = field(default_factory=lambda: {"320010001", "320010002"})

    def guardar_ambitos(self, ambitos: Sequence[tuple[str, str]]) -> tuple[int, list[str]]:
        no_encontradas = sorted({c for c, _ in ambitos} - self.existentes)
        self.guardados.extend((c, a) for c, a in ambitos if c in self.existentes)
        return len(self.guardados), no_encontradas


def test_llena_el_ambito_de_la_capa_00l() -> None:
    repo = RepoFalso()
    assert llenar_ambito(1, repo=repo, lector=LectorFalso()) == 2
    assert repo.guardados == [("320010001", "urbana"), ("320010002", "rural")]


def test_sin_capa_00l_no_hace_nada() -> None:
    assert llenar_ambito(1, repo=RepoFalso(), lector=LectorFalso(ambitos=[])) is None


def test_otra_version_no_es_suya() -> None:
    assert llenar_ambito(1, repo=RepoFalso(), lector=LectorFalso(es_marco=False)) is None


def test_ambito_invalido_se_detiene() -> None:
    lector = LectorFalso(ambitos=[("320010001", "mixta")])
    with pytest.raises(LlenadoImposible, match="mixta"):
        llenar_ambito(1, repo=RepoFalso(), lector=lector)


def test_localidad_que_no_esta_en_el_catalogo_se_detiene() -> None:
    lector = LectorFalso(ambitos=[("320010001", "urbana"), ("320099999", "rural")])
    with pytest.raises(LlenadoImposible, match="320099999"):
        llenar_ambito(1, repo=RepoFalso(), lector=lector)

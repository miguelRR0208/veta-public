"""Unidad: calcular los cruces espaciales (E7, Sesión 3, RT-14, IC-15, ADR-015, RT-16).

Con repositorio y linaje falsos. El universo de prueba es una unidad (un acuífero) y dos
municipios: las proporciones esperadas se calculan desde las áreas de entrada, nunca se
escriben a mano. La geometría real la calcula PostGIS en el repositorio; aquí solo se
prueba la orquestación: qué se borra, qué se escribe, qué linaje queda y cuándo se detiene.
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest

from veta.territorial.aplicacion.calcular_cruces import (
    CruceCalculado,
    CrucesImposibles,
    ResultadoCruces,
    UnidadCruce,
    calcular_cruces,
    calcular_cruces_marco,
)

KM2 = Decimal(1_000_000)


@dataclass
class RepoFalso:
    unidades_por_tipo: dict[tuple[str, int], list[UnidadCruce]] = field(default_factory=dict)
    ultimas: dict[str, int] = field(default_factory=dict)
    marcos: set[int] = field(default_factory=set)
    intersecciones_por_unidad: dict[int, list[tuple[int, Decimal, Decimal]]] = field(default_factory=dict)
    localidades: dict[int, list[int]] = field(default_factory=dict)
    guardados: dict[int, list[CruceCalculado]] = field(default_factory=dict)

    def unidades(self, tipo: str, version_id: int) -> list[UnidadCruce]:
        return list(self.unidades_por_tipo.get((tipo, version_id), []))

    def ultimas_versiones_unidad(self) -> dict[str, int]:
        return dict(self.ultimas)

    def es_marco(self, version_id: int) -> bool:
        return version_id in self.marcos

    def intersecciones(self, unidad_id: int) -> list[tuple[int, Decimal, Decimal]]:
        return list(self.intersecciones_por_unidad.get(unidad_id, []))

    def localidades_dentro(self, unidad_id: int) -> list[int]:
        return list(self.localidades.get(unidad_id, []))

    def reemplazar_cruces(self, unidad_id: int, cruces: list[CruceCalculado]) -> int:
        self.guardados[unidad_id] = list(cruces)
        return len(cruces)


@dataclass
class LinajeFalso:
    registros: list[tuple[str, int, tuple[int, ...]]] = field(default_factory=list)

    def registrar(self, destino_tipo: str, destino_id: int, versiones: list[int]) -> None:
        self.registros.append((destino_tipo, destino_id, tuple(sorted(set(versiones)))))


def _repo() -> RepoFalso:
    return RepoFalso(
        unidades_por_tipo={("acuifero", 7): [UnidadCruce(11, "acuifero", "ACU-001", 7)]},
        ultimas={"acuifero": 7},
        marcos={3},
        intersecciones_por_unidad={11: [(101, 25 * KM2, 100 * KM2), (102, 75 * KM2, 100 * KM2)]},
        localidades={11: [201, 202]},
    )


def test_calcula_interseccion_y_punto_en_poligono() -> None:
    repo = _repo()
    linaje = LinajeFalso()
    resultado = calcular_cruces("acuifero", 7, 3, repo=repo, registrar_linaje=linaje.registrar)
    assert isinstance(resultado, ResultadoCruces)
    assert resultado.unidades == 1 and resultado.cruces == 4
    assert resultado.parciales == ()
    assert len(repo.guardados[11]) == 4


def test_cruces_guardados_con_su_metodo_y_proporcion() -> None:
    repo = _repo()
    linaje = LinajeFalso()
    calcular_cruces("acuifero", 7, 3, repo=repo, registrar_linaje=linaje.registrar)
    cruces = repo.guardados[11]
    por_territorio = {c.territorio_id: c for c in cruces}
    assert por_territorio[101].proporcion == Decimal("0.250000")
    assert por_territorio[101].metodo == "interseccion_area"
    assert por_territorio[102].proporcion == Decimal("0.750000")
    assert por_territorio[201].proporcion is None  # punto en polígono: no hay área que repartir
    assert por_territorio[201].metodo == "punto_en_poligono"
    assert por_territorio[202].metodo == "punto_en_poligono"
    assert linaje.registros == [("oro.unidad_espacial", 11, (3, 7))]  # las dos versiones, en linaje


def test_unidad_parcial_se_guarda_y_se_anota() -> None:
    repo = _repo()
    repo.intersecciones_por_unidad[11] = [(101, 40 * KM2, 100 * KM2)]  # el acuífero se sale del estado
    resultado = calcular_cruces("acuifero", 7, 3, repo=repo, registrar_linaje=LinajeFalso().registrar)
    assert resultado is not None and resultado.parciales == ("ACU-001",)
    assert repo.guardados[11][0].proporcion == Decimal("0.400000")


def test_suma_imposible_detiene_sin_escribir() -> None:
    repo = _repo()
    repo.intersecciones_por_unidad[11] = [(101, 60 * KM2, 100 * KM2), (102, 60 * KM2, 100 * KM2)]
    with pytest.raises(CrucesImposibles, match="suman"):
        calcular_cruces("acuifero", 7, 3, repo=repo, registrar_linaje=LinajeFalso().registrar)
    assert repo.guardados == {}


def test_sin_unidades_no_es_su_version() -> None:
    assert calcular_cruces("acuifero", 99, 3, repo=_repo(), registrar_linaje=LinajeFalso().registrar) is None


def test_version_que_no_es_marco_se_detiene() -> None:
    with pytest.raises(CrucesImposibles, match="Marco"):
        calcular_cruces("acuifero", 7, 99, repo=_repo(), registrar_linaje=LinajeFalso().registrar)


def test_tipo_desconocido_se_detiene() -> None:
    with pytest.raises(CrucesImposibles, match="tipo"):
        calcular_cruces("municipio", 7, 3, repo=_repo(), registrar_linaje=LinajeFalso().registrar)


def test_recalcular_por_marco_usa_la_ultima_version_de_cada_tipo() -> None:
    repo = _repo()
    repo.unidades_por_tipo[("cobertura_movil", 9)] = [UnidadCruce(12, "cobertura_movil", "COB-1", 9)]
    repo.ultimas["cobertura_movil"] = 9
    repo.intersecciones_por_unidad[12] = [(101, 50 * KM2, 100 * KM2), (102, 50 * KM2, 100 * KM2)]
    repo.localidades[12] = []
    resultado = calcular_cruces_marco(3, repo=repo, registrar_linaje=LinajeFalso().registrar)
    assert resultado is not None and resultado.unidades == 2 and resultado.cruces == 6
    assert set(repo.guardados) == {11, 12}


def test_recalcular_por_marco_sin_unidades_no_hace_nada() -> None:
    repo = RepoFalso(marcos={3})
    assert calcular_cruces_marco(3, repo=repo, registrar_linaje=LinajeFalso().registrar) is None


def test_recalcular_por_marco_con_version_que_no_es_marco_no_hace_nada() -> None:
    assert calcular_cruces_marco(99, repo=_repo(), registrar_linaje=LinajeFalso().registrar) is None

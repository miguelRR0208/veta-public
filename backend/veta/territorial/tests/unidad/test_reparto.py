"""Unidad: reparto del voto de las combinaciones (ADR-017) con casillas escritas a mano."""

from fractions import Fraction

import pytest

from veta.territorial.dominio.boleta import Opcion, leer_opcion
from veta.territorial.dominio.reparto import Reparto, RepartoInvalido, repartir


def _casilla(**votos: int) -> list[tuple[Opcion, int]]:
    """Columnas del acta como argumentos: `PAN_PRI=9` es la combinación PAN-PRI."""
    return [(leer_opcion(columna), cantidad) for columna, cantidad in votos.items()]


def _total(casilla: list[tuple[Opcion, int]]) -> int:
    return sum(cantidad for _, cantidad in casilla)


def test_proporcional_al_voto_propio() -> None:
    casilla = _casilla(PAN=60, PRI=30, PRD=10, PAN_PRI_PRD=20, PAN_PRI=9, NULOS=5)
    reparto = repartir(casilla)
    # PAN-PRI-PRD: 20 en proporción 60:30:10 → 12, 6, 2. PAN-PRI: 9 en proporción 60:30 → 6, 3.
    assert reparto.por_partido == {"pan": 78, "pri": 39, "prd": 12}
    assert reparto.otros == {"NULOS": 5}
    assert reparto.total() == _total(casilla) == 134


def test_sin_redondear() -> None:
    reparto = repartir(_casilla(PVEM=1, MORENA=2, PVEM_MORENA=1))
    assert reparto.por_partido == {"pvem": Fraction(4, 3), "morena": Fraction(8, 3)}
    assert reparto.total() == 4


def test_partes_iguales_si_nadie_tiene_voto_propio() -> None:
    reparto = repartir(_casilla(PT=0, NAZ=0, PES=0, PT_NAZ_PES=7, PAN=3))
    assert reparto.por_partido == {
        "pt": Fraction(7, 3),
        "naz": Fraction(7, 3),
        "pes": Fraction(7, 3),
        "pan": 3,
    }


def test_partido_sin_columna_en_la_casilla_no_recibe() -> None:
    """Celda vacía: el partido no compitió solo en esa demarcación; su voto propio cuenta como cero."""
    reparto = repartir(_casilla(MORENA=5, PVEM_MORENA=10))
    assert reparto.por_partido == {"morena": 15, "pvem": 0}


def test_regla_de_partes_iguales() -> None:
    reparto = repartir(_casilla(PAN=60, PRI=30, PRD=10, PAN_PRI_PRD=20), regla="iguales")
    tercio = Fraction(20, 3)
    assert reparto.por_partido == {"pan": 60 + tercio, "pri": 30 + tercio, "prd": 10 + tercio}
    assert reparto.total() == 120


def test_casilla_sin_votos() -> None:
    reparto = repartir(_casilla(PAN=0, PRI=0, PAN_PRI=0, NOREG=0, NULOS=0))
    assert reparto.por_partido == {"pan": 0, "pri": 0}
    assert reparto.otros == {"NOREG": 0, "NULOS": 0}
    assert reparto.total() == 0


def test_independientes_no_registrados_y_nulos_no_se_reparten() -> None:
    reparto = repartir(_casilla(PAN=4, CAND_IND_1=7, NOREG=1, NULOS=2))
    assert reparto.por_partido == {"pan": 4}
    assert reparto.otros == {"CAND_IND_1": 7, "NOREG": 1, "NULOS": 2}


@pytest.mark.parametrize(
    "votos",
    [
        {"PAN": 17, "PRI": 4, "PRD": 0, "PAN_PRI_PRD": 11, "PAN_PRI": 3, "PAN_PRD": 7, "PRI_PRD": 2},
        {"PT": 1, "PVEM": 1, "MORENA": 1, "NAZ": 0, "PT_PVEM_MORENA_NAZ": 13, "MORENA_NAZ": 5},
        {"PVEM": 0, "MORENA": 0, "PVEM_MORENA": 29, "NULOS": 3},
        {"PAN": 101, "PRI": 0, "PAN_PRI": 1},
    ],
)
@pytest.mark.parametrize("regla", ["proporcional", "iguales"])
def test_conserva_el_total(votos: dict[str, int], regla: str) -> None:
    casilla = _casilla(**votos)
    assert repartir(casilla, regla).total() == _total(casilla)


def test_suma_de_repartos() -> None:
    a = Reparto({"pan": Fraction(1, 3)}, {"NULOS": 1})
    b = Reparto({"pan": Fraction(2, 3), "pri": Fraction(5)}, {"NOREG": 2})
    assert a + b == Reparto({"pan": Fraction(1), "pri": Fraction(5)}, {"NULOS": 1, "NOREG": 2})


def test_regla_desconocida() -> None:
    with pytest.raises(RepartoInvalido):
        repartir(_casilla(PAN=1), regla="mayoria")


def test_votos_negativos() -> None:
    with pytest.raises(RepartoInvalido):
        repartir(_casilla(PAN=-1))

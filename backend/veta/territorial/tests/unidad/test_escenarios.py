"""Unidad: escenarios de alianza con transferencias (RF-M1-13).

Los esperados salen de los votos de cada caso.
"""

from fractions import Fraction

import pytest

from veta.territorial.dominio.escenarios import Escenario, EscenarioInvalido, evaluar, marcador
from veta.territorial.dominio.reparto import REGLAS
from veta.territorial.dominio.segmentacion import clave_bloque

VOTOS = {
    "a": Fraction(300),
    "b": Fraction(120),
    "x": Fraction(350),
    "y": Fraction(80),
    "CAND_IND_1": Fraction(40),
}


def test_con_transferencia_completa_suma_los_votos_de_sus_partidos() -> None:
    esc = Escenario(frozenset({"a", "b"}))
    r = evaluar(VOTOS, esc, ())
    assert r.votos_combinacion == VOTOS["a"] + VOTOS["b"]
    assert r.primer_rival == "x" and r.votos_primer_rival == VOTOS["x"]
    assert r.gana == (r.votos_combinacion > VOTOS["x"])


def test_con_transferencia_cero_un_partido_no_aporta() -> None:
    esc = Escenario(frozenset({"a", "b"}), {"b": Fraction(0)})
    assert evaluar(VOTOS, esc, ()).votos_combinacion == VOTOS["a"]


def test_una_transferencia_parcial_aporta_su_porcentaje() -> None:
    t = Fraction(70)
    esc = Escenario(frozenset({"a", "b"}), {"b": t})
    assert evaluar(VOTOS, esc, ()).votos_combinacion == VOTOS["a"] + VOTOS["b"] * t / 100


def test_los_rivales_se_agrupan_por_las_coaliciones_del_catalogo() -> None:
    coal = frozenset({"x", "y"})
    r = evaluar(VOTOS, Escenario(frozenset({"a", "b"})), (coal,))
    assert r.primer_rival == clave_bloque(coal)
    assert r.votos_primer_rival == VOTOS["x"] + VOTOS["y"]


def test_empate_no_es_ganar() -> None:
    votos = {"a": Fraction(10), "x": Fraction(10)}
    r = evaluar(votos, Escenario(frozenset({"a"})), ())
    assert not r.gana and r.margen_votos == 0


def test_sin_rivales_gana_con_cualquier_voto() -> None:
    r = evaluar({"a": Fraction(1)}, Escenario(frozenset({"a"})), ())
    assert r.gana and r.primer_rival is None


def test_la_marca_estimado_pasa_al_resultado() -> None:
    assert evaluar(VOTOS, Escenario(frozenset({"a"})), (), estimado=True).estimado


@pytest.mark.parametrize(
    ("partidos", "transferencias"),
    [
        (frozenset(), {}),
        (frozenset({"a"}), {"a": Fraction(101)}),
        (frozenset({"a"}), {"a": Fraction(-1)}),
        (frozenset({"a"}), {"b": Fraction(50)}),
    ],
)
def test_supuestos_fuera_de_rango_se_rechazan(
    partidos: frozenset[str], transferencias: dict[str, Fraction]
) -> None:
    with pytest.raises(EscenarioInvalido):
        Escenario(partidos, transferencias)


def test_la_regla_de_reparto_del_escenario_es_una_del_dominio() -> None:
    assert Escenario(frozenset({"a"})).reparto in REGLAS
    with pytest.raises(EscenarioInvalido):
        Escenario(frozenset({"a"}), reparto="otra")


def test_el_marcador_cuenta_donde_gana_y_donde_pierde() -> None:
    territorios = [
        {"a": Fraction(10), "x": Fraction(5)},
        {"a": Fraction(3), "x": Fraction(5)},
        {"a": Fraction(7), "x": Fraction(7)},
    ]
    resultados = [evaluar(v, Escenario(frozenset({"a"})), ()) for v in territorios]
    gana, pierde = marcador(resultados)
    assert gana == sum(1 for v in territorios if v["a"] > v["x"])
    assert pierde == len(territorios) - gana

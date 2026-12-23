"""Unidad: índice de prioridad, sus cuatro componentes y la afinidad temática (RF-M1-07; SRS, «Definiciones de
cálculo del Módulo 1»; ADR-024). Los esperados se calculan con los datos de cada caso, no se escriben a mano.
"""

from fractions import Fraction

import pytest

from veta.territorial.dominio.prioridad import (
    COMPONENTES,
    Componentes,
    PrioridadInvalida,
    afinidad,
    deficit_atencion,
    indice,
    necesidad,
    necesidad_por_grupo,
    oportunidad,
    percentiles,
    peso_electoral,
)

VALOR_SEGMENTO = {
    "disputa": Fraction(1),
    "recuperable": Fraction(4, 5),
    "base": Fraction(2, 5),
    "perdida": Fraction(1, 10),
}
VALOR_ATENCION = {
    "ignorado": Fraction(1),
    "solo_de_paso": Fraction(1, 2),
    "solo_de_palabra": Fraction(1, 2),
    "atendido": Fraction(0),
}
PESOS = {
    "oportunidad": Fraction(40),
    "peso_electoral": Fraction(25),
    "necesidad": Fraction(20),
    "quejas": Fraction(0),
    "deficit_atencion": Fraction(15),
}


def test_peso_electoral_es_la_proporcion_dividida_entre_la_mas_alta() -> None:
    listas = {"001": 100, "002": 400, "003": 250}
    pesos = peso_electoral(listas)
    total, mayor = sum(listas.values()), max(listas.values())
    for clave, lista in listas.items():
        assert pesos[clave] == Fraction(lista, total) / Fraction(mayor, total)
    assert max(pesos.values()) == 1


def test_peso_electoral_sin_lista_no_inventa() -> None:
    assert peso_electoral({}) == {}
    assert peso_electoral({"001": 0}) == {"001": Fraction(0)}


@pytest.mark.parametrize("sentido", ["mas_es_peor", "mas_es_mejor"])
def test_percentiles_orientados_por_el_sentido(sentido: str) -> None:
    valores = {"a": Fraction(1), "b": Fraction(3), "c": Fraction(2)}
    p = percentiles(valores, sentido)
    orden = sorted(valores, key=lambda k: valores[k])
    peor, mejor = (orden[-1], orden[0]) if sentido == "mas_es_peor" else (orden[0], orden[-1])
    assert p[peor] == 1 and p[mejor] == 0
    assert all(0 <= v <= 1 for v in p.values())


def test_percentiles_con_empates_dan_el_mismo_valor() -> None:
    valores = {"a": Fraction(1), "b": Fraction(1), "c": Fraction(5)}
    p = percentiles(valores, "mas_es_peor")
    assert p["a"] == p["b"] < p["c"]


def test_un_indicador_neutro_no_mide_necesidad() -> None:
    with pytest.raises(PrioridadInvalida):
        percentiles({"a": Fraction(1)}, "neutro")


def test_necesidad_es_el_promedio_y_se_marca_si_falta_mas_de_la_mitad() -> None:
    completos = {"i1": Fraction(1, 4), "i2": Fraction(3, 4)}
    valor, marcado = necesidad(completos)
    assert valor == sum(completos.values()) / len(completos) and not marcado
    faltan = {"i1": Fraction(1, 2), "i2": None, "i3": None}
    valor, marcado = necesidad(faltan)
    assert valor == Fraction(1, 2) and marcado
    assert necesidad({"i1": None}) == (None, True)
    assert necesidad({}) == (None, True)


def test_necesidad_por_grupo_promedia_los_indicadores_de_cada_tema() -> None:
    por_indicador = {"i1": Fraction(1, 5), "i2": Fraction(3, 5), "i3": Fraction(1)}
    grupos = {"i1": "agua", "i2": "agua", "i3": "seguridad"}
    r = necesidad_por_grupo(por_indicador, grupos)
    assert r == {"agua": (por_indicador["i1"] + por_indicador["i2"]) / 2, "seguridad": por_indicador["i3"]}


def test_oportunidad_y_deficit_salen_de_su_tabla_de_valores() -> None:
    for seg, valor in VALOR_SEGMENTO.items():
        assert oportunidad(seg, VALOR_SEGMENTO) == valor
    for cob, valor in VALOR_ATENCION.items():
        assert deficit_atencion(cob, VALOR_ATENCION) == valor
    assert oportunidad(None, VALOR_SEGMENTO) is None


def test_la_suma_ponderada_de_los_componentes_reproduce_el_indice() -> None:
    comp = Componentes(Fraction(4, 5), Fraction(1, 3), Fraction(1, 2), Fraction(1))
    valor = indice(comp, PESOS)
    assert valor == sum(PESOS[c] * getattr(comp, c) for c in COMPONENTES)
    assert 0 <= valor <= 100  # type: ignore[operator]


def test_los_extremos_del_indice_son_0_y_100() -> None:
    assert indice(Componentes(*[Fraction(1)] * 4), PESOS) == sum(PESOS.values())
    assert indice(Componentes(*[Fraction(0)] * 4), PESOS) == 0


def test_sin_un_componente_no_hay_indice() -> None:
    assert indice(Componentes(None, Fraction(1), Fraction(1), Fraction(1)), PESOS) is None
    assert Componentes(None, Fraction(1), None, Fraction(1)).faltantes() == ("oportunidad", "necesidad")


def test_afinidad_toma_los_temas_de_mayor_necesidad() -> None:
    por_tema = {
        "agua": Fraction(9, 10),
        "seguridad": Fraction(4, 5),
        "empleo": Fraction(1, 2),
        "campo": Fraction(1, 10),
    }
    n = 3
    principales = sorted(por_tema, key=lambda t: por_tema[t], reverse=True)[:n]
    con_propuesta = {principales[0], "campo"}
    a = afinidad(por_tema, con_propuesta, n, 0)
    assert a.temas == tuple(principales)
    assert a.cubiertos == (principales[0],)
    assert a.valor == Fraction(1, n)
    assert not a.debilidad


def test_afinidad_cero_es_debilidad() -> None:
    a = afinidad({"agua": Fraction(1), "seguridad": Fraction(1, 2)}, set(), 3, 0)
    assert a.valor == 0 and a.debilidad
    assert len(a.temas) == 2  # hay menos temas que los pedidos: la proporción es sobre los que hay


def test_afinidad_sin_temas_no_se_calcula() -> None:
    a = afinidad({}, {"agua"}, 3, 0)
    assert a.valor is None and not a.debilidad

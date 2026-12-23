"""Unidad: segmentación desde el punto de vista de la campaña (RF-G-04, RF-M1-07; SRS, «Definiciones de
cálculo del Módulo 1»; ADR-017, ADR-024, ADR-027).

Ningún valor esperado se escribe a mano: cada prueba arma sus votos a partir del margen de disputa y de las
cantidades del propio caso, y compara contra la cuenta hecha con esos mismos datos.
"""

from fractions import Fraction

import pytest

from veta.territorial.dominio.segmentacion import (
    BloquesInvalidos,
    Referencia,
    ResultadoReferencia,
    agrupar,
    combinar,
    segmentar,
)

MARGEN = Fraction(5)  # el valor por defecto se lee de la configuración en los casos de uso; aquí es un dato
TOTAL = Fraction(1000)


def _resultado(
    votos: dict[str, int], *, extra: int = 0, participacion: Fraction | None = None, estimado: bool = False
) -> ResultadoReferencia:
    """`extra` son votos nulos o no registrados: cuentan en la votación total pero no son de nadie."""
    v = {k: Fraction(x) for k, x in votos.items()}
    return ResultadoReferencia(v, sum(v.values(), Fraction(extra)), participacion, estimado)


def _una(votos: dict[str, int], **kw: object) -> list[Referencia]:
    return [Referencia(Fraction(1), _resultado(votos, **kw))]  # type: ignore[arg-type]


# --- Agrupar


def test_la_campana_suma_sus_partidos_y_los_rivales_se_agrupan_por_coalicion() -> None:
    votos = {"a": Fraction(10), "b": Fraction(5), "x": Fraction(7), "y": Fraction(3), "z": Fraction(4)}
    propios, rivales = agrupar(votos, frozenset({"a", "b"}), (frozenset({"x", "y"}),))
    assert propios == votos["a"] + votos["b"]
    assert rivales == {"x+y": votos["x"] + votos["y"], "z": votos["z"]}


def test_un_partido_de_la_campana_sale_de_la_coalicion_rival() -> None:
    votos = {"a": Fraction(10), "x": Fraction(7), "y": Fraction(3)}
    propios, rivales = agrupar(votos, frozenset({"a", "y"}), (frozenset({"x", "y"}),))
    assert propios == votos["a"] + votos["y"]
    assert rivales == {"x": votos["x"]}


def test_un_partido_en_dos_coaliciones_rivales_es_un_error() -> None:
    with pytest.raises(BloquesInvalidos):
        agrupar({}, frozenset({"a"}), (frozenset({"x", "y"}), frozenset({"y", "z"})))


# --- Combinar las elecciones de referencia


def test_actual_es_el_promedio_ponderado_y_el_mejor_es_el_maximo() -> None:
    pesos = (Fraction(60), Fraction(40))
    e1 = _resultado({"a": 300, "x": 500}, extra=200)
    e2 = _resultado({"a": 450, "x": 400}, extra=150)
    c = combinar([Referencia(pesos[0], e1), Referencia(pesos[1], e2)], frozenset({"a"}), ())
    assert c is not None
    p1, p2 = e1.votos["a"] / e1.votacion_total, e2.votos["a"] / e2.votacion_total
    assert c.porcentaje_actual == (pesos[0] * p1 + pesos[1] * p2) / sum(pesos)
    assert c.mejor_porcentaje_historico == max(p1, p2)
    assert c.primer_rival == "x"
    assert not c.incompleto and not c.estimado


def test_si_falta_una_eleccion_los_pesos_se_reparten_y_queda_marcado_incompleto() -> None:
    e2 = _resultado({"a": 450, "x": 400})
    c = combinar([Referencia(Fraction(60), None), Referencia(Fraction(40), e2)], frozenset({"a"}), ())
    assert c is not None
    assert c.porcentaje_actual == e2.votos["a"] / e2.votacion_total
    assert c.incompleto
    assert c.elecciones_usadas == 1


def test_sin_ninguna_eleccion_no_hay_resultado() -> None:
    assert combinar([Referencia(Fraction(1), None)], frozenset({"a"}), ()) is None
    assert combinar([Referencia(Fraction(1), _resultado({}))], frozenset({"a"}), ()) is None


def test_la_marca_estimado_se_hereda_de_cualquier_eleccion() -> None:
    refs = [
        Referencia(Fraction(60), _resultado({"a": 1, "x": 2}, estimado=True)),
        Referencia(Fraction(40), _resultado({"a": 2, "x": 1})),
    ]
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None and c.estimado
    s = segmentar(c, MARGEN, 100)
    assert s.combinado.estimado


def test_un_rival_que_no_compitio_en_una_eleccion_cuenta_cero_en_ella() -> None:
    e1 = _resultado({"a": 5, "x": 5})
    e2 = _resultado({"a": 5, "y": 5})
    c = combinar([Referencia(Fraction(1), e1), Referencia(Fraction(1), e2)], frozenset({"a"}), ())
    assert c is not None
    assert c.rivales["x"] == (e1.votos["x"] / e1.votacion_total) / 2


def test_la_participacion_se_pondera_solo_donde_hay_dato() -> None:
    part = Fraction(3, 5)
    refs = [
        Referencia(Fraction(60), _resultado({"a": 1, "x": 1}, participacion=part)),
        Referencia(Fraction(40), _resultado({"a": 1, "x": 1})),
    ]
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None and c.participacion == part


# --- Segmento y fronteras


def _con_margen(
    puntos: Fraction, *, mejor_extra: Fraction = Fraction(0)
) -> tuple[list[Referencia], Fraction]:
    """Votos de la campaña y del rival con un margen exacto de `puntos`, sobre una votación de TOTAL."""
    campana = TOTAL * Fraction(40, 100)
    rival = campana - puntos * TOTAL / 100
    otros = TOTAL - campana - rival
    votos = {"a": int(campana), "x": int(rival)}
    refs = [Referencia(Fraction(1), _resultado(votos, extra=int(otros)))]
    if mejor_extra:
        # Una segunda elección, con peso nulo, solo aporta el mejor histórico.
        mejor = campana + mejor_extra * TOTAL / 100
        refs.append(Referencia(Fraction(0), _resultado({"a": int(mejor), "x": int(TOTAL - mejor)})))
    return refs, puntos


@pytest.mark.parametrize("signo", [1, -1])
def test_un_margen_de_exactamente_el_de_disputa_es_disputa(signo: int) -> None:
    refs, puntos = _con_margen(signo * MARGEN)
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None
    s = segmentar(c, MARGEN, None)
    assert s.margen == puntos
    assert s.segmento == "disputa"


def test_ganar_por_mas_del_margen_es_base() -> None:
    refs, _ = _con_margen(MARGEN + Fraction(1, 10))
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None and segmentar(c, MARGEN, None).segmento == "base"


def test_perder_por_mas_del_margen_sin_votos_perdidos_que_alcancen_es_perdida() -> None:
    refs, _ = _con_margen(-(MARGEN + 1))
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None and segmentar(c, MARGEN, None).segmento == "perdida"


def test_los_votos_perdidos_que_cubren_la_brecha_hacen_recuperable() -> None:
    perdida = MARGEN + 1
    refs, _ = _con_margen(-perdida, mejor_extra=perdida)  # el mejor histórico cubre justo la brecha
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None
    s = segmentar(c, MARGEN, None)
    assert (
        c.mejor_porcentaje_historico - c.porcentaje_actual == c.porcentaje_primer_rival - c.porcentaje_actual
    )
    assert s.segmento == "recuperable"


def test_votos_brecha_y_abstencion_se_expresan_sobre_la_lista_nominal() -> None:
    lista = 2000
    part = Fraction(11, 20)
    refs = [
        Referencia(Fraction(60), _resultado({"a": 300, "x": 450}, extra=50, participacion=part)),
        Referencia(Fraction(0), _resultado({"a": 500, "x": 300})),
    ]
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None
    s = segmentar(c, MARGEN, lista)
    assert s.votos_perdidos == (c.mejor_porcentaje_historico - c.porcentaje_actual) * lista
    assert s.brecha_para_ganar == (c.porcentaje_primer_rival - c.porcentaje_actual) * lista
    assert s.abstencion == (1 - part) * lista


def test_quien_va_primero_no_tiene_brecha() -> None:
    refs, _ = _con_margen(MARGEN * 2)
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None and segmentar(c, MARGEN, 100).brecha_para_ganar == 0


def test_sin_lista_nominal_no_hay_votos_pero_si_segmento() -> None:
    refs, _ = _con_margen(-MARGEN * 2)
    c = combinar(refs, frozenset({"a"}), ())
    assert c is not None
    s = segmentar(c, MARGEN, None)
    assert s.votos_perdidos is None and s.brecha_para_ganar is None and s.abstencion is None
    assert s.segmento == "perdida"


def test_dos_campanas_con_partidos_distintos_segmentan_distinto_los_mismos_datos() -> None:
    refs, _ = _con_margen(MARGEN * 2)
    para_a = combinar(refs, frozenset({"a"}), ())
    para_x = combinar(refs, frozenset({"x"}), ())
    assert para_a is not None and para_x is not None
    assert segmentar(para_a, MARGEN, None).segmento == "base"
    assert segmentar(para_x, MARGEN, None).segmento != "base"

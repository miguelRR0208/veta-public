"""Unidad: componente «quejas publicadas» de la prioridad (E11, decisión del 12 nov)."""

from fractions import Fraction

from veta.territorial.dominio import prioridad as dp


def test_quejas_es_la_proporcion_del_que_mas_tiene() -> None:
    docs = {"32010": 4, "32017": 1}
    municipios = ["32010", "32017", "32034"]
    mayor = max(docs.values())
    assert dp.quejas(docs, municipios) == {m: Fraction(docs.get(m, 0), mayor) for m in municipios}
    assert dp.quejas({}, municipios) == {m: Fraction(0) for m in municipios}


def test_las_quejas_nunca_faltan_y_con_peso_cero_no_mueven_el_indice() -> None:
    base = dp.Componentes(Fraction(1), Fraction(1, 2), Fraction(1, 4), Fraction(1))
    assert base.quejas == 0 and base.faltantes() == ()
    pesos = {"oportunidad": Fraction(40), "peso_electoral": Fraction(25), "necesidad": Fraction(20),
             "deficit_atencion": Fraction(15), "quejas": Fraction(0)}  # fmt: skip
    con_quejas = dp.Componentes(Fraction(1), Fraction(1, 2), Fraction(1, 4), Fraction(1), Fraction(1))
    assert dp.indice(base, pesos) == dp.indice(con_quejas, pesos)
    pesos_con = {**pesos, "oportunidad": Fraction(30), "quejas": Fraction(10)}
    esperado = sum(pesos_con[c] * getattr(con_quejas, c) for c in dp.COMPONENTES)
    assert dp.indice(con_quejas, pesos_con) == esperado

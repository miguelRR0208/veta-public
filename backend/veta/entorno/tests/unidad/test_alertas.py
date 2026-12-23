"""Unidad: regla de alerta de ADR-019 (E9, sesión 1; RF-M3-03, RF-G-05).

Una semana (lunes a domingo, por fecha de publicación) alerta cuando su conteo es al menos `umbral` veces el
promedio de las `semanas_previas` anteriores y llega al mínimo absoluto. Por municipio se cuenta en bloques
de `semanas_municipio` semanas. Los valores esperados se calculan con los datos de la prueba.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from veta.entorno.dominio import alertas as a
from veta.entorno.dominio.conversacion import Mencion

SEMANA = date(2026, 10, 19)  # lunes de la semana evaluada
REGLA = a.ReglaAlerta(umbral=Decimal(2), semanas_previas=2, minimo=3, semanas_municipio=4)
_n = iter(range(10_000))


def _m(semana: date, **cambios: object) -> Mencion:
    n = next(_n)
    base: dict[str, object] = {
        "clave": f"a-{n:04d}",
        "actor": "ana",
        "tipo": "vision",
        "tema": "agua",
        "concrecion": "idea_general",
        "fecha": semana,
        "documento": f"d-{n:04d}",
        "fuente": "prensa",
        "medio_propio": False,
    }
    base.update(cambios)
    return Mencion(**base)  # type: ignore[arg-type]


def _semanas(conteos: list[int], **cambios: object) -> list[Mencion]:
    """`conteos` de la más antigua a la evaluada (la última es SEMANA)."""
    inicio = SEMANA - timedelta(weeks=len(conteos) - 1)
    return [_m(inicio + timedelta(weeks=i), **cambios) for i, n in enumerate(conteos) for _ in range(n)]


def _estatal(alertas: list[a.Alerta], dimension: str, sujeto: str) -> a.Alerta | None:
    return next(
        (x for x in alertas if x.alcance == "estatal" and x.dimension == dimension and x.sujeto == sujeto),
        None,
    )


def test_ultima_semana_cerrada_es_la_anterior_a_la_que_corre() -> None:
    for dias in range(7):
        assert a.ultima_semana_cerrada(SEMANA + timedelta(weeks=1, days=dias)) == SEMANA


def test_el_doble_del_promedio_dispara_y_uno_menos_no() -> None:
    previos = [4, 6]
    doble = int(REGLA.umbral * Decimal(sum(previos)) / len(previos))
    alerta = _estatal(a.evaluar(_semanas([*previos, doble]), SEMANA, REGLA), "actor", "ana")
    assert alerta is not None
    assert (alerta.conteo, alerta.previos, alerta.promedio) == (
        doble,
        tuple(previos),
        Decimal(sum(previos)) / 2,
    )
    assert (alerta.inicio, alerta.fin) == (SEMANA, SEMANA + timedelta(days=6))
    assert _estatal(a.evaluar(_semanas([*previos, doble - 1]), SEMANA, REGLA), "actor", "ana") is None


def test_cambiar_el_umbral_cambia_el_resultado() -> None:
    menciones = _semanas([4, 6, 8])
    assert _estatal(a.evaluar(menciones, SEMANA, REGLA), "actor", "ana") is None
    flojo = a.ReglaAlerta(umbral=Decimal("1.5"), semanas_previas=2, minimo=3, semanas_municipio=4)
    assert _estatal(a.evaluar(menciones, SEMANA, flojo), "actor", "ana") is not None


def test_conteos_bajos_necesitan_el_minimo_absoluto() -> None:
    menciones = _semanas([0, 0, REGLA.minimo - 1])
    assert _estatal(a.evaluar(menciones, SEMANA, REGLA), "actor", "ana") is None
    sin_minimo = a.ReglaAlerta(umbral=Decimal(2), semanas_previas=2, minimo=0, semanas_municipio=4)
    alerta = _estatal(a.evaluar(menciones, SEMANA, sin_minimo), "actor", "ana")
    assert alerta is not None and alerta.promedio == 0


def test_una_semana_sin_menciones_nunca_alerta() -> None:
    sin_minimo = a.ReglaAlerta(umbral=Decimal(2), semanas_previas=2, minimo=0, semanas_municipio=4)
    assert a.evaluar(_semanas([0, 0, 0]), SEMANA, sin_minimo) == []


def test_la_alerta_lleva_los_absolutos_los_documentos_y_el_medio_propio_aparte() -> None:
    menciones = _semanas([1, 1]) + [_m(SEMANA, medio_propio=True) for _ in range(2)] + _semanas([0, 0, 3])
    alerta = _estatal(a.evaluar(menciones, SEMANA, REGLA), "actor", "ana")
    de_la_semana = [m for m in menciones if m.fecha == SEMANA]
    assert alerta is not None
    assert alerta.conteo == len(de_la_semana)
    assert alerta.medio_propio == sum(m.medio_propio for m in de_la_semana)
    assert alerta.claves == tuple(sorted(m.clave for m in de_la_semana))
    assert alerta.documentos == tuple(sorted({m.documento for m in de_la_semana}))


def test_alerta_por_tema_y_por_lo_que_dicen_de_un_actor() -> None:
    menciones = _semanas([0, 0, 4], actor="beto", tema="campo", sobre=("ana",))
    alertas = a.evaluar(menciones, SEMANA, REGLA)
    assert _estatal(alertas, "tema", "campo") is not None
    assert _estatal(alertas, "sobre", "ana") is not None
    assert _estatal(alertas, "actor", "beto") is not None
    assert _estatal(alertas, "sobre", "beto") is None


@pytest.mark.parametrize("semanas", [1, 4])
def test_por_municipio_se_cuenta_en_bloques_de_semanas(semanas: int) -> None:
    regla = a.ReglaAlerta(umbral=Decimal(2), semanas_previas=2, minimo=3, semanas_municipio=semanas)
    bloque = timedelta(weeks=semanas)
    inicio = SEMANA - bloque + timedelta(weeks=1)
    # Un municipio con una mención por bloque previo y 3 repartidas en el bloque evaluado.
    previas = [_m(inicio - bloque * k, municipios=("32010",)) for k in (1, 2)]
    actuales = [_m(inicio + timedelta(weeks=i % semanas), municipios=("32010",)) for i in range(3)]
    alertas = [x for x in a.evaluar(previas + actuales, SEMANA, regla) if x.alcance == "municipal"]
    tema = next(x for x in alertas if x.dimension == "tema" and x.sujeto == "agua")
    assert tema.cvegeo == "32010" and tema.conteo == len(actuales) and tema.previos == (1, 1)
    assert (tema.inicio, tema.fin) == (inicio, SEMANA + timedelta(days=6))


def test_la_regla_valida_sus_parametros() -> None:
    with pytest.raises(ValueError):
        a.ReglaAlerta(umbral=Decimal(0), semanas_previas=2, minimo=3, semanas_municipio=4)
    with pytest.raises(ValueError):
        a.ReglaAlerta(umbral=Decimal(2), semanas_previas=0, minimo=3, semanas_municipio=4)
    with pytest.raises(ValueError):
        a.ReglaAlerta(umbral=Decimal(2), semanas_previas=2, minimo=-1, semanas_municipio=4)
    with pytest.raises(ValueError):
        a.ReglaAlerta(umbral=Decimal(2), semanas_previas=2, minimo=3, semanas_municipio=0)

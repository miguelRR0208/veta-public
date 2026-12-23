"""Volumen de notas sin captura (C-38): conteos por semana y picos. Datos sintéticos."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from veta.entorno.dominio import volumen
from veta.entorno.dominio.volumen import Nota, ReglaPico

HOY = date(2026, 11, 18)  # miércoles; la semana en curso empieza el lunes 16
EN_CURSO = date(2026, 11, 16)


def _notas(
    lunes: date,
    n: int,
    *,
    actor: str | None = None,
    par: tuple[str, str] | None = None,
    medio: str = "Diario Uno",
    propio: bool = False,
    prefijo: str = "",
) -> list[Nota]:
    return [
        Nota(
            doc_id=f"{prefijo}{lunes.isoformat()}-{actor}-{par}-{medio}-{i}",
            fecha=lunes + timedelta(days=i % 7),
            medio=medio,
            medio_propio=propio,
            actores=frozenset([actor] if actor else []),
            temas_municipios=frozenset([par] if par else []),
        )
        for i in range(n)
    ]


def _semana(k: int) -> date:
    """Lunes de `k` semanas antes de la semana en curso."""
    return EN_CURSO - timedelta(weeks=k)


def test_semanas_mostradas_terminan_en_la_semana_en_curso() -> None:
    v = volumen.calcular([], HOY, semanas=4)
    assert v.semanas == (_semana(3), _semana(2), _semana(1), EN_CURSO)
    assert (v.desde, v.hasta, v.en_curso) == (_semana(3), date(2026, 11, 22), EN_CURSO)
    assert v.total.notas == 0 and len(v.total.semanas) == 4
    assert v.por_actor == () and v.picos == () and v.cobertura_desde is None
    assert v.ultima_cerrada.semana == _semana(1) and v.ultima_cerrada.tema is None


def test_cuenta_por_actor_tema_municipio_y_medio_con_el_medio_propio_aparte() -> None:
    notas = [
        *_notas(_semana(1), 3, actor="actor_a", par=("agua", "32010")),
        *_notas(_semana(1), 2, actor="actor_a", medio="Medio P", propio=True),
        *_notas(_semana(2), 4, par=("seguridad", "32056")),
        *_notas(EN_CURSO, 1, actor="actor_b"),
    ]
    # Una nota que encontraron dos búsquedas cuenta una vez en el total y una en cada dimensión.
    doble = Nota(
        "doble",
        _semana(1),
        "Diario Dos",
        False,
        frozenset({"actor_a", "actor_b"}),
        frozenset({("agua", "32010"), ("agua", "32056")}),
    )
    v = volumen.calcular([*notas, doble, doble], HOY, semanas=4)
    assert v.total.notas == len(notas) + 1 and v.total.medio_propio == 2
    assert [c.notas for c in v.total.semanas] == [0, 4, 6, 1]
    assert v.notas_en_curso == 1
    a, b = v.por_actor
    assert (a.clave, a.notas, a.medio_propio) == ("actor_a", 6, 2)
    assert (b.clave, b.notas) == ("actor_b", 2)
    assert {s.clave: s.notas for s in v.por_tema} == {"agua": 4, "seguridad": 4}
    assert {s.clave: s.notas for s in v.por_municipio} == {"32010": 4, "32056": 5}
    assert [(m.medio, m.medio_propio, m.notas) for m in v.medios] == [
        ("Diario Uno", False, 8),
        ("Medio P", True, 2),
        ("Diario Dos", False, 1),
    ]
    assert [(c.tema, c.cvegeo, c.notas) for c in v.tema_municipio] == [
        ("agua", "32010", 4),
        ("seguridad", "32056", 4),
        ("agua", "32056", 1),
    ]
    r = v.ultima_cerrada
    assert (r.semana, r.fin, r.notas, r.medio_propio) == (_semana(1), _semana(1) + timedelta(days=6), 6, 2)
    assert (r.tema, r.tema_notas) == ("agua", 4)


def test_pico_al_doble_del_promedio_de_las_dos_semanas_anteriores() -> None:
    notas = [
        *_notas(_semana(4), 6, actor="actor_a"),
        *_notas(_semana(3), 4, actor="actor_a"),
        *_notas(_semana(2), 10, actor="actor_a"),  # promedio 5 → 10 es justo el doble: pico
        *_notas(_semana(1), 13, actor="actor_a"),  # promedio 7 → 13 no llega a 14
    ]
    v = volumen.calcular(notas, HOY, semanas=4)
    pico = next(p for p in v.picos if p.dimension == "actor")
    assert (pico.clave, pico.semana, pico.notas, pico.previos) == ("actor_a", _semana(2), 10, (6, 4))
    assert pico.promedio == Decimal(5)
    assert [c.pico for c in v.por_actor[0].semanas] == [False, True, False, False]
    assert {p.dimension for p in v.picos} == {"actor"}  # el total no da picos


def test_sin_el_minimo_de_notas_no_hay_pico() -> None:
    base = [*_notas(_semana(5), 5, actor="actor_b"), *_notas(_semana(4), 5, actor="actor_b")]
    previas = [
        *_notas(_semana(4), 5, actor="actor_a", prefijo="p"),
        *_notas(_semana(3), 1, actor="actor_a", prefijo="p"),
        *_notas(_semana(2), 1, actor="actor_a", prefijo="p"),
    ]
    pocas = [*base, *previas, *_notas(_semana(1), 4, actor="actor_a")]  # 4 contra 1 y 1, menos del mínimo
    assert [p for p in volumen.calcular(pocas, HOY).picos if p.clave == "actor_a"] == []
    justas = [*base, *previas, *_notas(_semana(1), 5, actor="actor_a")]
    assert [p.semana for p in volumen.calcular(justas, HOY).picos if p.clave == "actor_a"] == [_semana(1)]
    assert volumen.calcular(justas, HOY, regla=ReglaPico(minimo=6)).picos == ()


def test_el_arranque_de_la_recoleccion_no_es_un_pico() -> None:
    """Antes de la cobertura un cero es «no se había buscado»: la primera semana y la siguiente no alertan."""
    suelta = _notas(_semana(7), 1, actor="actor_a")  # una nota vieja suelta no abre la cobertura
    notas = [*suelta, *_notas(_semana(3), 20, actor="actor_a"), *_notas(_semana(2), 20, actor="actor_a")]
    v = volumen.calcular(notas, HOY)
    assert v.cobertura_desde == _semana(3) and v.picos == ()
    v = volumen.calcular([*notas, *_notas(_semana(1), 40, actor="actor_a")], HOY)
    assert {(p.dimension, p.semana) for p in v.picos} == {("actor", _semana(1))}


def test_una_busqueda_que_empieza_a_correr_no_hace_pico() -> None:
    """El tema llega con búsquedas nuevas: 0, 0 y luego 30 es el arranque de esas búsquedas, no un pico."""
    viejas = [n for k in (5, 4, 3, 2, 1) for n in _notas(_semana(k), 10, actor="actor_a", prefijo=f"v{k}")]
    tema = [n for k in (2, 1) for n in _notas(_semana(k), 30, par=("agua", "32010"), prefijo=f"t{k}")]
    v = volumen.calcular([*viejas, *tema], HOY)
    assert [p for p in v.picos if p.dimension in ("tema", "municipio")] == []
    tarde = _notas(_semana(0), 1, par=("agua", "32010"))  # la semana en curso nunca cuenta
    assert volumen.calcular([*viejas, *tema, *tarde], HOY).picos == ()


def test_el_medio_propio_no_hace_pico_y_la_semana_en_curso_tampoco() -> None:
    base = [*_notas(_semana(4), 6, actor="actor_a"), *_notas(_semana(3), 6, actor="actor_a")]
    propias = _notas(_semana(1), 30, actor="actor_a", medio="Medio P", propio=True)
    en_curso = _notas(EN_CURSO, 30, actor="actor_a", prefijo="c")
    v = volumen.calcular([*base, *propias, *en_curso], HOY)
    assert v.picos == ()
    ultima_cerrada, actual = v.por_actor[0].semanas[-2:]
    assert (ultima_cerrada.notas, ultima_cerrada.medio_propio, ultima_cerrada.independientes) == (30, 30, 0)
    assert actual.notas == 30 and actual.pico is False


def test_semanas_fuera_de_rango_y_reglas_invalidas() -> None:
    for semanas in (volumen.SEMANAS_MINIMO - 1, volumen.SEMANAS_MAXIMO + 1):
        with pytest.raises(ValueError, match="semanas"):
            volumen.calcular([], HOY, semanas=semanas)
    for regla in ({"umbral": Decimal(0)}, {"semanas_previas": 0}, {"minimo": 0}):
        with pytest.raises(ValueError):
            ReglaPico(**regla)  # type: ignore[arg-type]

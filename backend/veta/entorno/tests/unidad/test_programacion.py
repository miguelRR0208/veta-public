"""Cuándo toca la recolección semanal de una campaña y qué rango cubre (E10, sesión 3)."""

from datetime import UTC, date, datetime, time, timedelta

from veta.entorno.dominio import programacion

LUNES_5 = datetime(2026, 11, 9, 5, 0, tzinfo=UTC)  # el 9 nov 2026 es lunes


def test_la_fecha_de_prueba_es_lunes() -> None:
    assert LUNES_5.weekday() == 0


def test_ultimo_momento_es_el_lunes_mas_reciente_que_ya_paso() -> None:
    assert programacion.ultimo_momento(0, time(5), LUNES_5) == LUNES_5
    antes = LUNES_5 - timedelta(minutes=1)
    assert programacion.ultimo_momento(0, time(5), antes) == LUNES_5 - timedelta(days=7)
    assert programacion.ultimo_momento(0, time(5), LUNES_5 + timedelta(days=3)) == LUNES_5


def test_toca_una_vez_por_semana() -> None:
    assert programacion.toca(0, time(5), None, LUNES_5)
    assert not programacion.toca(0, time(5), LUNES_5, LUNES_5 + timedelta(hours=1))
    corrida = LUNES_5 + timedelta(minutes=5)
    assert not programacion.toca(0, time(5), corrida, LUNES_5 + timedelta(days=6))
    assert programacion.toca(0, time(5), corrida, LUNES_5 + timedelta(days=7))


def test_rango_con_traslape_y_sin_repetir_lo_de_otra_campana() -> None:
    hoy = LUNES_5.date()
    hasta = hoy + timedelta(days=1)
    assert programacion.rango(None, 2, hoy, 7, None) == (hasta - timedelta(days=7), hasta)
    anterior = hoy - timedelta(days=6)
    assert programacion.rango(anterior, 2, hoy, 7, None) == (anterior - timedelta(days=2), hasta)
    otra = hoy - timedelta(days=1)
    assert programacion.rango(anterior, 2, hoy, 7, otra) == (otra - timedelta(days=2), hasta)
    assert programacion.rango(anterior, 2, hoy, 7, hasta) is None
    dia = date(2026, 1, 1)
    assert programacion.rango(dia, 0, dia, 7, None) == (dia, dia + timedelta(days=1))


def test_una_corrida_sin_consultas_o_con_todas_fallidas_no_es_valida() -> None:
    """C-34: el 9 nov 2026 una corrida sin búsquedas dio su rango por buscado."""
    assert not programacion.corrida_valida(0, 0)
    assert not programacion.corrida_valida(4, 4)
    assert programacion.corrida_valida(4, 3)
    assert programacion.corrida_valida(1, 0)


def test_la_proxima_corrida_es_el_siguiente_lunes_o_ya_si_se_perdio() -> None:
    """C-36: lo que la SPA dice como «próxima búsqueda automática»."""
    corrida = LUNES_5 + timedelta(minutes=10)
    assert programacion.proxima(0, time(5), corrida, LUNES_5 + timedelta(days=2)) == LUNES_5 + timedelta(
        days=7
    )
    ahora = LUNES_5 + timedelta(hours=3)
    assert programacion.proxima(0, time(5), None, ahora) == ahora


def test_el_rango_sugerido_empieza_donde_termino_la_ultima_y_llega_a_hoy() -> None:
    hoy = date(2026, 11, 15)
    assert programacion.rango_sugerido(date(2026, 11, 10), 2, hoy, 7) == (
        date(2026, 11, 8),
        date(2026, 11, 16),
    )
    assert programacion.rango_sugerido(None, 2, hoy, 7) == (date(2026, 11, 9), date(2026, 11, 16))
    # Ya cubierto hasta hoy: la última semana.
    assert programacion.rango_sugerido(date(2026, 11, 16), 2, hoy, 7) == (
        date(2026, 11, 9),
        date(2026, 11, 16),
    )


def test_el_rango_a_mano_tiene_las_reglas_del_panel() -> None:
    assert programacion.validar_rango_manual(date(2026, 11, 1), date(2026, 11, 18)) == []
    assert programacion.validar_rango_manual(date(2026, 11, 18), date(2026, 11, 1))
    assert programacion.validar_rango_manual(date(2025, 1, 1), date(2026, 11, 18))

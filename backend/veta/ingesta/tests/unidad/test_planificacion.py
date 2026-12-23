"""Unidad: planificación de revisiones (E6, sesión 1).

- Periodos por ritmo (D-02), con meses que no tienen el mismo día.
- Publicación esperada, retraso y próxima revisión.
- Reintentos con espera creciente y tope de intentos.
- Detección de cambios sin descargar: ETag, Last-Modified, `metadata_modified` o fecha del último dato.
"""

from datetime import UTC, date, datetime, timedelta

import pytest

from veta.ingesta.dominio import planificacion as p


@pytest.mark.parametrize(
    ("ritmo", "inicio", "esperado"),
    [
        ("mensual", date(2026, 1, 31), date(2026, 2, 28)),
        ("trimestral", date(2025, 12, 31), date(2026, 3, 31)),
        ("anual", date(2024, 2, 29), date(2025, 2, 28)),
        ("quinquenal", date(2020, 3, 15), date(2025, 3, 15)),
        ("semanal", date(2026, 11, 1), date(2026, 11, 8)),
        ("quincenal", date(2026, 11, 1), date(2026, 11, 16)),
    ],
)
def test_sumar_periodo(ritmo: str, inicio: date, esperado: date) -> None:
    assert p.sumar_periodo(inicio, ritmo) == esperado


def test_ritmos_sin_periodo_no_se_revisan_solos() -> None:
    assert p.sumar_periodo(date(2026, 1, 1), "por_eleccion") is None
    assert p.dias_entre_revisiones("por_evento", None) is None
    assert p.proxima_revision(datetime(2026, 11, 6, tzinfo=UTC), "por_eleccion", None, None, None) is None


def test_dias_por_defecto_y_configurados() -> None:
    assert p.dias_entre_revisiones("mensual", None) == p.DIAS_REVISION_POR_DEFECTO["mensual"]
    assert p.dias_entre_revisiones("mensual", 2) == 2


def test_publicacion_esperada_y_retraso() -> None:
    corte = date(2026, 9, 30)
    esperada = p.publicacion_esperada("mensual", corte, 20)
    siguiente = p.sumar_periodo(corte, "mensual")
    assert siguiente is not None
    assert esperada == siguiente + timedelta(days=20)
    assert esperada is not None
    tolerancia = 5
    limite = esperada + timedelta(days=tolerancia)
    assert p.dias_de_retraso(limite, "mensual", corte, 20, tolerancia) is None
    assert p.dias_de_retraso(limite + timedelta(days=3), "mensual", corte, 20, tolerancia) == 3
    assert p.dias_de_retraso(limite, "mensual", None, 20, tolerancia) is None


def test_proxima_revision() -> None:
    ahora = datetime(2026, 11, 6, 10, tzinfo=UTC)
    # Sin revisión previa: se revisa ya.
    assert p.proxima_revision(ahora, "mensual", None, None, None) == ahora
    ultima = datetime(2026, 11, 1, 8, tzinfo=UTC)
    dias = p.DIAS_REVISION_POR_DEFECTO["mensual"]
    assert p.proxima_revision(ahora, "mensual", ultima, None, None) == ultima + timedelta(days=dias)
    # La publicación esperada adelanta la revisión si cae antes.
    esperada = ultima.date() + timedelta(days=2)
    assert p.proxima_revision(ahora, "mensual", ultima, None, esperada) == datetime(
        esperada.year, esperada.month, esperada.day, tzinfo=UTC
    )
    # Una publicación esperada ya pasada no adelanta nada.
    assert p.proxima_revision(ahora, "mensual", ultima, None, ultima.date()) == ultima + timedelta(days=dias)


def test_reintentos_con_espera_creciente() -> None:
    esperas = [p.espera_reintento(n) for n in (1, 2, 3)]
    base = timedelta(minutes=p.ESPERA_BASE_MINUTOS)
    assert esperas == [base, base * p.FACTOR_ESPERA, base * p.FACTOR_ESPERA**2]

    primera = p.tras_fallo(0, p.MAX_INTENTOS)
    assert (primera.intentos, primera.agotado, primera.espera) == (1, False, esperas[0])
    ultima = p.tras_fallo(p.MAX_INTENTOS - 1, p.MAX_INTENTOS)
    assert (ultima.intentos, ultima.agotado, ultima.espera) == (p.MAX_INTENTOS, True, None)


def test_detectar_cambio_por_criterio() -> None:
    lm = datetime(2026, 10, 1, tzinfo=UTC)
    h = p.Huella
    assert p.detectar_cambio(None, h(etag='"a"')) == p.Cambio(True, "sin_referencia")
    assert p.detectar_cambio(h(etag='"a"'), h(etag='W/"a"')) == p.Cambio(False, "etag")
    assert p.detectar_cambio(h(etag='"a"'), h(etag='"b"')) == p.Cambio(True, "etag")
    assert p.detectar_cambio(h(last_modified=lm), h(last_modified=lm)) == p.Cambio(False, "last_modified")
    assert p.detectar_cambio(h(last_modified=lm), h(last_modified=lm + timedelta(hours=1))).hay_cambio
    assert p.detectar_cambio(h(metadata_modified=lm), h(metadata_modified=lm)) == p.Cambio(
        False, "metadata_modified"
    )
    assert p.detectar_cambio(h(ultimo_dato=date(2026, 9, 1)), h(ultimo_dato=date(2026, 10, 1))) == p.Cambio(
        True, "ultimo_dato"
    )
    # Sin nada comparable se descarga; bronce descarta lo repetido por su huella.
    assert p.detectar_cambio(h(etag='"a"'), h(last_modified=lm)) == p.Cambio(True, "sin_referencia")


def test_mecanismos_automaticos() -> None:
    assert {
        m for m in ("M-01", "M-02", "M-03", "M-04", "M-05", "M-06", "M-07", "M-08") if p.es_automatico(m)
    } == {
        "M-01",
        "M-02",
        "M-03",
        "M-04",
        "M-05",
    }

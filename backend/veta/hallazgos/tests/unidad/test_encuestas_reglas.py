"""9 dic 2026: casas que no coinciden (R-14) y tendencia en la misma casa (R-15). Dominio puro, sintéticos."""

from datetime import date, timedelta
from decimal import Decimal

from veta.hallazgos.dominio.encuestas import IntencionEncuesta, casas_no_coinciden, tendencias_misma_casa
from veta.hallazgos.dominio.hallazgo import numeros_sin_sustento

HOY = date(2026, 12, 9)
DESDE = HOY - timedelta(days=90)
IDS = {"Actor A": 1, "Actor B": 2, "Actor C": 3}


def _x(
    casa: str,
    encuesta: str,
    fecha: date,
    valores: dict[str, str],
    *,
    escenario: str = "base",
    margen: str | None = "3",
    metrica: str = "intencion_bruta",
) -> list[IntencionEncuesta]:
    n = abs(hash(encuesta)) % 10_000
    return [
        IntencionEncuesta(
            n,
            encuesta,
            casa,
            fecha,
            Decimal(margen) if margen else None,
            False,
            escenario,
            escenario.title(),
            metrica,
            actor,
            IDS.get(actor),
            actor != "No sabe",
            Decimal(v),
        )
        for actor, v in valores.items()
    ]


def _correr14(xs: list[IntencionEncuesta]):  # type: ignore[no-untyped-def]
    return casas_no_coinciden(xs, desde=DESDE, hoy=HOY, dias=30)


def test_casas_no_coinciden_con_ventaja_por_encima_del_margen() -> None:
    xs = [
        *_x("Casa 1", "c1", date(2026, 11, 1), {"Actor A": "35", "Actor B": "25", "No sabe": "40"}),
        *_x("Casa 2", "c2", date(2026, 11, 5), {"Actor B": "33", "Actor A": "24"}),
        *_x("Casa 3", "c3", date(2026, 11, 7), {"Actor B": "30", "Actor A": "29"}),  # dentro del margen
        *_x("Casa 4", "c4", date(2026, 11, 8), {"Actor A": "40", "Actor C": "20"}, margen=None),  # sin margen
    ]
    [h] = _correr14(xs)
    assert h.tipo == "casas_no_coinciden" and h.clave_regla == "casas_no_coinciden:intencion_bruta"
    assert "Actor A en Casa 1 (2026-11-01)" in h.oracion and "Actor B en Casa 2 (2026-11-05)" in h.oracion
    assert "Casa 3" not in h.oracion and "Casa 4" not in h.oracion and "No sabe" not in h.oracion
    assert numeros_sin_sustento(h.oracion, h.valores) == []
    assert {f["motivo"] for f in h.datos["fuera"]} == {"ventaja dentro del margen", "sin margen publicado"}
    assert set(h.actores) == {1, 2} and {e.clave for e in h.evidencia} == {"c1", "c2"}


def test_casas_no_coinciden_usa_la_entrega_mas_reciente_y_la_ventana() -> None:
    xs = [
        *_x("Casa 1", "c1-vieja", date(2026, 10, 1), {"Actor B": "35", "Actor A": "25"}),
        *_x("Casa 1", "c1-nueva", date(2026, 11, 1), {"Actor A": "35", "Actor B": "25"}),
        *_x("Casa 2", "c2", date(2026, 11, 5), {"Actor A": "33", "Actor B": "24"}),
        *_x("Casa 3", "c3", date(2026, 6, 1), {"Actor B": "40", "Actor A": "20"}),  # fuera de la ventana
    ]
    assert _correr14(xs) == []  # todas las lecturas vigentes ponen primero a Actor A


def test_casas_no_coinciden_nombra_el_escenario_si_la_encuesta_tiene_varios() -> None:
    xs = [
        *_x("Casa 1", "c1", date(2026, 11, 1), {"Actor A": "35", "Actor B": "25"}, escenario="con_c"),
        *_x("Casa 1", "c1", date(2026, 11, 1), {"Actor B": "35", "Actor A": "25"}, escenario="sin_c"),
    ]
    [h] = _correr14(xs)
    assert "Casa 1 (2026-11-01, «Con_C»)" in h.oracion and "Casa 1 (2026-11-01, «Sin_C»)" in h.oracion


def test_casas_no_coinciden_junta_los_escenarios_de_la_misma_encuesta() -> None:
    xs = [
        *_x("Casa 1", "c1", date(2026, 11, 1), {"Actor A": "35", "Actor B": "25"}, escenario="con_c"),
        *_x("Casa 1", "c1", date(2026, 11, 1), {"Actor A": "36", "Actor B": "25"}, escenario="sin_c"),
        *_x("Casa 2", "c2", date(2026, 11, 2), {"Actor B": "36", "Actor A": "25"}),
    ]
    [h] = _correr14(xs)
    assert "Actor A en Casa 1 (2026-11-01, «Con_C» y «Sin_C»)" in h.oracion


def _serie(valores_a: list[str], valores_b: list[str], margenes: list[str | None] | None = None):  # type: ignore[no-untyped-def]
    fechas = [date(2026, 10, 6), date(2026, 11, 3), date(2026, 12, 2)]
    xs: list[IntencionEncuesta] = []
    for i, (f, a, b) in enumerate(zip(fechas, valores_a, valores_b, strict=True)):
        margen = (margenes or ["3.7"] * 3)[i]
        xs += _x("Gober", f"g{i}", f, {"Actor A": a, "Actor B": b}, escenario="cuatro", margen=margen)
    return xs


def test_tendencia_misma_casa_de_la_primera_a_la_ultima_por_encima_del_margen() -> None:
    [h] = tendencias_misma_casa(
        _serie(["12.8", "18.2", "17.3"], ["27.7", "25.8", "24.1"]), desde=DESDE, hoy=HOY, dias=30
    )
    assert (
        h.tipo == "tendencia_misma_casa"
        and h.clave_regla == "tendencia_misma_casa:gober:cuatro:intencion_bruta"
    )
    assert "Actor A sube 4.5 puntos (12.8, 18.2, 17.3)" in h.oracion
    assert "Actor B" not in h.oracion  # baja 3.6: dentro del margen de 3.7
    assert "(2026-10-06, 2026-11-03, 2026-12-02)" in h.oracion and "±3.7" in h.oracion
    assert numeros_sin_sustento(h.oracion, h.valores) == []
    assert h.actores == (1,) and len(h.evidencia) == 3


def test_tendencia_misma_casa_pide_tres_entregas_margen_y_la_ultima_en_la_ventana() -> None:
    xs = _serie(["12.8", "18.2", "17.3"], ["27.7", "25.8", "24.1"])
    assert tendencias_misma_casa(xs[:4], desde=DESDE, hoy=HOY, dias=30) == []  # dos entregas
    sin_margen = _serie(["12.8", "18.2", "17.3"], ["27.7", "25.8", "24.1"], ["3.7", None, "3.7"])
    assert tendencias_misma_casa(sin_margen, desde=DESDE, hoy=HOY, dias=30) == []
    assert tendencias_misma_casa(xs, desde=date(2026, 12, 5), hoy=HOY, dias=30) == []
    # El mayor margen de la serie manda.
    ancho = _serie(["12.8", "18.2", "17.3"], ["27.7", "25.8", "24.1"], ["3.7", "5", "3.7"])
    assert tendencias_misma_casa(ancho, desde=DESDE, hoy=HOY, dias=30) == []

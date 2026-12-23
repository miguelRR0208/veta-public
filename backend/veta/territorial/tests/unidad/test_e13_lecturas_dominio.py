"""E13, sesión 6: plantillas de las oraciones de «Mi estado» (puras). Cifras ficticias."""

from decimal import Decimal

import pytest

from veta.compartido.cifras import numeros_sin_sustento
from veta.territorial.dominio.estado import Grafica, SerieArmada, Variante
from veta.territorial.dominio.lecturas_estado import Lectura, leer_tarjeta, resumir, validar_plantilla

D = Decimal


def _serie(
    nombre: str, datos: list[str | None], ids: list[int], ref: list[str | None] | None = None
) -> SerieArmada:
    return SerieArmada(
        nombre=nombre,
        datos=tuple(D(d) if d is not None else None for d in datos),
        dato_ids=tuple(ids),
        referencia=tuple(D(r) if r is not None else None for r in ref) if ref else (),
    )


POR_CATEGORIA = Grafica(
    categorias=("Inseguridad", "Corrupción", "IMSS"),
    variantes=(
        Variante("2025", (_serie("Problemas", ["74.2", "54.1", "30"], [1, 2, 3], ["70", None, None]),)),
        Variante("2023", (_serie("Problemas", ["67.0", "47.0", "31"], [4, 5, 6]),)),
    ),
)
POR_PERIODO = Grafica(
    categorias=("2025-T4", "2026-T1", "2026-T2"),
    variantes=(
        Variante(
            None,
            (
                _serie("Tasa de desocupación", ["2.6", "3.2", "2.441"], [7, 8, 9], [None, None, "2.65"]),
                _serie("Tasa de informalidad", ["60", "61", "62"], [10, 11, 12]),
            ),
        ),
    ),
)


def _sin_numeros_sueltos(lectura: Lectura) -> None:
    assert numeros_sin_sustento(lectura.texto, lectura.valores) == []
    assert numeros_sin_sustento(lectura.principal, lectura.valores) == []


def test_mayor_dice_la_categoria_mas_alta_y_la_que_le_sigue() -> None:
    lectura = leer_tarjeta("mayor", POR_CATEGORIA, "%")
    assert lectura is not None
    assert (lectura.periodo, lectura.cifra, lectura.cifra_texto, lectura.etiqueta) == (
        "2025",
        D("74.2"),
        "74.2 %",
        "Inseguridad",
    )
    assert lectura.principal == (
        "Lo más alto en 2025: inseguridad, 74.2 %; en segundo lugar, corrupción, 54.1 %."
    )
    assert lectura.texto == (
        f"{lectura.principal} Frente a 2023, la cifra de inseguridad subió 7.2 puntos. "
        "La cifra nacional es 70 %."
    )
    _sin_numeros_sueltos(lectura)


def test_una_sigla_no_se_pasa_a_minusculas() -> None:
    g = Grafica(("Pobreza", "IMSS"), (Variante("2025", (_serie("Total", ["40", "35"], [1, 2]),)),))
    lectura = leer_tarjeta("mayor", g, "unidades")
    assert lectura is not None
    assert lectura.principal == (
        "Lo más alto en 2025: pobreza, 40 unidades; en segundo lugar, IMSS, 35 unidades."
    )
    _sin_numeros_sueltos(lectura)


def test_una_categoria_plural_no_pide_concordancia() -> None:
    g = Grafica(
        ("Servicios personales", "Transferencias"),
        (
            Variante("2025", (_serie("Egresos", ["37.27", "31.84"], [1, 2]),)),
            Variante("2024", (_serie("Egresos", ["36.07", "32.0"], [3, 4]),)),
        ),
    )
    lectura = leer_tarjeta("mayor", g, "%")
    assert lectura is not None
    assert lectura.texto == (
        "Lo más alto en 2025: servicios personales, 37.3 %; en segundo lugar, transferencias, 31.8 %. "
        "Frente a 2024, la cifra de servicios personales subió 1.2 puntos."
    )
    _sin_numeros_sueltos(lectura)


def test_la_serie_total_se_nombra_con_el_titulo_de_la_tarjeta() -> None:
    g = Grafica(
        ("2024", "2025"),
        (
            Variante(
                None,
                (
                    _serie("Hombres", ["17000", "14000"], [1, 2]),
                    _serie("Total", ["18690.1", "15733.2"], [3, 4]),
                ),
            ),
        ),
    )
    lectura = leer_tarjeta("ultimo", g, "por 100 mil", titulo="Víctimas de delito")
    assert lectura is not None and lectura.etiqueta == "Víctimas de delito"
    assert lectura.principal == (
        "Víctimas de delito: 15,733.2 por 100 mil en 2025, frente a 18,690.1 por 100 mil en 2024."
    )
    _sin_numeros_sueltos(lectura)
    # Sin título se queda como estaba, y una serie con nombre propio no cambia.
    sin_titulo = leer_tarjeta("ultimo", g, "por 100 mil")
    assert sin_titulo is not None and sin_titulo.principal.startswith("Total: ")
    desocupacion = leer_tarjeta("ultimo", POR_PERIODO, "%", titulo="Desocupación e informalidad")
    assert desocupacion is not None and desocupacion.principal.startswith("Tasa de desocupación: ")


def test_una_cifra_de_precision_baja_no_se_lee() -> None:
    lectura = leer_tarjeta("mayor", POR_CATEGORIA, "%", excluir={1})
    assert lectura is not None and lectura.etiqueta == "Corrupción"
    assert "74.2" not in lectura.texto
    _sin_numeros_sueltos(lectura)


def test_mayor_con_varias_series_sin_total_no_lee_nada() -> None:
    g = Grafica(
        ("A", "B"),
        (Variante("2025", (_serie("Hombres", ["1", "2"], [1, 2]), _serie("Mujeres", ["3", "4"], [3, 4]))),),
    )
    assert leer_tarjeta("mayor", g, "%") is None


def test_ultimo_compara_con_el_periodo_anterior_y_da_el_intervalo() -> None:
    lectura = leer_tarjeta("ultimo", POR_PERIODO, "%")
    assert lectura is not None
    assert lectura.principal == "Tasa de desocupación: 2.4 % en 2026-T2, frente a 3.2 % en 2026-T1."
    assert lectura.texto == (
        f"{lectura.principal} Desde 2025-T4 se ha movido entre 2.4 % y 3.2 %. "
        "La cifra nacional en 2026-T2 es 2.7 %."
    )
    _sin_numeros_sueltos(lectura)


def test_valor_lee_la_cifra_mas_reciente_sin_comparar() -> None:
    g = Grafica(("Total",), (Variante("2026", (_serie("Se siente inseguro", ["83.34"], [1]),)),))
    lectura = leer_tarjeta("valor", g, "%")
    assert lectura is not None and lectura.texto == "Se siente inseguro: 83.3 % en 2026."
    por_periodo = leer_tarjeta("valor", POR_PERIODO, "%")
    assert por_periodo is not None and por_periodo.texto == "Tasa de desocupación: 2.4 % en 2026-T2."
    _sin_numeros_sueltos(por_periodo)


def test_sin_cifras_o_sin_plantilla_no_hay_lectura() -> None:
    vacia = Grafica(("A",), (Variante("2025", (_serie("Total", [None], [1]),)),))
    assert leer_tarjeta("mayor", vacia, "%") is None
    assert leer_tarjeta("", POR_CATEGORIA, "%") is None
    assert leer_tarjeta("ultimo", POR_CATEGORIA, "%") is None  # el eje no es el periodo


def test_el_resumen_junta_las_oraciones_principales_y_sus_cifras() -> None:
    a = leer_tarjeta("mayor", POR_CATEGORIA, "%")
    b = leer_tarjeta("ultimo", POR_PERIODO, "%")
    assert a is not None and b is not None
    resumen = resumir([a, b])
    assert resumen is not None
    assert resumen.texto == f"{a.principal} {b.principal}"
    assert resumen.periodo == "2025; 2026-T2"
    assert numeros_sin_sustento(resumen.texto, resumen.valores) == []
    assert resumir([]) is None


@pytest.mark.parametrize(
    ("plantilla", "eje", "error"),
    [
        ("otra", "categoria", "no existe"),
        ("mayor", "periodo", "eje por categoría"),
        ("ultimo", "categoria", "periodo"),
        ("parte", "periodo", "eje por categoría"),
    ],
)
def test_la_semilla_solo_pide_plantillas_que_sirven(plantilla: str, eje: str, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        validar_plantilla("x", plantilla, eje)
    validar_plantilla("x", "", eje)
    validar_plantilla("x", "valor", eje)


# --- Fase 4 (dic 2026): «parte», para las tarjetas de segmentos (parte de un total)

SEGMENTOS = Grafica(
    categorias=("Federal", "Federal transferido", "Estatal", "Privado"),
    variantes=(Variante("2026", (_serie("Escuelas", ["40", "2186", "1166", "608"], [1, 2, 3, 4]),)),),
)


def test_parte_dice_el_total_el_grupo_mayor_y_su_parte() -> None:
    lectura = leer_tarjeta("parte", SEGMENTOS, "escuelas")
    assert lectura is not None
    # Total 4000: 2186 / 4000 = 54.65 % → 54.7 %; 1166 / 4000 = 29.15 % → 29.2 % (redondeo de cifra()).
    assert lectura.principal == (
        "En 2026 hay 4000 escuelas; el grupo mayor es federal transferido, 2186 (54.7 %), y le sigue "
        "estatal, 1166 (29.2 %)."
    )
    assert (lectura.cifra, lectura.etiqueta, lectura.cifra_texto) == (
        D("2186"),
        "Federal transferido",
        "2186 escuelas",
    )
    _sin_numeros_sueltos(lectura)


def test_parte_no_lee_si_falta_una_categoria_del_total() -> None:
    """Sin todas las partes el total sería otro: mejor no leer que dar un porcentaje falso (R11)."""
    assert leer_tarjeta("parte", SEGMENTOS, "escuelas", excluir=[3]) is None
    falta = Grafica(
        SEGMENTOS.categorias, (Variante("2026", (_serie("E", ["40", "2186", None, "608"], [1, 2, 3, 4]),)),)
    )
    assert leer_tarjeta("parte", falta, "escuelas") is None
    assert leer_tarjeta("parte", POR_CATEGORIA, "%") is None  # partes en % no se suman

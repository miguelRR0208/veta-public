"""Unidad: reglas puras de «Mi estado» (UI-15, RF-M1-15, ADR-043, R11). Datos sintéticos.

Un dato que falta es nulo y nunca cero; una serie de tiempo no cruza una ruptura de metodología; no se
mezclan periodos de distinto tipo ni se suman trimestres; la semilla no puede declarar lo que no se dibuja.
"""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from veta.territorial.dominio.estado import (
    SIN_DATOS,
    DefinicionSerie,
    EstructuraInvalida,
    Punto,
    armar,
    armar_por_categoria,
    armar_por_periodo,
    cortar_en_ruptura,
    del_mismo_tipo,
    tipo_de_periodo,
    validar_series,
    validar_tarjeta,
)


def _punto(indicador: str, anio: int, valor: str | None, **cambios: Any) -> Punto:
    campos: dict[str, Any] = {
        "indicador": indicador,
        "periodo": str(anio),
        "inicio": date(anio, 1, 1),
        "fin": date(anio, 12, 31),
        "valor": None if valor is None else Decimal(valor),
        "dato_id": anio * 10 + len(indicador),
        "marcas": (),
        "metodologia_id": 1,
        "ruptura": False,
        "fuente": "INEGI",
        "version_id": 7,
        "fecha_corte": date(anio, 12, 31),
    }
    return Punto(**{**campos, **cambios})


def _trimestre(indicador: str, anio: int, n: int, valor: str) -> Punto:
    inicio = date(anio, 3 * n - 2, 1)
    fin = date(anio, 3 * n, 31 if n in (1, 4) else 30)
    return _punto(indicador, anio, valor, periodo=f"{anio}-T{n}", inicio=inicio, fin=fin)


# ------------------------------------------------------------------------------------------- periodos


@pytest.mark.parametrize(
    ("inicio", "fin", "tipo"),
    [
        (date(2025, 10, 15), date(2025, 10, 15), "corte"),
        (date(2025, 2, 1), date(2025, 2, 28), "mes"),
        (date(2026, 4, 1), date(2026, 6, 30), "trimestre"),
        (date(2024, 1, 1), date(2024, 12, 31), "anio"),
        (date(2026, 1, 1), date(2026, 9, 30), "otro"),  # acumulado a la fecha
    ],
)
def test_tipo_de_periodo_por_su_duracion(inicio: date, fin: date, tipo: str) -> None:
    assert tipo_de_periodo(inicio, fin) == tipo


def test_un_acumulado_no_se_dibuja_junto_a_anios_completos() -> None:
    anios = [_punto("a", 2023, "10"), _punto("a", 2024, "12")]
    acumulado = _punto("a", 2025, "4", periodo="ene-sep 2025", fin=date(2025, 9, 30))
    dentro, tipo, fuera = del_mismo_tipo([*anios, acumulado])
    # Manda el tipo del más reciente: si lo último es un acumulado, los años cerrados no lo acompañan.
    assert (tipo, [p.periodo for p in dentro], fuera) == ("otro", ["ene-sep 2025"], ("2023", "2024"))
    dentro, tipo, fuera = del_mismo_tipo(anios)
    assert (tipo, len(dentro), fuera) == ("anio", 2, ())


def test_la_serie_se_corta_en_la_ruptura_de_metodologia() -> None:
    puntos = [
        _punto("a", 2024, "100"),
        _punto("a", 2025, "110"),
        _punto("a", 2026, "40", metodologia_id=2, ruptura=True),
        _punto("a", 2027, "42", metodologia_id=2, ruptura=True),
    ]
    tramo, cortada = cortar_en_ruptura(puntos)
    assert cortada and [p.periodo for p in tramo] == ["2026", "2027"]
    tramo, cortada = cortar_en_ruptura(puntos[:2])
    assert not cortada and len(tramo) == 2


def test_un_cambio_de_metodologia_sin_ruptura_no_corta() -> None:
    puntos = [_punto("a", 2024, "1"), _punto("a", 2025, "2", metodologia_id=2, ruptura=False)]
    tramo, cortada = cortar_en_ruptura(puntos)
    assert not cortada and len(tramo) == 2


def test_un_periodo_con_dos_metodologias_deja_la_mas_nueva() -> None:
    puntos = [_punto("a", 2025, "1"), _punto("a", 2025, "2", metodologia_id=2)]
    tramo, _ = cortar_en_ruptura(puntos)
    assert [p.valor for p in tramo] == [Decimal("2")]


# --------------------------------------------------------------------------------------- por periodo


def test_por_periodo_alinea_las_series_y_un_hueco_es_nulo_no_cero() -> None:
    series = [DefinicionSerie("Robo", "", "robo"), DefinicionSerie("Extorsión", "", "ext")]
    puntos = {
        "robo": [_punto("robo", 2023, "90"), _punto("robo", 2024, "80"), _punto("robo", 2025, "70")],
        "ext": [_punto("ext", 2023, "5"), _punto("ext", 2025, "7")],
    }
    g = armar_por_periodo(series, puntos)
    assert g.categorias == ("2023", "2024", "2025")
    assert [v.periodo for v in g.variantes] == [None]
    robo, ext = g.variantes[0].series
    assert robo.datos == (Decimal("90"), Decimal("80"), Decimal("70"))
    assert ext.datos == (Decimal("5"), None, Decimal("7"))
    assert ext.dato_ids[1] is None and all(i is not None for i in robo.dato_ids)
    assert g.con_datos and g.fuentes == ("INEGI",) and g.fecha_corte == date(2025, 12, 31)


def test_por_periodo_dice_cuando_corto_la_serie_y_no_cruza_la_ruptura() -> None:
    series = [DefinicionSerie("Carpetas", "", "c")]
    puntos = {
        "c": [_punto("c", 2025, "100"), _punto("c", 2026, "40", metodologia_id=2, ruptura=True)],
    }
    g = armar_por_periodo(series, puntos)
    assert g.categorias == ("2026",)
    assert len(g.notas) == 1 and "2026" in g.notas[0] and "metodología" in g.notas[0]


def test_los_trimestres_nunca_se_suman_ni_se_mezclan_con_anios() -> None:
    series = [DefinicionSerie("Desocupación", "", "d")]
    puntos = {
        "d": [
            _punto("d", 2024, "2.9"),
            _trimestre("d", 2026, 1, "3.0"),
            _trimestre("d", 2026, 2, "2.7"),
        ]
    }
    g = armar_por_periodo(series, puntos)
    assert g.categorias == ("2026-T1", "2026-T2")
    # Cada trimestre conserva su valor publicado: ninguna cifra de la gráfica es una suma.
    assert g.variantes[0].series[0].datos == (Decimal("3.0"), Decimal("2.7"))
    assert any("2024" in nota for nota in g.notas)


# -------------------------------------------------------------------------------------- por categoría


def test_por_categoria_una_variante_por_periodo_la_mas_reciente_primero() -> None:
    series = [
        DefinicionSerie("Hombres", "0-4", "h04"),
        DefinicionSerie("Hombres", "5-9", "h59"),
        DefinicionSerie("Mujeres", "0-4", "m04"),
        DefinicionSerie("Mujeres", "5-9", "m59"),
    ]
    puntos = {
        "h04": [_punto("h04", 2020, "4.6"), _punto("h04", 2025, "4.1")],
        "h59": [_punto("h59", 2025, "4.4")],
        "m04": [_punto("m04", 2020, "4.4"), _punto("m04", 2025, "3.9")],
    }
    g = armar_por_categoria(series, puntos)
    assert g.categorias == ("0-4", "5-9")
    assert [v.periodo for v in g.variantes] == ["2025", "2020"]
    hombres, mujeres = g.variantes[0].series
    assert (hombres.nombre, hombres.datos) == ("Hombres", (Decimal("4.1"), Decimal("4.4")))
    assert mujeres.datos == (Decimal("3.9"), None)  # sin dato: nulo, nunca cero
    assert g.variantes[1].series[0].datos == (Decimal("4.6"), None)


def test_un_periodo_sin_ningun_valor_no_es_variante() -> None:
    series = [DefinicionSerie("Total", "A", "a")]
    assert armar_por_categoria(series, {"a": [_punto("a", 2025, None)]}) is SIN_DATOS
    assert armar_por_categoria(series, {}) is SIN_DATOS


def test_las_marcas_de_calidad_viajan_con_la_grafica() -> None:
    series = [DefinicionSerie("Total", "A", "a"), DefinicionSerie("Total", "B", "b")]
    puntos = {
        "a": [_punto("a", 2025, "1", marcas=("preliminar",))],
        "b": [_punto("b", 2025, "2", marcas=("precision_baja", "preliminar"))],
    }
    assert armar("categoria", series, puntos).marcas == ("precision_baja", "preliminar")


def test_la_nota_de_preliminar_dice_de_que_periodos_es() -> None:
    # Decisión del usuario (sesión 4): la marca va por tarjeta, pero la nota dice qué años son preliminares.
    series = [DefinicionSerie("Ingresos", "", "i"), DefinicionSerie("Egresos", "", "e")]
    puntos = {
        "i": [
            _punto("i", 2023, "10", marcas=("preliminar",)),
            _punto("i", 2024, "11"),
            _punto("i", 2025, "12", marcas=("preliminar",)),
        ],
        "e": [_punto("e", 2025, "9", marcas=("preliminar",))],
    }
    g = armar_por_periodo(series, puntos)
    assert g.marcas == ("preliminar",)
    assert g.notas == ("Cifras preliminares de la fuente: 2023, 2025.",)
    por_categoria = [DefinicionSerie("Total", "A", "i"), DefinicionSerie("Total", "B", "e")]
    assert armar_por_categoria(por_categoria, puntos).notas == g.notas


def test_la_cifra_nacional_viaja_alineada_con_cada_dato() -> None:
    # E13, sesión 5: la marca gris. Por periodo, una referencia por categoría (periodo); por categoría, la del
    # periodo de cada variante. Un hueco nacional es nulo, nunca cero.
    por_periodo = armar(
        "periodo",
        [DefinicionSerie("Inseguro", "", "p")],
        {"p": [_punto("p", 2024, "70"), _punto("p", 2025, "75")]},
        {"p": {"2025": Decimal("74")}},
    )
    assert por_periodo.variantes[0].series[0].referencia == (None, Decimal("74"))
    por_categoria = armar(
        "categoria",
        [DefinicionSerie("Confía", "Policía", "a"), DefinicionSerie("Confía", "Partidos", "b")],
        {"a": [_punto("a", 2023, "30"), _punto("a", 2025, "22")], "b": [_punto("b", 2025, "21")]},
        {"a": {"2025": Decimal("40"), "2023": Decimal("48")}, "b": {"2025": Decimal("24")}},
    )
    reciente, anterior = por_categoria.variantes
    assert reciente.series[0].referencia == (Decimal("40"), Decimal("24"))
    assert anterior.series[0].referencia == (Decimal("48"), None)


def test_sin_cifra_nacional_la_serie_no_lleva_referencia() -> None:
    g = armar("periodo", [DefinicionSerie("T", "", "a")], {"a": [_punto("a", 2025, "1")]})
    assert g.variantes[0].series[0].referencia == ()


def test_sin_cifras_preliminares_no_hay_nota() -> None:
    series = [DefinicionSerie("Total", "A", "a")]
    puntos = {"a": [_punto("a", 2025, "1", marcas=("precision_baja",))]}
    assert armar("categoria", series, puntos).notas == ()
    assert armar("periodo", [DefinicionSerie("T", "", "a")], puntos).notas == ()


def test_una_tarjeta_sin_series_no_tiene_datos() -> None:
    assert armar("periodo", [], {}) is SIN_DATOS
    assert not SIN_DATOS.con_datos and SIN_DATOS.variantes == ()


# ------------------------------------------------------------------------------------------ semilla

BUENA: dict[str, Any] = {
    "clave": "t",
    "tipo": "barras_h",
    "eje": "categoria",
    "color": "tema",
    "alto": "normal",
    "ancho": 6,
    "nivel": "estado",
    "centro": None,
}


def test_una_tarjeta_bien_declarada_pasa() -> None:
    validar_tarjeta(**BUENA)
    validar_tarjeta(**{**BUENA, "tipo": "dona", "centro": "total"})
    validar_tarjeta(**{**BUENA, "tipo": "medidor", "alto": "auto"})
    validar_tarjeta(**{**BUENA, "tipo": "lineas", "eje": "periodo"})


@pytest.mark.parametrize(
    "cambio",
    [
        {"tipo": "pastel"},
        {"eje": "tiempo"},
        {"color": "arcoiris"},
        {"alto": "enorme"},
        {"nivel": "pais"},
        {"ancho": 2},
        {"ancho": 13},
        {"centro": "mayor"},  # solo las donas llevan centro
        {"tipo": "dona"},  # una dona sin centro
        {"tipo": "dona", "centro": "promedio"},
        {"alto": "auto"},  # el alto automático es de las que no llevan lienzo
        {"tipo": "medidor"},  # y ellas no llevan alto fijo
        {"tipo": "lineas"},  # una serie de tiempo va por periodo
        {"tipo": "piramide", "eje": "periodo"},
    ],
)
def test_la_semilla_no_declara_lo_que_no_se_puede_dibujar(cambio: dict[str, Any]) -> None:
    with pytest.raises(EstructuraInvalida):
        validar_tarjeta(**{**BUENA, **cambio})


def test_las_series_siguen_el_eje_de_su_tarjeta() -> None:
    validar_series("t", "periodo", [DefinicionSerie("A", "", "a"), DefinicionSerie("B", "", "b")])
    validar_series("t", "categoria", [DefinicionSerie("A", "x", "a"), DefinicionSerie("A", "y", "b")])
    with pytest.raises(EstructuraInvalida):
        validar_series("t", "periodo", [DefinicionSerie("A", "x", "a")])
    with pytest.raises(EstructuraInvalida):
        validar_series("t", "categoria", [DefinicionSerie("A", "", "a")])
    with pytest.raises(EstructuraInvalida):
        validar_series("t", "categoria", [DefinicionSerie("A", "x", "a"), DefinicionSerie("A", "x", "b")])
    with pytest.raises(EstructuraInvalida):
        validar_series("t", "periodo", [DefinicionSerie("", "", "a")])

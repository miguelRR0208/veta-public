"""E8, sesión 1: periodo de una cifra citada, cotejo contra el valor oficial y cifras propias que no
cuadran."""

from datetime import date
from decimal import Decimal

import pytest

from veta.entorno.dominio import cifras as c

HOY = date(2026, 10, 20)
NOMBRADOS = {"administración estatal": c.PeriodoNombrado(date(2021, 9, 12), None)}
NO_DECL = ("anual", "actual")


def _leer(texto: str | None) -> c.LecturaPeriodo:
    return c.leer_periodo(texto, fecha_cita=HOY, nombrados=NOMBRADOS, no_declarados=NO_DECL)


@pytest.mark.parametrize(
    ("texto", "inicio", "fin"),
    [
        ("2024", date(2024, 1, 1), date(2024, 12, 31)),
        ("2022-2023", date(2022, 1, 1), date(2023, 12, 31)),
        ("2026 (a oct)", date(2026, 1, 1), date(2026, 10, 31)),
        ("2025 (hasta febrero)", date(2025, 1, 1), date(2025, 2, 28)),
        ("Administración estatal (4 años)", NOMBRADOS["administración estatal"].inicio, HOY),
    ],
)
def test_lee_periodos(texto: str, inicio: date, fin: date) -> None:
    assert _leer(texto) == c.LecturaPeriodo(c.Periodo(inicio, fin), True)


@pytest.mark.parametrize("texto", ["anual", "anual (incluye efectivo)", "Actual", "", None])
def test_periodo_no_declarado(texto: str | None) -> None:
    assert _leer(texto) == c.LecturaPeriodo(None, False)


@pytest.mark.parametrize("texto", ["meta 2025", "récord histórico", "2024-2022"])
def test_periodo_que_no_se_puede_leer(texto: str) -> None:
    assert _leer(texto) == c.LecturaPeriodo(None, True, "periodo_sin_leer")


def _trimestres(anio: int, valores: list[str], territorio: str = "32", base: int = 0) -> list[c.ValorOficial]:
    salida = []
    for i, v in enumerate(valores):
        mes = 3 * i + 1
        fin = date(anio, mes + 2, 30 if mes + 2 in (6, 9) else 31)
        salida.append(c.ValorOficial(base + i, c.Periodo(date(anio, mes, 1), fin), Decimal(v), territorio))
    return salida


REMESAS = c.Liga("remesas", "I-061", territorio="32", agregacion="suma", tolerancia_relativa=Decimal("0.05"))


def _cifra(
    valor: str, periodo: str | None = None, maximo: str | None = None, **kw: object
) -> c.CifraACotejar:
    return c.CifraACotejar(
        str(kw.get("clave", "cif-1")), str(kw.get("actor", "lalo")), str(kw.get("indicador", "remesas")),
        Decimal(valor), Decimal(maximo) if maximo else None, _leer(periodo),
        kw.get("territorio"),  # type: ignore[arg-type]
    )  # fmt: skip


def test_suma_de_trimestres_coincide_dentro_de_la_tolerancia() -> None:
    oficiales = _trimestres(2025, ["480", "510", "500", "505"])
    total = sum(v.valor for v in oficiales)
    r = c.cotejar(_cifra(str(total * Decimal("1.04")), "2025"), REMESAS, oficiales)
    assert (r.estado, r.valor_oficial, r.valores) == ("coincide", total, tuple(v.id for v in oficiales))
    assert c.cotejar(_cifra(str(total * Decimal("1.06")), "2025"), REMESAS, oficiales).estado == "difiere"


def test_sin_periodo_declarado_toma_el_ultimo_anio_completo_y_lo_marca() -> None:
    oficiales = _trimestres(2024, ["1", "1", "1", "1"]) + _trimestres(2025, ["2", "2", "2", "2"], base=10)
    oficiales += _trimestres(2026, ["3", "3"], base=20)  # 2026 incompleto
    r = c.cotejar(_cifra("8", "anual"), REMESAS, oficiales)
    assert r.periodo == c.Periodo(date(2025, 1, 1), date(2025, 12, 31))
    assert r.marcas == ("periodo_no_declarado",) and r.estado == "coincide"


def test_periodo_sin_cobertura_exacta_no_se_compara() -> None:
    oficiales = _trimestres(2025, ["480", "510", "500"])  # falta el cuarto trimestre
    r = c.cotejar(_cifra("2000", "2025"), REMESAS, oficiales)
    assert (r.estado, r.motivo) == ("sin_fuente_oficial", "periodo_distinto")


def test_rango_se_compara_completo() -> None:
    liga = c.Liga("peso", "I-020", territorio="32", tolerancia_absoluta=Decimal(1))
    oficial = [c.ValorOficial(1, c.Periodo(date(2023, 1, 1), date(2023, 12, 31)), Decimal("7.5"), "32")]
    assert c.cotejar(_cifra("7", "2023", maximo="8"), liga, oficial).estado == "coincide"
    assert c.cotejar(_cifra("9", "2023", maximo="10"), liga, oficial).estado == "difiere"


def test_diferencia_entre_cierres_con_signo_del_factor() -> None:
    liga = c.Liga("empleos_perdidos", "I-012", territorio="32", agregacion="diferencia", factor=Decimal(-1))
    cierre = [
        c.ValorOficial(1, c.Periodo(date(2023, 1, 1), date(2023, 12, 31)), Decimal(1000), "32"),
        c.ValorOficial(2, c.Periodo(date(2024, 1, 1), date(2024, 12, 31)), Decimal(996), "32"),
    ]
    r = c.cotejar(_cifra("4", "2024", indicador="empleos_perdidos"), liga, cierre)
    assert (r.estado, r.valor_oficial) == ("coincide", cierre[1].valor - cierre[0].valor)


def test_motivos_por_los_que_no_se_compara() -> None:
    sin_fuente = c.Liga("diesel", None, motivo="sin_registro_publico")
    assert c.cotejar(_cifra("24"), sin_fuente, []) == c.Cotejo("sin_fuente_oficial", "sin_registro_publico")
    assert c.cotejar(_cifra("24"), None, []) == c.Cotejo("por_verificar", "sin_liga")
    assert c.cotejar(_cifra("1", "2025"), REMESAS, []).motivo == "fuente_no_cargada"
    otro = _trimestres(2025, ["1", "1", "1", "1"], territorio="32010")
    assert c.cotejar(_cifra("4", "2025"), REMESAS, otro).motivo == "fuente_no_cargada"
    assert c.cotejar(_cifra("4", "2025", territorio="32056"), REMESAS, otro).motivo == "territorio_distinto"
    assert (
        c.cotejar(_cifra("4", "meta 2025"), REMESAS, _trimestres(2025, ["1"] * 4)).motivo
        == "periodo_sin_leer"
    )
    with pytest.raises(ValueError, match="motivo"):
        c.Liga("x", None)


def test_no_se_suma_a_traves_de_una_ruptura() -> None:
    q = _trimestres(2025, ["1", "1", "1", "1"])
    q = [*q[:2], *(c.ValorOficial(v.id, v.periodo, v.valor, v.territorio, "nueva", True) for v in q[2:])]
    r = c.cotejar(_cifra("4", "2025"), REMESAS, q)
    assert (r.estado, r.motivo) == ("sin_fuente_oficial", "ruptura_serie")


def test_cifras_propias_que_no_cuadran_solo_con_el_mismo_periodo() -> None:
    cs = [
        _cifra("3", "2026 (a oct)", clave="a", actor="villegas", indicador="homicidios"),
        _cifra("4", "2026 (a oct)", clave="b", actor="villegas", indicador="homicidios"),
        _cifra("36", "2024", clave="c", actor="villegas", indicador="homicidios"),
        _cifra("130", "2022-2023", clave="d", actor="villegas", indicador="homicidios"),
        _cifra("2000", "anual", clave="e", actor="lalo", indicador="remesas"),
        _cifra("2100", "anual", clave="f", actor="lalo", indicador="remesas"),  # sin periodo: no se cruzan
    ]
    assert c.inconsistencias_propias(cs, {}) == [("a", "b")]
    tolerante = c.Liga("homicidios", None, motivo="definicion_distinta", tolerancia_relativa=Decimal("0.3"))
    assert c.inconsistencias_propias(cs, {"homicidios": tolerante}) == []

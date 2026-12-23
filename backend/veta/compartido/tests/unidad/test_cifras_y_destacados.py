"""Núcleo compartido de E5: cifras para leer, números con sustento y criterios de «lo que destaca»."""

from decimal import Decimal

import pytest

from veta.compartido.cifras import cifra, frase_cifra, numeros, numeros_sin_sustento
from veta.compartido.destacados import confianza_dato, lados_extremos, marcas_de_cuidado, umbral_cambio


@pytest.mark.parametrize(
    ("valor", "texto"),
    [("2014", "2014"), ("78.25", "78.3"), ("0.456", "0.46"), ("12345.67", "12,345.7"), ("-3.05", "-3.1")],
)
def test_cifra_para_leer(valor: str, texto: str) -> None:
    assert cifra(Decimal(valor)) == texto


def test_numeros_y_sustento() -> None:
    assert numeros("pasó de 1,234.5 a 7 en 2025") == ["1234.5", "7", "2025"]
    assert numeros_sin_sustento("de 48.1 a 75.7 en 2025", {"a": "48.1", "b": "75.7 (2025)"}) == []
    assert numeros_sin_sustento("de 48.1 a 99", {"a": "48.1"}) == ["99"]


def test_frase_de_cifra_con_y_sin_periodo_anterior() -> None:
    frase, valores = frase_cifra(
        territorio="Fresnillo",
        indicador="Viviendas con internet",
        unidad="porcentaje",
        valor=Decimal("75.66"),
        periodo="2025",
        fuente="INEGI, EIC 2025",
    )
    assert frase == "En Fresnillo, «Viviendas con internet» es de 75.7 % en 2025 (INEGI, EIC 2025)."
    assert numeros_sin_sustento(frase, valores) == []
    frase, valores = frase_cifra(
        territorio="Fresnillo",
        indicador="Viviendas con internet",
        unidad="porcentaje",
        valor=Decimal("75.66"),
        periodo="2025",
        fuente="INEGI, EIC 2025",
        anterior=(Decimal("48.1"), "2020"),
    )
    assert frase == (
        "En Fresnillo, «Viviendas con internet» pasó de 48.1 % en 2020 a 75.7 % en 2025 (INEGI, EIC 2025)."
    )
    assert valores["anterior"] == "48.1" and valores["periodo_anterior"] == "2020"
    assert numeros_sin_sustento(frase, valores) == []


@pytest.mark.parametrize(
    ("cv", "marcas", "esperada"),
    [
        (None, (), "alta"),
        (Decimal("14.9"), (), "alta"),
        (Decimal("15"), (), "media"),
        (None, ("estimado",), "media"),
        (Decimal("30"), (), None),
        (None, ("precision_baja",), None),
    ],
)
def test_confianza_de_un_dato(cv: Decimal | None, marcas: tuple[str, ...], esperada: str | None) -> None:
    assert confianza_dato(cv, marcas) == esperada


def test_marcas_de_cuidado_solo_las_que_bajan_la_confianza() -> None:
    assert marcas_de_cuidado(["estimado", "otra", "dato_viejo"]) == ("dato_viejo", "estimado")


def test_lados_extremos_con_empates_y_sin_repetir() -> None:
    lugares = {"a": 1, "b": 1, "c": 3, "d": 4}
    primeros, ultimos = lados_extremos(sorted(lugares), lugares.__getitem__, total=4, n=1)
    assert (primeros, ultimos) == (["a", "b"], ["d"])
    # Con dos lugares en un estado de dos: el mismo municipio no sale en los dos lados (gana «primeros»).
    primeros, ultimos = lados_extremos(["a", "b"], {"a": 1, "b": 2}.__getitem__, total=2, n=2)
    assert (primeros, ultimos) == (["a", "b"], [])


def test_umbral_de_cambio_fuerte() -> None:
    cambios = [Decimal(x) for x in ("1", "-2", "3", "4", "-10")]
    # Percentil 90 por rango más cercano de |cambios| = [1, 2, 3, 4, 10]: rango ceil(4.5) = 5 → 10.
    assert umbral_cambio(cambios, Decimal("90")) == Decimal("10")
    assert umbral_cambio(cambios, Decimal("50")) == Decimal("3")
    assert umbral_cambio([Decimal(5)], Decimal("90")) is None  # menos de dos municipios
    assert umbral_cambio([Decimal(0), Decimal(0)], Decimal("90")) is None  # sin cambio no hay umbral

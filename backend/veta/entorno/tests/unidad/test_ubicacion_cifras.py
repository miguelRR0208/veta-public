"""Unidad: dónde está escrita una cifra citada en su documento (8 dic 2026). Textos sintéticos."""

from decimal import Decimal

import pytest

from veta.entorno.dominio.fragmentos import Fragmento
from veta.entorno.dominio.ubicacion_cifras import buscado, cantidades, ubicar


@pytest.mark.parametrize(
    ("texto", "valor"),
    [
        ("se entregaron 1,100 escrituras", "1100"),
        ("anunció mil cien más en proceso", "1100"),
        ("fueron 36.000 empleos", "36000"),
        ("el 12,9 % del total", "12.9"),
        ("un 7-8% del PIB", "8"),
        ("cuatro mil 700 millones de pesos", "4700000000"),
        ("2 mil 295 millones de pesos", "2295000000"),
        ("más de un millón 600 mil personas", "1600000"),
        ("trescientos cuarenta mil millones de dólares", "340000000000"),
        ("lleva diecinueve años y medio", "19.5"),
        ("lleva 19 años y medio", "19.5"),
        ("treinta y cinco municipios", "35"),
        ("anda en veintiséis pesos", "26"),
        ("un costo de 2,000 mdp", "2000000000"),
    ],
)
def test_lee_cantidades_escritas_en_cifras_palabras_o_mezcla(texto: str, valor: str) -> None:
    assert Decimal(valor).normalize() in cantidades(texto)


def test_dos_numeros_seguidos_no_se_suman() -> None:
    assert Decimal(85) not in cantidades("el municipio 40 45 se cansaba")


def test_un_articulo_solo_no_es_la_cifra_uno() -> None:
    assert Decimal(1) not in cantidades("en un acto en el que aseguró")


@pytest.mark.parametrize(
    ("valor", "unidad", "esperado"),
    [
        ("7000", "mdp por año", "7000000000"),
        ("1.6", "millones de personas", "1600000"),
        ("2", "mil millones de pesos", "2000000000"),
        ("82", "%", "82"),
    ],
)
def test_la_unidad_con_escala_se_busca_con_su_valor_completo(valor: str, unidad: str, esperado: str) -> None:
    assert buscado(Decimal(valor), unidad) == Decimal(esperado).normalize()


FRAGMENTOS = [
    Fragmento("§1", "El alcalde habló de seguridad y de la alianza para 2027.", 1, False),
    Fragmento("§2", "Dijo que la alianza puede ganar.", 2, False),
    Fragmento("§3", "Las muertes ligadas al crimen bajaron de 36 en 2024 a 14 en 2025.", 3, False),
    Fragmento("§4", "Habrá 4 obras nuevas.", 4, False),
]


def test_la_cifra_en_el_parrafo_de_la_afirmacion_se_queda_ahi() -> None:
    u = ubicar(Decimal(36), None, "homicidios", "homicidios_capital", "§3", FRAGMENTOS)
    assert (u.como, u.localizador) == ("afirmacion", "§3")


def test_la_cifra_fuera_del_parrafo_se_busca_en_el_documento_del_mas_cercano_al_mas_lejano() -> None:
    u = ubicar(Decimal(14), None, "muertes", "muertes_capital", "§1", FRAGMENTOS)
    assert (u.como, u.localizador) == ("documento", "§3")
    u = ubicar(Decimal(14), None, "muertes", "muertes_capital", "§2", FRAGMENTOS)
    assert (u.como, u.localizador) == ("vecino", "§3")


def test_fuera_del_parrafo_de_la_afirmacion_el_parrafo_debe_nombrar_la_unidad_o_el_indicador() -> None:
    # «4 obras» no son 4 homicidios
    u = ubicar(Decimal(4), None, "homicidios", "homicidios_capital", "§1", FRAGMENTOS)
    assert (u.como, u.localizador) == ("no_aparece", None)


def test_un_rango_se_encuentra_por_cualquiera_de_sus_extremos() -> None:
    u = ubicar(Decimal(10), Decimal(14), "muertes", "muertes_capital", "§2", FRAGMENTOS)
    assert u.localizador == "§3"


def test_un_articulo_seguido_de_la_unidad_es_la_cifra_uno() -> None:
    fragmentos = [Fragmento("§1", "Se contó un ataque en 2024 y seis en 2025.", 1, False)]
    assert ubicar(Decimal(1), None, "ataques", "ataques", "§1", fragmentos).como == "afirmacion"


def test_sin_texto_no_se_busca() -> None:
    titular = [Fragmento("titular", "Un titular", 1, False)]
    u = ubicar(Decimal(5), None, "obras", "obras", "titular", titular, con_texto=False)
    assert (u.como, u.localizador) == ("sin_texto", None)

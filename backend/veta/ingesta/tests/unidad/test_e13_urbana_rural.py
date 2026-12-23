"""Población urbana y rural del Censo 2020 desde el ITER (E13, sesión 4). Datos sintéticos e inventados."""

from decimal import Decimal

from veta.ingesta.dominio.urbana_rural import RenglonIter, urbana_y_rural


def _renglones(cambios: dict[tuple[str, str], int | None] | None = None) -> list[RenglonIter]:
    """Entidad 99 con dos municipios: 001 con una localidad urbana y 002 solo rural."""
    base: dict[tuple[str, str], int | None] = {
        ("000", "0000"): 10_000,
        ("001", "0000"): 7_000,
        ("001", "0001"): 5_000,  # urbana
        ("001", "0002"): 2_499,  # rural: el umbral es 2,500
        ("001", "9998"): 1,  # agregado de una vivienda: no es localidad
        ("002", "0000"): 3_000,
        ("002", "0001"): 2_000,
        ("002", "0003"): None,  # población reservada: cuenta como rural (total menos urbana)
    }
    base |= cambios or {}
    return [RenglonIter(n, "99", mun, loc, pob) for n, ((mun, loc), pob) in enumerate(base.items(), start=2)]


def test_urbana_es_la_suma_de_localidades_de_2500_y_mas_y_rural_el_resto() -> None:
    agregados, avisos = urbana_y_rural(_renglones(), {"99"})
    assert avisos == []
    por_clave = {a.cvegeo: a.valores for a in agregados}
    assert set(por_clave) == {"99", "99001", "99002"}
    assert por_clave["99"] == {
        "pob_urbana": Decimal(5_000),
        "pob_rural": Decimal(5_000),
        "pct_urbana": Decimal("50.00"),
        "pct_rural": Decimal("50.00"),
    }
    assert por_clave["99001"]["pct_urbana"] == Decimal("71.43")  # 5,000 / 7,000, redondeo comercial
    assert por_clave["99001"]["pct_rural"] == Decimal("28.57")
    assert por_clave["99002"]["pob_urbana"] == 0 and por_clave["99002"]["pct_rural"] == Decimal("100.00")


def test_la_fila_de_origen_es_el_renglon_del_total_del_territorio() -> None:
    agregados, _ = urbana_y_rural(_renglones(), {"99"})
    assert {a.cvegeo: a.fila for a in agregados} == {"99": 2, "99001": 3, "99002": 7}


def test_si_los_municipios_no_suman_el_total_no_sale_ningun_agregado() -> None:
    agregados, avisos = urbana_y_rural(_renglones({("002", "0000"): 3_001}), {"99"})
    assert agregados == [] and len(avisos) == 1 and "no da el total" in avisos[0]


def test_sin_total_legible_no_sale_ningun_agregado() -> None:
    agregados, avisos = urbana_y_rural(_renglones({("000", "0000"): None}), {"99"})
    assert agregados == [] and "entidad 99" in avisos[0]
    agregados, avisos = urbana_y_rural(_renglones({("001", "0000"): None}), {"99"})
    assert agregados == [] and "001" in avisos[0]


def test_solo_las_entidades_configuradas() -> None:
    otra = [RenglonIter(99, "98", "000", "0000", 1)]
    agregados, avisos = urbana_y_rural([*_renglones(), *otra], {"99"})
    assert avisos == [] and all(a.cvegeo.startswith("99") for a in agregados)
    assert urbana_y_rural(_renglones(), {"98"})[1] == [
        "urbana y rural: el archivo no trae la población total legible de la entidad 98"
    ]


def test_un_total_en_cero_no_divide() -> None:
    renglones = [RenglonIter(2, "99", "000", "0000", 0), RenglonIter(3, "99", "001", "0000", 0)]
    agregados, avisos = urbana_y_rural(renglones, {"99"})
    assert avisos == [] and agregados[0].valores == {"pob_urbana": 0, "pob_rural": 0}

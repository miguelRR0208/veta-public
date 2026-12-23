"""Unidad: reglas RT-18 que faltaban (E6): cambio brusco, ruptura metodológica y cambio de formato.

Ninguna corrige: el cambio brusco y la ruptura marcan; el cambio de formato avisa.
"""

from datetime import date
from decimal import Decimal

from veta.ingesta.dominio import reglas as r
from veta.ingesta.dominio.reglas import Accion, Alcance


def _relativo(a: Decimal, n: Decimal) -> Decimal:
    """Cambio relativo simétrico calculado aparte: (mayor / menor − 1) × 100."""
    mayor, menor = max(abs(a), abs(n)), min(abs(a), abs(n))
    return (mayor / menor - 1) * 100


def test_cambio_relativo_simetrico() -> None:
    assert r.cambio_relativo(Decimal(20), Decimal(40)) == _relativo(Decimal(20), Decimal(40))
    assert r.cambio_relativo(Decimal(40), Decimal(20)) == _relativo(Decimal(40), Decimal(20))
    # Cero o cambio de signo: cambio sin medida (infinito).
    assert r.cambio_relativo(Decimal(0), Decimal(12)) is None
    assert r.cambio_relativo(Decimal(-5), Decimal(5)) is None
    assert r.cambio_relativo(Decimal(0), Decimal(0)) == 0


def test_cambio_brusco_marca_lo_que_supera_el_umbral() -> None:
    anterior = {
        ("32010", "POBTOT"): Decimal(100),
        ("32010", "P_HOG"): Decimal(50),
        ("32056", "POBTOT"): Decimal(1),
        ("32056", "NUEVO"): Decimal(0),
        ("32001", "POBTOT"): Decimal(80),
    }
    nuevo = {
        ("32010", "POBTOT"): Decimal(210),  # más del doble
        ("32010", "P_HOG"): Decimal(60),  # cambio moderado
        ("32056", "POBTOT"): Decimal(3),  # base chica: no se compara
        ("32056", "NUEVO"): Decimal(15),  # de cero a algo por encima de la base mínima
        ("32002", "POBTOT"): Decimal(80),  # sin anterior: no se compara
    }
    fila_de = {"32010": 2, "32056": 3, "32002": 4}
    umbral, base = Decimal(100), Decimal(10)

    incidencias = r.regla_cambio_brusco(anterior, nuevo, fila_de, umbral=umbral, base_minima=base)

    esperadas = set()
    for (cvegeo, variable), n in nuevo.items():
        a = anterior.get((cvegeo, variable))
        if a is None or max(abs(a), abs(n)) < base:
            continue
        cambio = r.cambio_relativo(a, n)
        if cambio is None or cambio >= umbral:
            esperadas.add((fila_de[cvegeo], variable))
    assert {(i.fila, i.columna) for i in incidencias} == esperadas
    assert all(
        (i.regla, i.accion, i.alcance, i.marca)
        == (r.CAMBIO_BRUSCO, Accion.MARCAR, Alcance.VALOR, "cambio_brusco")
        for i in incidencias
    )


def test_ruptura_entre_dos_cortes() -> None:
    rupturas = (date(2026, 1, 1),)
    assert r.ruptura_entre(date(2025, 12, 1), date(2026, 1, 1), rupturas) == date(2026, 1, 1)
    assert r.ruptura_entre(date(2026, 1, 1), date(2026, 2, 1), rupturas) is None
    assert r.ruptura_entre(None, date(2026, 2, 1), rupturas) is None

    incidencias = r.regla_ruptura([2, 3], date(2026, 1, 1))
    assert [(i.fila, i.marca, i.accion) for i in incidencias] == [
        (2, "ruptura_metodologica", Accion.MARCAR),
        (3, "ruptura_metodologica", Accion.MARCAR),
    ]


def test_cambio_de_formato_avisa_con_los_nombres_de_columna() -> None:
    assert r.regla_cambio_formato(("A", "B"), ("B", "A")) == []
    (i,) = r.regla_cambio_formato(("A", "B", "C"), ("A", "D"))
    assert (i.regla, i.accion, i.alcance) == (r.CAMBIO_FORMATO, Accion.AVISAR, Alcance.ARCHIVO)
    assert "B" in i.detalle and "C" in i.detalle and "D" in i.detalle


def test_reglas_nuevas_en_el_catalogo() -> None:
    assert {r.CAMBIO_BRUSCO, r.RUPTURA, r.CAMBIO_FORMATO, r.FUENTE_RETRASADA} <= set(r.REGLAS)

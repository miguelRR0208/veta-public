"""Unidad: parámetros de gira y demanda (E11, decisiones del 12 nov)."""

from decimal import Decimal

import pytest

from veta.plataforma.dominio.configuracion import Parametros, ParametrosInvalidos, desde_valores


def test_parametros_de_gira_y_demanda() -> None:
    p = Parametros()
    assert (p.peso_quejas, p.prioritarios_n, p.meses_demanda, p.minimo_documentos_dolor) == (
        Decimal(0),
        10,
        12,
        3,
    )
    nuevo = desde_valores(p, {"peso_oportunidad": "30", "peso_quejas": "10", "prioritarios_n": "5"})
    assert (nuevo.peso_quejas, nuevo.prioritarios_n) == (Decimal(10), 5)
    cambio = p.diferencias(nuevo)["peso_quejas"]
    assert (Decimal(cambio["antes"]), Decimal(cambio["despues"])) == (Decimal(0), Decimal(10))
    malos = [
        {"peso_quejas": "5"},
        {"prioritarios_n": "0"},
        {"meses_demanda": "-1"},
        {"minimo_documentos_dolor": "0"},
        {"peso_quejas": "-5", "peso_oportunidad": "45"},
    ]
    for malo in malos:
        with pytest.raises(ParametrosInvalidos):
            desde_valores(p, malo)

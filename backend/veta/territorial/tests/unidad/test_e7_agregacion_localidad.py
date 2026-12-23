"""Unidad: agregación de localidad a municipio (E7, Sesión 1).

Los esperados se calculan en el test desde los mismos datos de entrada: sumas con `sum` y promedios
con su fórmula, nunca a mano. Localidades sintéticas con clave de municipio de 5 dígitos.
"""

from decimal import Decimal

import pytest

from veta.territorial.dominio.agregacion_localidad import (
    ValorLocalidad,
    agregar,
    promedio_ponderado,
    sumar_conteos,
)

# Tres localidades: dos en 32001 con dato y una en 32002 sin dato.
LOCALIDADES = (
    ValorLocalidad(municipio="32001", valor=Decimal("10"), peso=Decimal("100")),
    ValorLocalidad(municipio="32001", valor=Decimal("20"), peso=Decimal("300")),
    ValorLocalidad(municipio="32002", valor=None, peso=Decimal("50")),
)


def test_suma_solo_suma_los_datos_y_no_inventa_ceros() -> None:
    assert sumar_conteos(LOCALIDADES) == {
        "32001": sum(v.valor for v in LOCALIDADES if v.municipio == "32001" and v.valor is not None)
    }
    # 32002 no tiene ninguna localidad con dato: no aparece, ni con cero.
    assert "32002" not in sumar_conteos(LOCALIDADES)


def test_promedio_ponderado_usa_el_denominador() -> None:
    con_dato = [
        (v.valor, v.peso)
        for v in LOCALIDADES
        if v.municipio == "32001" and v.valor is not None and v.peso is not None
    ]
    esperado = sum(valor * peso for valor, peso in con_dato) / sum(peso for _, peso in con_dato)
    assert promedio_ponderado(LOCALIDADES)["32001"] == esperado
    # Sin denominador no hay promedio: 32002 queda sin valor, no con un promedio inventado.
    assert promedio_ponderado(LOCALIDADES)["32002"] is None


def test_promedio_sin_peso_es_none() -> None:
    assert promedio_ponderado((ValorLocalidad(municipio="32001", valor=Decimal("50")),)) == {"32001": None}


def test_agregar_elige_el_modo_del_indicador() -> None:
    assert agregar(LOCALIDADES, modo="suma") == sumar_conteos(LOCALIDADES)
    assert agregar(LOCALIDADES, modo="promedio_ponderado") == promedio_ponderado(LOCALIDADES)
    with pytest.raises(ValueError, match="modo"):
        agregar(LOCALIDADES, modo="mediana")

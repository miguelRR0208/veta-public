"""Unidad: leyenda del mapa en quintiles y orden de los ámbitos según la configuración de la campaña."""

from decimal import Decimal

import pytest

from veta.territorial.dominio.leyenda import Leyenda, clase_de, cortes_cuantiles
from veta.territorial.dominio.orden import ConfiguracionAmbito, ordenar_ambitos

D = Decimal


def test_quintiles_de_diez_valores() -> None:
    leyenda = cortes_cuantiles([D(n) for n in range(10, 0, -1)])
    assert leyenda == Leyenda(minimo=D(1), cortes=(D(2), D(4), D(6), D(8), D(10)))


def test_con_pocos_valores_distintos_hay_menos_clases() -> None:
    assert cortes_cuantiles([D(5), D(5), D(5)]).cortes == (D(5),)
    assert cortes_cuantiles([D(1), D(2), D(3)]).cortes == (D(1), D(2), D(3))


def test_los_vacios_no_cuentan_y_sin_valores_no_hay_leyenda() -> None:
    assert cortes_cuantiles([None, D(3), None, D(1)]).minimo == D(1)
    assert cortes_cuantiles([None, None]) == Leyenda(minimo=None, cortes=())


def test_clases_invalidas() -> None:
    with pytest.raises(ValueError, match="clases"):
        cortes_cuantiles([D(1)], clases=0)


def test_clase_de_un_valor() -> None:
    leyenda = Leyenda(minimo=D(1), cortes=(D(2), D(4), D(6)))
    assert [clase_de(v, leyenda) for v in (D(1), D(2), D("2.1"), D(6), None)] == [0, 0, 1, 2, None]


CATALOGO = ["poblacion", "economico", "empleo", "seguridad"]


def test_sin_configuracion_va_el_orden_del_catalogo() -> None:
    assert ordenar_ambitos(CATALOGO, []) == CATALOGO


def test_la_configuracion_ordena_oculta_y_deja_al_final_lo_no_configurado() -> None:
    configuracion = [
        ConfiguracionAmbito("seguridad", orden=1, visible=True),
        ConfiguracionAmbito("poblacion", orden=2, visible=True),
        ConfiguracionAmbito("economico", orden=3, visible=False),
    ]
    assert ordenar_ambitos(CATALOGO, configuracion) == ["seguridad", "poblacion", "empleo"]

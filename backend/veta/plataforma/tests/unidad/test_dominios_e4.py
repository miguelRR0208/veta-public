"""Unidad: los catálogos cerrados de E4 (D-25 segmento y D-26 cobertura) traen los valores del diccionario
y coinciden con los que usa el dominio de configuración. Si el diccionario cambia, esta prueba cambia primero.
"""

import csv
from collections import defaultdict

import pytest

from veta.plataforma.adaptadores.orm.semillas import CATALOGOS, RUTA_DOMINIOS
from veta.plataforma.dominio.configuracion import COBERTURAS, SEGMENTOS

ESPERADOS: dict[str, set[str]] = {
    "dom_segmento": {"base", "disputa", "recuperable", "perdida"},  # D-25
    "dom_cobertura": {"atendido", "solo_de_paso", "solo_de_palabra", "ignorado"},  # D-26
}


def _claves_del_csv() -> dict[str, set[str]]:
    claves: dict[str, set[str]] = defaultdict(set)
    with RUTA_DOMINIOS.open(encoding="utf-8") as archivo:
        for fila in csv.DictReader(archivo):
            claves[fila["catalogo"]].add(fila["clave"])
    return claves


@pytest.mark.parametrize("catalogo", sorted(ESPERADOS))
def test_el_csv_trae_exactamente_los_valores_del_diccionario(catalogo: str) -> None:
    assert _claves_del_csv()[catalogo] == ESPERADOS[catalogo]


@pytest.mark.parametrize("catalogo", sorted(ESPERADOS))
def test_cada_catalogo_tiene_su_tabla_en_oro(catalogo: str) -> None:
    assert CATALOGOS[catalogo]._meta.db_table == f'oro"."{catalogo}'


def test_el_dominio_de_configuracion_usa_los_mismos_valores() -> None:
    assert set(SEGMENTOS) == ESPERADOS["dom_segmento"]
    assert set(COBERTURAS) == ESPERADOS["dom_cobertura"]

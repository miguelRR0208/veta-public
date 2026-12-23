"""cargar_catalogos es idempotente y carga exactamente lo que trae el CSV (conteos calculados del archivo)."""

import csv
from collections import Counter

import pytest

from veta.plataforma.adaptadores.orm.semillas import CATALOGOS, RUTA_DOMINIOS, cargar_dominios


@pytest.mark.django_db
def test_carga_idempotente_y_completa() -> None:
    with RUTA_DOMINIOS.open(encoding="utf-8-sig", newline="") as archivo:
        esperados = Counter(fila["catalogo"] for fila in csv.DictReader(archivo))

    # Algunas migraciones siembran sus valores (p. ej. plataforma.0023, E8): solo se crean los que faltan.
    previos = sum(modelo._default_manager.count() for modelo in CATALOGOS.values())
    primera = cargar_dominios()
    assert primera.creados == sum(esperados.values()) - previos

    segunda = cargar_dominios()
    assert (segunda.creados, segunda.actualizados, segunda.desactivados) == (0, 0, 0)

    for nombre, modelo in CATALOGOS.items():
        assert modelo._default_manager.filter(activo=True).count() == esperados[nombre], nombre

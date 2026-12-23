"""Integración: la migración de E6 sobre una base que ya tiene conjuntos y cargas (como la del operador).

Regresa ingesta a 0011, borra los valores de D-53 (como en una base anterior a E6) y vuelve a migrar: los
conjuntos quedan `al_dia` y la última carga que pasó de cada versión queda vigente.
"""

from datetime import UTC, datetime

import pytest
from django.core.management import call_command
from django.db import connection

from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.ingesta.adaptadores.orm.plata import Carga
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos

pytestmark = pytest.mark.django_db(transaction=True)


def test_migracion_e6_con_conjuntos_y_cargas_existentes(catalogos: None) -> None:
    cargar_fuentes_y_conjuntos()
    conjunto = Conjunto.objects.order_by("pk").first()
    assert conjunto is not None
    version = Version.objects.create(
        conjunto=conjunto,
        sha256="e" * 64,
        ruta="ee/e.csv",
        nombre_original="e.csv",
        bytes=1,
        fecha_obtencion=datetime(2026, 11, 1, tzinfo=UTC),
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="procesada",
        ficha={},
    )
    vieja = Carga.objects.create(version=version, regla_version="rt18-viejas", estado_id="completa")
    nueva = Carga.objects.create(version=version, regla_version="rt18-nuevas", estado_id="parcial")
    Carga.objects.create(version=version, regla_version="rt18-detenida", estado_id="detenida")

    call_command("migrate", "ingesta", "0011_plata_lista_nominal", verbosity=0)
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM oro.dom_estado_fuente")
    # Todo hacia adelante, no solo ingesta: regresar ingesta a la 0011 desaplica también lo que depende de
    # ella (las migraciones de entorno de E10), y las pruebas que siguen necesitan la base completa.
    call_command("migrate", verbosity=0)

    assert set(Conjunto.objects.values_list("estado_fuente_id", flat=True)) == {"al_dia"}
    vigentes = list(Carga.objects.filter(version=version, vigente=True).values_list("pk", flat=True))
    assert vigentes == [max(vieja.pk, nueva.pk)]

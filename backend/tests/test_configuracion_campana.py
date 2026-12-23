"""Transversal: configuración por campaña del mapa y la ficha (RF-G-05, RF-M1-10): qué ámbitos ve, en qué
orden, y qué indicadores colorean el mapa. Datos de campaña: seguridad por fila (la suite RT-05 lo exige
para toda tabla con campana_id; aquí se prueba el comportamiento)."""

from collections.abc import Callable
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.territorial.adaptadores.orm.campana import AmbitoCampana, IndicadorMapa
from veta.territorial.adaptadores.orm.indicadores import Ambito, Indicador

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def dos_campanas(crear_campana: Callable[..., Any]) -> tuple[Any, Any]:
    call_command("cargar_fuentes", stdout=StringIO())
    call_command("cargar_indicadores", stdout=StringIO())
    return crear_campana("Campaña A", anio=2027), crear_campana("Campaña B", anio=2033)


def test_cada_campana_ve_solo_su_configuracion(dos_campanas: tuple[Any, Any]) -> None:
    a, b = dos_campanas
    ambito = Ambito.objects.get(clave="seguridad")
    with contexto_seguridad(None, [a.pk]):
        AmbitoCampana.objects.create(campana=a, ambito=ambito, orden=1, visible=True)
    with contexto_seguridad(None, [b.pk]):
        assert AmbitoCampana.objects.count() == 0
    with contexto_seguridad(None, [a.pk]):
        assert AmbitoCampana.objects.count() == 1


def test_un_solo_indicador_por_defecto_por_campana(dos_campanas: tuple[Any, Any]) -> None:
    a, _ = dos_campanas
    internet, agua = (
        Indicador.objects.get(clave="I-090.PCN_VPH_INTER"),
        Indicador.objects.get(clave="I-050.PCN_VPH_AGUADV"),
    )
    with contexto_seguridad(None, [a.pk]):
        IndicadorMapa.objects.create(campana=a, indicador=internet, orden=1, por_defecto=True)
        IndicadorMapa.objects.create(campana=a, indicador=agua, orden=2, por_defecto=False)
        with pytest.raises(IntegrityError), transaction.atomic():
            IndicadorMapa.objects.filter(indicador=agua).update(por_defecto=True)


def test_un_ambito_no_se_repite_en_la_misma_campana(dos_campanas: tuple[Any, Any]) -> None:
    a, _ = dos_campanas
    ambito = Ambito.objects.get(clave="empleo")
    with contexto_seguridad(None, [a.pk]):
        AmbitoCampana.objects.create(campana=a, ambito=ambito, orden=1, visible=True)
        with pytest.raises(IntegrityError), transaction.atomic():
            AmbitoCampana.objects.create(campana=a, ambito=ambito, orden=2, visible=False)

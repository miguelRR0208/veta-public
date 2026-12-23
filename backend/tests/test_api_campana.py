"""Transversal: la API de territorial respeta la configuración de la campaña activa (RF-G-05, RF-M1-10)."""

from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client

from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.territorial.adaptadores.orm.campana import AmbitoCampana, IndicadorMapa
from veta.territorial.adaptadores.orm.indicadores import Ambito, Indicador
from veta.territorial.tests.integracion.datos_sinteticos import sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def con_campana(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Callable[..., Any]
) -> tuple[Client, Any]:
    sembrar_lectura()
    campana = crear_campana("Campaña A")
    with contexto_seguridad(None, [campana.pk]):
        Miembro.objects.create(campana=campana, usuario=operador[0], rol_id="operador")
        AmbitoCampana.objects.create(campana=campana, ambito=Ambito.objects.get(clave="seguridad"), orden=1)
        AmbitoCampana.objects.create(
            campana=campana, ambito=Ambito.objects.get(clave="conectividad"), orden=2, visible=False
        )
        IndicadorMapa.objects.create(
            campana=campana,
            indicador=Indicador.objects.get(clave="I-047.PCN_DESP_INSEG"),
            orden=1,
            por_defecto=True,
        )
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    return cliente_verificado, campana


def test_los_ambitos_siguen_el_orden_y_la_visibilidad_de_la_campana(con_campana: tuple[Client, Any]) -> None:
    cliente, _ = con_campana
    claves = [a["clave"] for a in cliente.get("/api/indicadores").json()]
    assert claves[0] == "seguridad"
    assert "conectividad" not in claves


def test_el_indicador_por_defecto_es_el_de_la_campana(con_campana: tuple[Client, Any]) -> None:
    cliente, _ = con_campana
    por_defecto = [
        i["clave"]
        for a in cliente.get("/api/indicadores").json()
        for t in a["temas"]
        for i in t["indicadores"]
        if i["por_defecto"]
    ]
    assert por_defecto == ["I-047.PCN_DESP_INSEG"]


def test_la_ficha_oculta_los_ambitos_que_la_campana_oculta(con_campana: tuple[Client, Any]) -> None:
    cliente, _ = con_campana
    ambitos = [a["clave"] for a in cliente.get("/api/ficha/32001").json()["ambitos"]]
    # Seguridad primero (visible, orden 1); conectividad oculta no aparece; el resto, sin configurar,
    # sigue en el orden del catálogo — incluidos los ámbitos que solo traen huecos sin dato (E7).
    assert ambitos == ["seguridad", "economico", "agua", "migracion", "campo", "mineria_energia"]

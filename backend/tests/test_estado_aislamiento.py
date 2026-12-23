"""Transversal: «Mi estado» es de datos públicos y no cambia con la campaña activa (RF-G-03, ADR-043).

La campaña solo decide de qué entidad se trata: con una campaña de la misma entidad, el índice y la sección
son idénticos a los de una sesión sin campaña.
"""

from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client

from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.tests.integracion.datos_sinteticos import sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)
RUTAS = ("/api/estado/indice", "/api/estado/secciones/seguridad", "/api/estado/secciones/poblacion")


def test_la_respuesta_no_cambia_con_la_campana_activa(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Callable[..., Any]
) -> None:
    sembrar_lectura()
    cargar_estado()
    sin_campana = [cliente_verificado.get(ruta).json() for ruta in RUTAS]
    assert sin_campana[0]["entidad"]["cvegeo"] == "32"
    campana = crear_campana("Campaña A")
    with contexto_seguridad(None, [campana.pk]):
        Miembro.objects.create(campana=campana, usuario=operador[0], rol_id="operador")
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    assert [cliente_verificado.get(ruta).json() for ruta in RUTAS] == sin_campana

"""Transversal (PostGIS real): el panel solo consulta las tablas del discurso, los eventos y los hallazgos.

Nada se captura ni se corrige a mano en E2: los hechos entran por el paquete y los hallazgos por el comando
(la captura llega en E10). El panel exige contraseña y segundo factor (RT-04). Los hallazgos son de la campaña
activa de quien consulta (RT-05).
"""

from typing import Any

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db(transaction=True)

SOLO_CONSULTA = [
    "entorno/medio",
    "entorno/documento",
    "entorno/afirmacion",
    "entorno/propuesta",
    "entorno/cifracitada",
    "entorno/encuesta",
    "entorno/encuestaresultado",
    "entorno/trayectoria",
    "entorno/temadiscurso",
    "entorno/blanco",
    "entorno/discursocambio",
    "gira/evento",
    "gira/eventocambio",
    "hallazgos/hallazgo",
]


@pytest.mark.parametrize("modelo", SOLO_CONSULTA)
def test_se_puede_consultar_pero_no_agregar_cambiar_ni_borrar(
    cliente_verificado: Client, catalogos: None, modelo: str
) -> None:
    assert cliente_verificado.get(f"/admin/{modelo}/").status_code == 200
    assert cliente_verificado.get(f"/admin/{modelo}/add/").status_code == 403
    assert cliente_verificado.post(f"/admin/{modelo}/1/delete/").status_code in (403, 404)


def test_sin_segundo_factor_el_panel_no_muestra_nada(client: Client, catalogos: None) -> None:
    for modelo in SOLO_CONSULTA:
        assert client.get(f"/admin/{modelo}/").status_code == 302


def test_el_panel_no_permite_guardar_un_cambio(cliente_verificado: Client, catalogos: None) -> Any:
    r = cliente_verificado.post("/admin/entorno/afirmacion/1/change/", {"texto": "otro"})
    assert r.status_code in (403, 404)

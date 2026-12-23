"""Liga de partidos con su actor en la base: comando `ligar_partidos` con el repositorio del ORM.

Sin la liga el recálculo no da segmentos ni índice de prioridad; el comando la completa por clave sin tocar lo
ligado a mano en el panel.
"""

from io import StringIO
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command

from veta.territorial.adaptadores.orm.electoral import Partido

pytestmark = pytest.mark.django_db(transaction=True)

Actor = apps.get_model("plataforma", "Actor")


@pytest.fixture
def catalogo(catalogos: None) -> dict[str, Any]:
    pa = Actor.objects.create(clave="pa", nombre="Partido A", tipo_id="partido_coalicion")
    pb = Actor.objects.create(clave="pb", nombre="Partido B", tipo_id="partido_coalicion")
    otro = Actor.objects.create(clave="otro", nombre="Otro", tipo_id="partido_coalicion")
    Partido.objects.create(clave="pa", nombre="PA")
    Partido.objects.create(clave="pb", nombre="PB", actor=otro)  # ligado a mano a otro actor
    Partido.objects.create(clave="loc", nombre="LOC")  # sin actor con su clave
    return {"pa": pa, "pb": pb, "otro": otro}


def _actor(clave: str) -> int | None:
    return Partido.objects.get(clave=clave).actor_id


def test_el_comando_liga_por_clave_y_dice_lo_que_falta(catalogo: dict[str, Any]) -> None:
    salida = StringIO()
    call_command("ligar_partidos", stdout=salida)
    assert _actor("pa") == catalogo["pa"].pk
    assert _actor("pb") == catalogo["otro"].pk
    assert _actor("loc") is None
    assert "Ligados: pa." in salida.getvalue()
    assert "loc" in salida.getvalue()


def test_el_comando_es_idempotente(catalogo: dict[str, Any]) -> None:
    call_command("ligar_partidos", stdout=StringIO())
    salida = StringIO()
    call_command("ligar_partidos", stdout=salida)
    assert "Ligados: ninguno." in salida.getvalue()
    assert _actor("pa") == catalogo["pa"].pk

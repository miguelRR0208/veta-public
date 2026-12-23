"""Panel de partidos: el ámbito vacío se guarda como nulo, no como texto vacío.

`oro.partido.ambito` solo admite nulo, «nacional» o «local» (restricción `partido_ambito_valido`). Al ligar un
partido con su actor desde la lista del panel, el ámbito vacío se mandaba como «» y la base rechazaba la fila.
"""

from typing import Any

import pytest
from django.apps import apps
from django.test import Client
from django.urls import reverse

from veta.territorial.adaptadores.orm.electoral import Partido

pytestmark = pytest.mark.django_db(transaction=True)

Actor = apps.get_model("plataforma", "Actor")
LISTA = "admin:territorial_partido_changelist"


@pytest.fixture
def partidos(operador: Any) -> dict[str, Any]:
    actor = Actor.objects.create(clave="partido_a", nombre="Partido A", tipo_id="partido_coalicion")
    a = Partido.objects.create(clave="pa", nombre="PA")
    b = Partido.objects.create(clave="pb", nombre="PB")
    return {"actor": actor, "a": a, "b": b}


def _fila(i: int, partido: Partido, actor: str, ambito: str) -> dict[str, str]:
    return {
        f"form-{i}-id": str(partido.pk),
        f"form-{i}-nombre": partido.nombre,
        f"form-{i}-ambito": ambito,
        f"form-{i}-actor": actor,
    }


def test_ligar_el_actor_desde_la_lista_sin_ambito_guarda_nulo(
    cliente_verificado: Client, partidos: dict[str, Any]
) -> None:
    datos = {
        "form-TOTAL_FORMS": "2",
        "form-INITIAL_FORMS": "2",
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
        "_save": "Guardar",
        **_fila(0, partidos["a"], str(partidos["actor"].pk), ""),
        **_fila(1, partidos["b"], "", ""),
    }
    respuesta = cliente_verificado.post(reverse(LISTA), datos)
    assert respuesta.status_code == 302
    a = Partido.objects.get(pk=partidos["a"].pk)
    b = Partido.objects.get(pk=partidos["b"].pk)
    assert a.actor_id == partidos["actor"].pk
    assert a.ambito is None
    assert b.ambito is None


def test_el_ambito_solo_ofrece_los_valores_validos(
    cliente_verificado: Client, partidos: dict[str, Any]
) -> None:
    url = reverse("admin:territorial_partido_change", args=[partidos["a"].pk])
    campo = cliente_verificado.get(url).context["adminform"].form.fields["ambito"]
    assert [valor for valor, _ in campo.choices] == ["", "nacional", "local"]
    datos = {"nombre": "PA", "ambito": "local", "actor": "", "vigente_desde": "", "vigente_hasta": ""}
    assert cliente_verificado.post(url, datos).status_code == 302
    assert Partido.objects.get(pk=partidos["a"].pk).ambito == "local"

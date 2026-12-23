"""Transversal (PostGIS real): la cadena del discurso por el despachador real del outbox (ADR-015).

`fuente.version_cargada` → `entorno` importa el paquete y publica `discurso.documentos_importados` →
`gira` importa los eventos y publica `gira.eventos_importados`. Cada eslabón es idempotente y se
entrega «al menos una vez». Datos sintéticos.
"""

from typing import Any

import pytest
from django.apps import apps
from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.entorno.adaptadores.orm.discurso import Afirmacion, Documento, Encuesta
from veta.entorno.tests.integracion.test_importacion_discurso import _csv, _miembros, _version
from veta.gira.adaptadores.orm.eventos import Evento
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.plataforma.aplicacion import operacion

Conjunto = apps.get_model("ingesta", "Conjunto")
Version = apps.get_model("ingesta", "Version")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")

pytestmark = pytest.mark.django_db(transaction=True)

COLUMNAS_EVENTO = [
    "evento_id",
    "actor_id",
    "fecha",
    "fecha_es_publicacion",
    "municipio_clave",
    "localidad",
    "tipo",
    "con_quien",
    "doc_id",
    "notas",
]
EVENTO = {
    "evento_id": "ev-0001",
    "actor_id": "actor_a",
    "fecha": "2026-10-14",
    "fecha_es_publicacion": "no",
    "municipio_clave": "32010",
    "localidad": "",
    "tipo": "reunion",
    "con_quien": "",
    "doc_id": "d-1",
    "notas": "",
}


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Any) -> Any:
    from django.core.management import call_command

    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _despachar_todo() -> None:
    for _ in range(6):  # un eslabón por vuelta; se detiene cuando no queda nada pendiente
        if despachar_outbox().entregados == 0:
            return


def test_un_paquete_recorre_toda_la_cadena_sin_intervencion(conjunto: Any, settings: Any) -> None:
    miembros = _miembros()
    miembros["tablas/eventos.csv"] = _csv([EVENTO], COLUMNAS_EVENTO)
    v = _version(conjunto, settings, miembros)
    with transaction.atomic():
        operacion.publicar(
            EventoDominio(
                "fuente.version_cargada", {"version_id": v, "conjunto_id": conjunto.pk}, f"version:{v}"
            )
        )

    _despachar_todo()

    assert (
        Documento.objects.count() == 2 and Afirmacion.objects.count() == 2 and Encuesta.objects.count() == 1
    )
    assert Evento.objects.count() == 1 and Evento.objects.get().version_id == v
    entregados = OutboxOrm.objects.filter(entregado_en__isnull=False).values_list("evento", flat=True)
    # E8: el paquete trae una cifra citada y el cotejo la deja con su estado calculado.
    assert sorted(entregados) == [
        "discurso.cifras_cotejadas",
        "discurso.documentos_importados",
        "fuente.version_cargada",
        "gira.eventos_importados",
    ]
    assert Version.objects.get(pk=v).estado_id == "procesada"


def test_entregar_otra_vez_la_cadena_no_duplica_nada(conjunto: Any, settings: Any) -> None:
    miembros = _miembros()
    miembros["tablas/eventos.csv"] = _csv([EVENTO], COLUMNAS_EVENTO)
    v = _version(conjunto, settings, miembros)
    for _ in range(2):  # el mismo evento publicado dos veces: la clave de idempotencia lo deja en uno
        with transaction.atomic():
            operacion.publicar(
                EventoDominio(
                    "fuente.version_cargada", {"version_id": v, "conjunto_id": conjunto.pk}, f"version:{v}"
                )
            )
    _despachar_todo()
    assert (Documento.objects.count(), Evento.objects.count()) == (2, 1)
    assert OutboxOrm.objects.filter(evento="discurso.documentos_importados").count() == 1

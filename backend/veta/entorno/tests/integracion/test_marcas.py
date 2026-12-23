"""Integración: marcas de revisión (E9, sesión 2; RF-M3-05) por la API y el panel. Solo dejan el caso para
revisión humana (R6, R7); la bitácora no guarda la nota (R9). Datos sintéticos."""

from typing import Any

import pytest
from django.apps import apps
from django.urls import reverse

from veta.entorno.adaptadores.orm.conversacion import MarcaRevision
from veta.entorno.dominio.marcas import EntradaMarca, MarcaInvalida, validar
from veta.entorno.tests.integracion import test_conversacion_api as api
from veta.entorno.tests.integracion import test_conversacion_lector as datos
from veta.plataforma.aplicacion import seguridad

pytestmark = pytest.mark.django_db(transaction=True)
conjunto = datos.conjunto
cliente = api.cliente

MARCA = {
    "tipo": "posible_desinformacion",
    "motivo": "dato_contradicho",
    "objeto_tipo": "afirmacion",
    "objeto_clave": "lote_001-003",
    "nota": "La cifra no coincide con la fuente oficial.",
}


def test_la_marca_valida_sus_catalogos_y_el_largo_de_la_nota() -> None:
    malas = [
        EntradaMarca("x", "otro", "afirmacion", "a"),
        EntradaMarca("posible_desinformacion", "x", "afirmacion", "a"),
        EntradaMarca("posible_desinformacion", "otro", "persona", "a"),
        EntradaMarca("posible_desinformacion", "otro", "afirmacion", " "),
        EntradaMarca("posible_desinformacion", "otro", "afirmacion", "a", "x" * 1001),
    ]
    for e in malas:
        with pytest.raises(MarcaInvalida):
            validar(e, {"posible_desinformacion"}, {"otro"})


def test_marcar_revisar_y_listar_por_la_api(
    cliente: Any, conjunto: Any, settings: Any, operador: tuple[Any, Any]
) -> None:
    datos._importar(conjunto, settings)
    r = cliente.post("/api/entorno/marcas", MARCA, content_type="application/json")
    assert r.status_code == 200, r.content
    marca = r.json()
    assert marca["estado"] == "marcada" and marca["objeto_clave"] == MARCA["objeto_clave"]
    assert cliente.post("/api/entorno/marcas", MARCA, content_type="application/json").status_code == 409
    otra = {**MARCA, "objeto_clave": "no-existe"}
    assert cliente.post("/api/entorno/marcas", otra, content_type="application/json").status_code == 404
    mala = {**MARCA, "motivo": "inventado"}
    assert cliente.post("/api/entorno/marcas", mala, content_type="application/json").status_code == 422
    r = cliente.post(
        f"/api/entorno/marcas/{marca['id']}/estado", {"estado": "descartada"}, content_type="application/json"
    )
    assert r.status_code == 200 and r.json()["estado"] == "descartada" and r.json()["revisado_en"]
    lista = cliente.get("/api/entorno/marcas").json()
    assert [m["id"] for m in lista["marcas"]] == [marca["id"]] and "R2" in lista["aviso"]
    Bitacora = apps.get_model("plataforma", "BitacoraOrm")
    with seguridad.con_contexto(operador[0].pk, [cliente.session[api.CLAVE_SESION_CAMPANA]]):
        entradas = list(Bitacora.objects.filter(objeto_tipo="campana.marca_revision", objeto_id=marca["id"]))
    assert sorted(e.accion_id for e in entradas) == ["alta", "cambio"]
    assert all(MARCA["nota"] not in str(e.detalle) for e in entradas)


def test_la_accion_del_panel_marca_una_afirmacion(
    cliente: Any, conjunto: Any, settings: Any, operador: tuple[Any, Any]
) -> None:
    datos._importar(conjunto, settings)
    url = reverse("admin:entorno_afirmacion_marcar", args=["lote_001-003"])
    assert cliente.get(url).status_code == 200
    r = cliente.post(url, {"motivo": "cita_fuera_de_contexto", "nota": "Recortada."})
    assert r.status_code == 302
    with seguridad.con_contexto(operador[0].pk, [cliente.session[api.CLAVE_SESION_CAMPANA]]):
        (m,) = MarcaRevision.objects.all()
    assert (m.tipo_id, m.motivo_id, m.objeto_clave) == (
        "posible_desinformacion",
        "cita_fuera_de_contexto",
        "lote_001-003",
    )

"""Consolidar propuestas nacidas en VETA (E9, sesión 2; RF-M3-12): reglas del dominio y la página «Propuestas»
del panel de punta a punta. Datos sintéticos; los esperados salen de lo importado."""

from typing import Any

import pytest
from django.apps import apps
from django.urls import reverse

from veta.entorno.adaptadores.orm.discurso import Afirmacion, Propuesta
from veta.entorno.adaptadores.orm.lector_conversacion import LectorConversacionOrm
from veta.entorno.dominio.consolidar import (
    AfirmacionPorConsolidar,
    ConsolidacionInvalida,
    EntradaPropuesta,
    avisos_de_tema,
    siguiente_id,
    validar,
)
from veta.entorno.tests.integracion import test_conversacion_api as api
from veta.entorno.tests.integracion import test_conversacion_lector as datos

conjunto = datos.conjunto
cliente = api.cliente

A1 = AfirmacionPorConsolidar("l-1", "actor_a", "propuesta", "agua", "propuesta", ("32010",), False)
A2 = AfirmacionPorConsolidar(
    "l-2", "actor_a", "compromiso", "agua", "idea_general", ("32056", "32010"), False
)
OPC = {"temas": {"agua"}, "concreciones": {"propuesta", "idea_general"}}


def test_la_propuesta_junta_los_municipios_de_sus_afirmaciones() -> None:
    p = validar(
        EntradaPropuesta(("l-1", "l-2", "l-1"), " Más  presas ", "agua", "propuesta", True), [A1, A2], **OPC
    )
    assert (p.actor, p.afirmaciones, p.descripcion) == ("actor_a", ("l-1", "l-2"), "Más presas")
    assert p.municipios == tuple(sorted(set(A1.municipios) | set(A2.municipios)))


@pytest.mark.parametrize(
    ("leidas", "entrada", "campo"),
    [
        ([A1], EntradaPropuesta((), "Más presas", "agua", "propuesta", True), "afirmaciones"),
        ([A1], EntradaPropuesta(("l-9",), "Más presas", "agua", "propuesta", True), "afirmaciones"),
        ([A1, AfirmacionPorConsolidar("l-3", "actor_b", "propuesta", "agua", "propuesta", (), False)],
         EntradaPropuesta(("l-1", "l-3"), "Más presas", "agua", "propuesta", True), "afirmaciones"),
        ([AfirmacionPorConsolidar("l-4", "actor_a", "ataque", "agua", "idea_general", (), False)],
         EntradaPropuesta(("l-4",), "Más presas", "agua", "propuesta", True), "afirmaciones"),
        ([AfirmacionPorConsolidar("l-5", "actor_a", "propuesta", "agua", "propuesta", (), True)],
         EntradaPropuesta(("l-5",), "Más presas", "agua", "propuesta", True), "afirmaciones"),
        ([A1], EntradaPropuesta(("l-1",), "Ma", "agua", "propuesta", True), "descripcion"),
        ([A1], EntradaPropuesta(("l-1",), "Más presas", "otro", "propuesta", True), "tema"),
        ([A1], EntradaPropuesta(("l-1",), "Más presas", "agua", "inventada", True), "concrecion"),
        ([A1], EntradaPropuesta(("l-1",), "Más presas", "agua", "propuesta", False), "es_de_gobierno"),
    ],
)  # fmt: skip
def test_lo_que_no_se_puede_consolidar_se_dice(
    leidas: list[AfirmacionPorConsolidar], entrada: EntradaPropuesta, campo: str
) -> None:
    with pytest.raises(ConsolidacionInvalida) as e:
        validar(entrada, leidas, **OPC)
    assert any(x.startswith(f"{campo}:") for x in e.value.errores), e.value.errores


def test_avisos_de_tema_y_ids_sin_nombres() -> None:
    ambitos = {"agua": "Agua y medio ambiente", "alianza": "Electoral y político", "estilo": None}
    assert avisos_de_tema("agua", ambitos) == []
    assert "electoral" in avisos_de_tema("alianza", ambitos)[0]
    assert "no tiene ámbito" in avisos_de_tema("estilo", ambitos)[0]
    assert siguiente_id(2026, ["prop-x-01", "prop-2026-0007", "prop-2025-0099"]) == "prop-2026-0008"


@pytest.mark.django_db(transaction=True)
def test_consolidar_desde_el_panel_y_convivir_con_el_paquete(
    cliente: Any, conjunto: Any, settings: Any
) -> None:
    datos._importar(conjunto, settings)
    lector = LectorConversacionOrm()
    ligadas = {k for p in lector.propuestas() for k in p.afirmaciones}
    pendientes = [
        m
        for m in lector.menciones(None, None)
        if m.tipo in ("propuesta", "compromiso") and m.clave not in ligadas
    ]
    assert pendientes
    url = reverse("admin:entorno_propuesta_consolidar")
    pagina = cliente.get(url).content.decode()
    assert all(m.clave in pagina for m in pendientes)
    elegida = pendientes[0]
    formulario = {
        "afirmacion": [elegida.clave], "descripcion": "Cuidar el agua del municipio", "tema": elegida.tema,
        "concrecion": "propuesta", "es_de_gobierno": "on", "confirmo_tema": "on",
    }  # fmt: skip
    r = cliente.post(url, formulario)
    assert r.status_code == 302, r.content.decode()[-1500:]
    nueva = Propuesta.objects.get(afirmaciones__afirmacion__afirmacion_id=elegida.clave)
    assert (
        nueva.propuesta_id.startswith("prop-")
        and nueva.primera_version.conjunto.nombre == "Captura de propuestas"
    )
    assert set(nueva.municipios.values_list("cvegeo", flat=True)) == set(elegida.municipios)
    assert (
        apps.get_model("plataforma", "OutboxOrm")
        .objects.filter(evento="discurso.propuesta_consolidada")
        .exists()
    )
    leida = next(p for p in lector.propuestas() if p.clave == nueva.propuesta_id)
    assert leida.afirmaciones == (elegida.clave,)
    assert cliente.post(url, formulario).status_code == 200  # ya está en una propuesta

    datos._importar(conjunto, settings, " (corregido)")  # un paquete nuevo que no la trae no la toca
    nueva.refresh_from_db()
    assert nueva.vigente

    lista = reverse("admin:entorno_propuesta_changelist")
    de_paquete = Propuesta.objects.exclude(pk=nueva.pk).first()
    assert de_paquete is not None
    cliente.post(lista, {"action": "retirar", "_selected_action": [nueva.pk, de_paquete.pk]})
    nueva.refresh_from_db()
    de_paquete.refresh_from_db()
    assert not nueva.vigente and de_paquete.vigente
    assert Afirmacion.objects.get(afirmacion_id=elegida.clave).vigente

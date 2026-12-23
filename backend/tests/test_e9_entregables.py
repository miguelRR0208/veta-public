"""Integración (PostGIS real): reporte semanal y ficha de rival por la API de exportaciones (E9, sesión 4).

Datos sintéticos del paquete de `test_e9_reglas` (actores y medios ficticios). Lo esperado se calcula desde
las menciones que lee entorno o desde los datos de la prueba, nunca a mano.
"""

from datetime import date, timedelta
from typing import Any

import pytest
from django.utils import timezone

from tests.test_e9_reglas import AFIRMACIONES, FECHAS, _campana, _importar
from veta.entorno.adaptadores.orm.lector_conversacion import LectorConversacionOrm
from veta.entorno.dominio import conversacion as c
from veta.entorno.tests.integracion import test_conversacion_api as api
from veta.entorno.tests.integracion.test_conversacion_lector import conjunto as conjunto
from veta.entregables.dominio.entregable import NOTA_CONVERSACION, TOPE_CONVERSACION, ultima_semana_cerrada

pytestmark = pytest.mark.django_db(transaction=True)

LUNES = date(2026, 10, 19)  # la semana de las afirmaciones 2 a 5 del paquete


@pytest.fixture
def cliente(
    conjunto: Any, settings: Any, cliente_verificado: Any, operador: tuple[Any, Any], crear_campana: Any
) -> Any:
    _importar(conjunto, settings)
    campana = _campana(crear_campana, operador[0], "Campaña de los entregables")
    sesion = cliente_verificado.session
    sesion[api.CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    return cliente_verificado


def _previa(cliente: Any, **datos: Any) -> Any:
    cuerpo = {"formato": "pdf", "destinatario": "Equipo de campaña", **datos}
    return cliente.post("/api/exportaciones/vista-previa", cuerpo, content_type="application/json")


def test_el_reporte_semanal_abre_con_lo_que_se_dice_del_candidato(cliente: Any) -> None:
    r = _previa(cliente, tipo="reporte_semanal", semana=LUNES.isoformat())
    assert r.status_code == 200, r.content
    d = r.json()
    fin = LUNES + timedelta(days=6)
    semana = [m for m in LectorConversacionOrm().menciones(LUNES, fin)]
    assert (
        d["semana"] == {"inicio": LUNES.isoformat(), "fin": fin.isoformat()}
        and d["nota"] == NOTA_CONVERSACION
    )
    assert d["base"]["afirmaciones"] == len(semana)
    de = c.lo_que_dicen_de(semana, "actor_a")
    assert d["candidato"]["dicen_de"]["afirmaciones"] == len(de)
    assert d["candidato"]["dice"]["afirmaciones"] == len(c.lo_que_dice(semana, "actor_a"))
    [rival] = d["rivales"]
    dice_b = c.lo_que_dice(semana, "actor_b")
    assert rival["dice"]["afirmaciones"] == len(dice_b)
    assert len(rival["citas"]) == min(len(dice_b), TOPE_CONVERSACION)
    assert rival["citas_mas"] == len(dice_b) - len(rival["citas"])
    for cita in rival["citas"]:
        assert cita["localizador"] == "§1" and "#:~:text=" in cita["enlace"]
        assert cita["medio"] and cita["texto"] and cita["fecha"] >= LUNES.isoformat()
    ataques = sum(
        1 for f in AFIRMACIONES if f["tipo"] == "ataque" and LUNES.isoformat() <= FECHAS[int(f["doc_id"][2:])]
    )
    assert sum(x["afirmaciones"] for x in rival["ataques"]) == ataques
    # Propuestas nuevas: las afirmaciones de propuesta por consolidar publicadas en la semana.
    nuevas = [f for f in AFIRMACIONES if f["tipo"] == "propuesta"]
    assert len(d["propuestas"]) + d["propuestas_mas"] == len(nuevas)
    assert d["encuestas"] == [] and "Medio: Medio A" in d["fuentes"]


def test_sin_semana_toma_la_ultima_cerrada_y_una_abierta_no_se_exporta(cliente: Any) -> None:
    ultima = ultima_semana_cerrada(timezone.localdate())
    r = _previa(cliente, tipo="reporte_semanal")
    assert r.status_code == 200 and r.json()["semana"]["inicio"] == ultima.isoformat()
    abierta = ultima + timedelta(weeks=1)
    assert _previa(cliente, tipo="reporte_semanal", semana=abierta.isoformat()).status_code == 422
    assert (
        _previa(cliente, tipo="reporte_semanal", semana=(LUNES + timedelta(days=1)).isoformat()).status_code
        == 422
    )


def test_la_ficha_de_rival_compara_solo_temas_de_los_dos(cliente: Any) -> None:
    r = _previa(cliente, tipo="ficha_rival", actor="actor_b")
    assert r.status_code == 200, r.content
    d = r.json()
    hoy = timezone.localdate()
    todas = LectorConversacionOrm().menciones(date.fromisoformat(d["periodo"]["inicio"]), hoy)
    assert d["periodo"]["fin"] == hoy.isoformat()
    assert d["actor"] == "Actor B" and d["candidato"] == "Actor A"
    assert d["dice"]["afirmaciones"] == len(c.lo_que_dice(todas, "actor_b"))
    comunes = {m.tema for m in todas if m.actor == "actor_a"} & {
        m.tema for m in todas if m.actor == "actor_b"
    }
    assert {t["tema"].lower() for t in d["temas"]} == comunes
    assert d["comparabilidad"]["texto"] and d["fuerza"] == []  # sin candidaturas cargadas
    assert d["propuestas"]["por_consolidar"] == sum(
        1 for f in AFIRMACIONES if f["actor"] == "actor_b" and f["tipo"] == "propuesta"
    )
    assert _previa(cliente, tipo="ficha_rival", actor="no_existe").status_code == 404


def test_las_opciones_dan_semanas_cerradas_y_rivales(cliente: Any) -> None:
    r = cliente.get("/api/exportaciones/opciones")
    assert r.status_code == 200
    d = r.json()
    ultima = ultima_semana_cerrada(timezone.localdate())
    assert d["semanas"][0] == ultima.isoformat() and all(
        date.fromisoformat(x).weekday() == 0 for x in d["semanas"]
    )
    assert d["rivales"] == [{"clave": "actor_b", "nombre": "Actor B"}]

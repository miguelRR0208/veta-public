"""Integración: rutas `/api/entorno/...` de la conversación (E9, sesión 2) con sesión, segundo factor y
campaña activa. Datos sintéticos; los esperados salen del lector sobre lo importado."""

from datetime import date, timedelta
from typing import Any

import pytest

from veta.entorno.adaptadores.orm.lector_conversacion import LectorConversacionOrm
from veta.entorno.aplicacion.conversacion import AVISO_R10
from veta.entorno.dominio import conversacion as c
from veta.entorno.tests.integracion import test_conversacion_lector as datos

pytestmark = pytest.mark.django_db(transaction=True)
conjunto = datos.conjunto  # el mismo fixture

DESDE, HASTA = "2026-09-01", "2026-10-31"
CLAVE_SESION_CAMPANA = "campana_activa_id"  # la del middleware de plataforma


@pytest.fixture
def cliente(cliente_verificado: Any, operador: tuple[Any, Any], crear_campana: Any) -> Any:
    campana = crear_campana("Campaña de prueba", miembros=(operador[0],))
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    return cliente_verificado


def _get(cliente: Any, ruta: str, **params: str) -> Any:
    return cliente.get(f"/api/entorno/{ruta}", params)


def test_sin_campana_activa_no_hay_conversacion(cliente_verificado: Any) -> None:
    assert _get(cliente_verificado, "temas").status_code == 403


def test_las_menciones_separan_lo_que_dice_y_lo_que_dicen_de(
    cliente: Any, conjunto: Any, settings: Any
) -> None:
    datos._importar(conjunto, settings)
    todas = LectorConversacionOrm().menciones(None, None)
    r = _get(cliente, "menciones", actor="actor_b", desde=DESDE, hasta=HASTA)
    assert r.status_code == 200, r.content
    cuerpo = r.json()
    assert cuerpo["aviso"] == AVISO_R10
    assert cuerpo["dice"]["afirmaciones"] == len(c.lo_que_dice(todas, "actor_b"))
    assert cuerpo["dicen_de"]["claves"] == sorted(m.clave for m in c.lo_que_dicen_de(todas, "actor_b"))
    assert {x["clave"] for x in cuerpo["recientes_dicen_de"]} == set(cuerpo["dicen_de"]["claves"])
    detalle = {
        d.clave: d for d in LectorConversacionOrm().detalle([x["clave"] for x in cuerpo["recientes_dice"]])
    }
    for x in cuerpo["recientes_dice"]:
        assert x["enlace"] == detalle[x["clave"]].enlace
        assert x["municipios"] == list(detalle[x["clave"]].municipios)


def test_las_siete_rutas_responden_con_su_base(cliente: Any, conjunto: Any, settings: Any) -> None:
    datos._importar(conjunto, settings)
    lunes = c.semana(min(m.fecha for m in LectorConversacionOrm().menciones(None, None)))
    periodo = {"desde": DESDE, "hasta": HASTA}
    for ruta, params in [
        ("narrativas", periodo),
        ("alertas", {"semana": lunes.isoformat()}),
        ("temas", periodo),
        ("propuestas/actor_a", {}),
        ("rivales/actor_b", periodo),
        ("actividad/actor_b", periodo),
        ("percepcion", periodo),
        ("lectura", periodo),
    ]:
        r = _get(cliente, ruta, **params)
        assert r.status_code == 200, (ruta, r.content)
    temas = _get(cliente, "temas", **periodo).json()
    assert temas["periodo"] == periodo and temas["aviso"] == AVISO_R10
    alertas = _get(cliente, "alertas", semana=lunes.isoformat()).json()
    assert alertas["coordinadas"] and alertas["coordinadas"][0]["medios_propios"] == ["Medio P"]
    # sin pedirlo, la alerta no trae citas (Panorama solo usa el conteo)
    assert alertas["citas"] == {}
    # con `citas`, cada alerta trae sus afirmaciones más recientes, con su medio y fecha
    con_citas = _get(cliente, "alertas", semana=lunes.isoformat(), citas="true").json()
    citas = con_citas["citas"]
    assert citas and all(c["medio"] and c["fecha"] for c in citas.values())
    detalle = {
        d.clave: d
        for d in LectorConversacionOrm().detalle([k for x in con_citas["alertas"] for k in x["claves"]])
    }
    for x in con_citas["alertas"]:
        recientes = sorted(x["claves"], key=lambda k: (detalle[k].fecha, k), reverse=True)[:6]
        assert {k for k in x["claves"] if k in citas} >= set(recientes)
    # la percepción no trae URL ni notas (R5); el municipio inválido y los límites fuera de rango dan 422
    percepcion = _get(cliente, "percepcion", **periodo).json()
    assert percepcion["aviso"] == AVISO_R10 and set(percepcion["por_tono"]) == {
        "favorable",
        "desfavorable",
        "mixto",
    }
    assert all("url" not in x and "notas" not in x for x in percepcion["recientes"])
    assert _get(cliente, "percepcion", municipio="123").status_code == 422
    assert _get(cliente, "percepcion", limite="501").status_code == 422
    assert _get(cliente, "menciones", actor="actor_b", limite="0").status_code == 422
    assert _get(cliente, "menciones", actor="actor_b", limite="501").status_code == 422
    # el modo lectura junta todo en una lectura, con su aviso (R10) y sin URL en los juicios (R5)
    lectura = _get(cliente, "lectura", **periodo).json()
    assert lectura["aviso"] == AVISO_R10 and lectura["candidato"] == temas["candidato"]
    assert {r["actor"] for r in lectura["rivales"]} <= set(temas["contendientes"])
    assert all("url" not in p for p in (lectura["de_candidato"] or {}).get("en_contra", []))
    propuestas = _get(cliente, "propuestas/actor_a").json()
    ligadas = {k for p in propuestas["propuestas"] for k in p["afirmaciones"]}
    assert set(propuestas["respaldo"]) == ligadas
    assert all(c["documento"] and c["fecha"] for c in propuestas["respaldo"].values())
    actividad = _get(cliente, "actividad/actor_b", **periodo).json()
    assert actividad["semanas"][0]["semana"] == c.semana(date.fromisoformat(DESDE)).isoformat()


def test_errores_claros(cliente: Any, conjunto: Any, settings: Any) -> None:
    datos._importar(conjunto, settings)
    assert _get(cliente, "menciones", actor="actor_z").status_code == 404
    assert _get(cliente, "rivales/actor_z").status_code == 404
    assert _get(cliente, "temas", desde=HASTA, hasta=DESDE).status_code == 422
    martes = c.semana(date(2026, 10, 1)) + timedelta(days=1)
    assert _get(cliente, "alertas", semana=martes.isoformat()).status_code == 422
    assert _get(cliente, "menciones", actor="actor_b", municipio="Fresnillo").status_code == 422


def test_menciones_y_narrativas_por_municipio(cliente: Any, conjunto: Any, settings: Any) -> None:
    datos._importar(conjunto, settings)
    todas = LectorConversacionOrm().menciones(date.fromisoformat(DESDE), date.fromisoformat(HASTA))
    cvegeo = next(cv for m in todas for cv in m.municipios)
    aqui = [m for m in todas if cvegeo in m.municipios]
    actor = aqui[0].actor
    periodo = {"desde": DESDE, "hasta": HASTA, "municipio": cvegeo}
    r = _get(cliente, "menciones", actor=actor, **periodo).json()
    assert r["municipio"] == cvegeo
    assert r["dice"]["claves"] == sorted(m.clave for m in c.lo_que_dice(aqui, actor))
    n = _get(cliente, "narrativas", **periodo).json()
    assert n["total"]["afirmaciones"] == len(aqui)
    assert n["sin_municipio"] == sum(1 for m in todas if not m.municipios)


def test_todo_el_periodo_empieza_en_la_primera_afirmacion(cliente: Any, conjunto: Any, settings: Any) -> None:
    datos._importar(conjunto, settings)
    primera = min(m.fecha for m in LectorConversacionOrm().menciones(None, None))
    for ruta, extra in [
        ("temas", {}),
        ("narrativas", {}),
        ("menciones", {"actor": "actor_b"}),
        ("rivales/actor_b", {}),
        ("actividad/actor_b", {}),
    ]:
        r = _get(cliente, ruta, todo="true", hasta=HASTA, **extra)
        assert r.status_code == 200, (ruta, r.content)
        assert r.json()["periodo"] == {"desde": primera.isoformat(), "hasta": HASTA}, ruta

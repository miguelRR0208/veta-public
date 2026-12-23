# ruff: noqa: F811  (el fixture `entorno` se importa de test_recoleccion_prensa)
"""Recolección programada por campaña, panel de la recolección y edición de medios (E10, sesión 3).

Fuente falsa de `test_recoleccion_prensa` (nada sale a la red).
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.apps import apps
from django.test import Client
from django.urls import reverse

from veta.entorno.adaptadores.orm.discurso import Medio
from veta.entorno.adaptadores.orm.recoleccion import BusquedaDiscurso, RecoleccionCampana
from veta.entorno.adaptadores.tareas import recoleccion as tareas
from veta.entorno.aplicacion import recolectar
from veta.entorno.tests.integracion.test_recoleccion_prensa import entorno  # noqa: F401
from veta.plataforma.aplicacion import seguridad

Version = apps.get_model("ingesta", "Version")

pytestmark = pytest.mark.django_db(transaction=True)

LUNES_6 = datetime(2026, 11, 9, 6, 0, tzinfo=UTC)


def _corridas() -> int:
    return Version.objects.filter(conjunto__nombre=recolectar.CONJUNTO).count()


def test_dos_campanas_el_mismo_dia_hacen_una_sola_corrida(
    entorno: dict[str, Any], crear_campana: Any, operador: tuple[Any, Any]
) -> None:
    usuario = operador[0]
    a = crear_campana("Campaña A", miembros=(usuario,))
    b = crear_campana("Campaña B", anio=2030, miembros=(usuario,))  # otra elección: exclusividad
    campanas = {a.pk: usuario.pk, b.pk: usuario.pk}
    hechas = tareas.recolectar_programada(LUNES_6, campanas, entorno["fuente"])
    assert sorted(hechas) == sorted(campanas) and _corridas() == 1
    version = Version.objects.get(conjunto__nombre=recolectar.CONJUNTO)
    with seguridad.con_contexto(usuario.pk, list(campanas)):
        filas = list(RecoleccionCampana.objects.all())
    assert {f.ultima_version_id for f in filas} == {version.pk}
    assert sum("reutilizada" in f.ultimo_resultado for f in filas) == 1
    # Una hora después ya no toca: no hay otra corrida.
    assert tareas.recolectar_programada(LUNES_6 + timedelta(hours=1), campanas, entorno["fuente"]) == []
    assert _corridas() == 1


def test_campana_inactiva_no_corre(
    entorno: dict[str, Any], crear_campana: Any, operador: tuple[Any, Any]
) -> None:
    usuario = operador[0]
    a = crear_campana("Campaña A", miembros=(usuario,))
    with seguridad.con_contexto(usuario.pk, [a.pk]):
        RecoleccionCampana.objects.create(campana=a, activa=False)
    assert tareas.recolectar_programada(LUNES_6, {a.pk: usuario.pk}, entorno["fuente"]) == []
    assert _corridas() == 0


def test_panel_lanza_una_corrida_y_edita_el_ritmo(
    entorno: dict[str, Any],
    crear_campana: Any,
    operador: tuple[Any, Any],
    cliente_verificado: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tareas, "FuentePrensaWeb", lambda cliente: entorno["fuente"])
    campana = crear_campana("Campaña A", miembros=(operador[0],))
    # El panel trabaja en la campaña activa de la sesión (como el resto de VETA).
    cliente_verificado.post(
        "/admin/plataforma/campana/",
        {"action": "usar_como_activa", "_selected_action": [str(campana.pk)]},
        follow=True,
    )
    lista = cliente_verificado.get(reverse("admin:entorno_recoleccioncampana_changelist"))
    assert lista.status_code == 200 and "Lanzar corrida" in lista.content.decode()
    url = reverse("admin:entorno_recoleccion_lanzar")
    malo = cliente_verificado.post(url, {"campana": campana.pk, "desde": "2026-11-09", "hasta": "2026-11-02"})
    assert malo.status_code == 200 and _corridas() == 0
    bueno = cliente_verificado.post(
        url, {"campana": campana.pk, "desde": "2026-11-02", "hasta": "2026-11-09"}
    )
    assert bueno.status_code == 302 and _corridas() == 1
    with seguridad.con_contexto(operador[0].pk, [campana.pk]):
        fila = RecoleccionCampana.objects.get(campana=campana)
    assert fila.ultimo_resultado["version_id"] == fila.ultima_version_id
    cambio = cliente_verificado.post(
        reverse("admin:entorno_recoleccioncampana_change", args=[fila.pk]),
        {"activa": "on", "dia_semana": "3", "hora": "06:30", "traslape_dias": "1"},
    )
    assert cambio.status_code == 302
    with seguridad.con_contexto(operador[0].pk, [campana.pk]):
        fila.refresh_from_db()
    assert (fila.dia_semana, fila.traslape_dias) == (3, 1)


def test_editar_un_medio_lo_vuelve_de_veta(entorno: dict[str, Any], cliente_verificado: Client) -> None:
    tareas.correr_recoleccion("2026-11-02", "2026-11-09", fuente=entorno["fuente"])
    version = Version.objects.get(conjunto__nombre=recolectar.CONJUNTO)
    medio = Medio.objects.get(clave="diario_uno")
    Medio.objects.filter(pk=medio.pk).update(version=version, primera_version=version)
    datos = {
        "nombre": "Diario Uno",
        "dominio": "uno.example",
        "metodo": "web",
        "lectura_automatica": "true",
        "es_propio": "on",
        "propio_de": "",
    }
    respuesta = cliente_verificado.post(reverse("admin:entorno_medio_change", args=[medio.pk]), datos)
    assert respuesta.status_code == 302
    medio.refresh_from_db()
    assert medio.es_propio and medio.primera_version_id is None and medio.version_id is None


def test_una_corrida_sin_busquedas_no_da_su_rango_por_buscado(
    entorno: dict[str, Any], crear_campana: Any, operador: tuple[Any, Any]
) -> None:
    """C-34: sin búsquedas activas la corrida queda anotada como no válida, «buscado hasta» no avanza y la
    corrida siguiente (con búsquedas) cubre el rango completo."""
    usuario = operador[0]
    a = crear_campana("Campaña A", miembros=(usuario,))
    activas = list(BusquedaDiscurso.objects.filter(activa=True).values_list("pk", flat=True))
    BusquedaDiscurso.objects.filter(pk__in=activas).update(activa=False)
    assert tareas.recolectar_programada(LUNES_6, {a.pk: usuario.pk}, entorno["fuente"]) == [a.pk]
    with seguridad.con_contexto(usuario.pk, [a.pk]):
        fila = RecoleccionCampana.objects.get(campana=a)
    assert fila.ultimo_resultado["consultas"] == 0 and fila.ultimo_resultado["valida"] is False
    assert fila.ultima_hasta is None and fila.ultima_version_id is None
    # Otra campaña no la toma como referencia: vuelve a buscar el rango completo.
    BusquedaDiscurso.objects.filter(pk__in=activas).update(activa=True)
    b = crear_campana("Campaña B", anio=2030, miembros=(usuario,))
    assert tareas.recolectar_programada(LUNES_6, {b.pk: usuario.pk}, entorno["fuente"]) == [b.pk]
    with seguridad.con_contexto(usuario.pk, [b.pk]):
        otra = RecoleccionCampana.objects.get(campana=b)
    assert otra.ultimo_resultado["consultas"] > 0 and otra.ultimo_resultado["valida"] is True
    assert otra.ultima_hasta is not None and "reutilizada" not in otra.ultimo_resultado


def test_la_spa_lee_el_estado_y_lanza_una_corrida_con_las_reglas_del_panel(
    entorno: dict[str, Any],
    crear_campana: Any,
    operador: tuple[Any, Any],
    cliente_verificado: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """C-36: «Buscar notas ahora» desde Captura. Sin campaña activa se lee el estado pero no se lanza;
    con ella,
    el rango se valida como en el panel y la corrida corre (en las pruebas, en el acto) y queda anotada."""
    monkeypatch.setattr(tareas, "FuentePrensaWeb", lambda cliente: entorno["fuente"])
    estado = cliente_verificado.get("/api/captura/recoleccion").json()
    assert estado["con_campana"] is False and estado["max_dias"] == 366
    sin = cliente_verificado.post(
        "/api/captura/recoleccion/corridas",
        {"desde": "2026-11-02", "hasta": "2026-11-09"},
        content_type="application/json",
    )
    assert sin.status_code == 403
    campana = crear_campana("Campaña A", miembros=(operador[0],))
    cliente_verificado.post(
        "/api/sesion/campana-activa", {"campana_id": campana.pk}, content_type="application/json"
    )
    malo = cliente_verificado.post(
        "/api/captura/recoleccion/corridas",
        {"desde": "2026-11-09", "hasta": "2026-11-02"},
        content_type="application/json",
    )
    assert malo.status_code == 422 and _corridas() == 0
    bueno = cliente_verificado.post(
        "/api/captura/recoleccion/corridas",
        {"desde": "2026-11-02", "hasta": "2026-11-09"},
        content_type="application/json",
    )
    assert bueno.status_code == 202 and _corridas() == 1
    estado = cliente_verificado.get("/api/captura/recoleccion").json()
    assert estado["con_campana"] is True and estado["en_curso"] is False
    assert estado["ultimo"]["valida"] is True and estado["ultimo"]["consultas"] > 0
    assert estado["ultimo"]["hasta"] == "2026-11-09"

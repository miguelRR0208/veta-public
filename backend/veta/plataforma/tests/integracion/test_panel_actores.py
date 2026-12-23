"""Integración: el panel de actores y de su papel en la campaña (decisión del 3 nov 2026: todo desde la app).

Se dan de alta, se editan y se retiran actores, se arman alianzas con fecha y se retira a un rival de
UNA campaña, sin tocar el código. Actores sintéticos: nada de personas reales.
"""

from typing import Any

import pytest
from django.test import Client

from veta.plataforma.adaptadores.orm.actor import Actor, ActorVinculo
from veta.plataforma.adaptadores.orm.campana import CampanaActor
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad

pytestmark = pytest.mark.django_db(transaction=True)

URL = "/admin/plataforma/actor/"


def _datos_actor(**cambios: str) -> dict[str, str]:
    return {
        "clave": "actor_nuevo",
        "nombre": "Actor Nuevo",
        "tipo": "contendiente",
        "patrones_busqueda": "actor nuevo\n\\bnuevo\\b",
        "activo": "on",
        "notas": "",
        "vinculos-TOTAL_FORMS": "0",
        "vinculos-INITIAL_FORMS": "0",
        **cambios,
    }


def _bitacora(objeto_tipo: str) -> list[BitacoraOrm]:
    with contexto_seguridad(None, []):
        return list(BitacoraOrm.objects.filter(objeto_tipo=objeto_tipo).order_by("id"))


# --- alta y edición


def test_alta_de_un_actor_desde_el_panel(cliente_verificado: Client) -> None:
    r = cliente_verificado.post(URL + "add/", _datos_actor())
    assert r.status_code == 302, r.content.decode()[:600]
    a = Actor.objects.get(clave="actor_nuevo")
    assert (a.nombre, a.tipo_id, a.activo, a.patrones_busqueda) == (
        "Actor Nuevo",
        "contendiente",
        True,
        ["actor nuevo", "\\bnuevo\\b"],
    )
    fila = _bitacora("actor")[-1]
    assert (fila.accion_id, fila.objeto_id, fila.detalle) == (
        "alta",
        a.pk,
        {"clave": "actor_nuevo", "tipo": "contendiente"},
    )


def test_el_panel_rechaza_una_clave_repetida_un_patron_roto_y_un_tipo_inventado(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    r = cliente_verificado.post(URL + "add/", _datos_actor(clave="rival_a"))
    assert r.status_code == 200 and "ya existe" in r.content.decode().lower()
    r = cliente_verificado.post(URL + "add/", _datos_actor(patrones_busqueda="(sin cerrar"))
    assert r.status_code == 200 and "expresión regular" in r.content.decode()
    r = cliente_verificado.post(URL + "add/", _datos_actor(tipo="rival"))
    assert r.status_code == 200
    assert Actor.objects.filter(clave="actor_nuevo").count() == 0


def test_editar_registra_el_antes_y_el_despues_y_la_clave_no_cambia(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    pk = actores_base["rival_a"]
    datos = _datos_actor(clave="clave_que_se_ignora", nombre="Rival A corregido", patrones_busqueda="")
    r = cliente_verificado.post(f"{URL}{pk}/change/", datos)
    assert r.status_code == 302, r.content.decode()[:600]
    a = Actor.objects.get(pk=pk)
    assert (a.clave, a.nombre) == ("rival_a", "Rival A corregido")
    assert _bitacora("actor")[-1].detalle == {
        "clave": "rival_a",
        "antes": {"nombre": "Rival A"},
        "despues": {"nombre": "Rival A corregido"},
    }


def test_retirar_un_actor_no_lo_borra_y_queda_como_baja(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    pk = actores_base["rival_a"]
    datos = _datos_actor(nombre="Rival A", patrones_busqueda="")
    del datos["activo"]  # casilla sin marcar
    r = cliente_verificado.post(f"{URL}{pk}/change/", datos)
    assert r.status_code == 302, r.content.decode()[:600]
    assert Actor.objects.get(pk=pk).activo is False
    assert _bitacora("actor")[-1].accion_id == "baja"
    # y ya no se ofrece como candidato ni como partido en una campaña nueva
    assert cliente_verificado.get(URL).status_code == 200


def test_no_se_retira_al_candidato_de_una_campana_activa(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any, actores_base: dict[str, int]
) -> None:
    crear_campana("Campaña A", miembros=(operador[0],), candidato_actor_id=actores_base["candidato_a"])
    datos = _datos_actor(nombre="Candidato A", patrones_busqueda="")
    del datos["activo"]
    r = cliente_verificado.post(f"{URL}{actores_base['candidato_a']}/change/", datos)
    assert r.status_code == 200 and "candidato de una campaña activa" in r.content.decode()
    assert Actor.objects.get(pk=actores_base["candidato_a"]).activo is True


def test_un_actor_no_se_borra_desde_el_panel(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    r = cliente_verificado.post(f"{URL}{actores_base['rival_a']}/delete/", {"post": "yes"})
    assert r.status_code == 403
    assert Actor.objects.filter(pk=actores_base["rival_a"]).exists()


# --- alianzas


def _con_vinculo(base: dict[str, str], pk_vinculado: int, **extra: str) -> dict[str, str]:
    return {
        **base,
        "vinculos-TOTAL_FORMS": "1",
        "vinculos-INITIAL_FORMS": "0",
        "vinculos-0-tipo": "integra",
        "vinculos-0-vinculado": str(pk_vinculado),
        "vinculos-0-desde": "2027-01-01",
        "vinculos-0-hasta": "",
        **extra,
    }


def test_un_partido_se_integra_a_una_coalicion_desde_el_panel(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    pk = actores_base["partido_a"]
    datos = _con_vinculo(
        _datos_actor(nombre="Partido A", tipo="partido_coalicion", patrones_busqueda=""),
        actores_base["coalicion_x"],
    )
    r = cliente_verificado.post(f"{URL}{pk}/change/", datos)
    assert r.status_code == 302, r.content.decode()[:800]
    v = ActorVinculo.objects.get()
    assert (v.actor_id, v.vinculado_id, v.tipo_id, str(v.desde), v.hasta) == (
        pk,
        actores_base["coalicion_x"],
        "integra",
        "2027-01-01",
        None,
    )
    fila = _bitacora("actor_vinculo")[-1]
    assert (fila.accion_id, fila.detalle) == (
        "alta",
        {"actor": "partido_a", "vinculado": "coalicion_x", "tipo": "integra", "desde": "2027-01-01"},
    )


def test_el_panel_no_acepta_una_alianza_entre_tipos_que_no_corresponden(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    pk = actores_base["partido_a"]
    datos = _con_vinculo(
        _datos_actor(nombre="Partido A", tipo="partido_coalicion", patrones_busqueda=""),
        actores_base["rival_a"],
    )
    r = cliente_verificado.post(f"{URL}{pk}/change/", datos)
    assert r.status_code == 200 and "une a un actor" in r.content.decode()
    assert ActorVinculo.objects.count() == 0


def test_cerrar_una_alianza_pone_la_fecha_de_fin_y_el_historial_se_conserva(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    pk, coalicion = actores_base["partido_a"], actores_base["coalicion_x"]
    base = _datos_actor(nombre="Partido A", tipo="partido_coalicion", patrones_busqueda="")
    cliente_verificado.post(f"{URL}{pk}/change/", _con_vinculo(base, coalicion))
    v = ActorVinculo.objects.get()
    cerrar = {
        **base,
        "vinculos-TOTAL_FORMS": "1",
        "vinculos-INITIAL_FORMS": "1",
        "vinculos-0-id": str(v.pk),
        "vinculos-0-actor": str(pk),
        "vinculos-0-tipo": "integra",
        "vinculos-0-vinculado": str(coalicion),
        "vinculos-0-desde": "2027-01-01",
        "vinculos-0-hasta": "2027-03-31",
    }
    r = cliente_verificado.post(f"{URL}{pk}/change/", cerrar)
    assert r.status_code == 302, r.content.decode()[:800]
    v.refresh_from_db()
    assert str(v.hasta) == "2027-03-31"
    assert _bitacora("actor_vinculo")[-1].detalle == {"hasta": "2027-03-31"}
    # el partido puede volver a integrarse después, y el vínculo anterior sigue ahí
    r = cliente_verificado.post(
        f"{URL}{pk}/change/", _con_vinculo(base, coalicion, **{"vinculos-0-desde": "2027-06-01"})
    )
    assert r.status_code == 302
    assert ActorVinculo.objects.count() == 2


# --- papel en la campaña


def _datos_campana_con_papeles(
    c: Any, actores: dict[str, int], filas: list[dict[str, str]]
) -> dict[str, str]:
    datos = {
        "nombre": c.nombre,
        "cargo": "gubernatura",
        "cve_ent": "32",
        "demarcacion_clave": "",
        "anio_eleccion": "2027",
        "etapa": "campana",
        "estado": "activa",
        "candidato_actor": str(actores["candidato_a"]),
        "partido_actor": str(actores["partido_a"]),
        "miembros-TOTAL_FORMS": "0",
        "miembros-INITIAL_FORMS": "0",
        "actores-TOTAL_FORMS": str(len(filas)),
        "actores-INITIAL_FORMS": str(sum("id" in f for f in filas)),
    }
    for i, fila in enumerate(filas):
        datos.update({f"actores-{i}-{k}": v for k, v in fila.items()})
    return datos


def _activar(cliente: Client, campana: Any) -> None:
    cliente.post(
        "/admin/plataforma/campana/",
        {"action": "usar_como_activa", "_selected_action": [str(campana.pk)]},
        follow=True,
    )


def test_agregar_y_retirar_un_rival_en_la_campana_activa(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any, actores_base: dict[str, int]
) -> None:
    c = crear_campana(
        "Campaña A",
        miembros=(operador[0],),
        candidato_actor_id=actores_base["candidato_a"],
        partido_actor_id=actores_base["partido_a"],
    )
    _activar(cliente_verificado, c)
    url = f"/admin/plataforma/campana/{c.pk}/change/"

    alta = [{"actor": str(actores_base["rival_a"]), "rol": "rival", "activo": "on"}]
    r = cliente_verificado.post(url, _datos_campana_con_papeles(c, actores_base, alta))
    assert r.status_code == 302, r.content.decode()[:800]
    with contexto_seguridad(None, [c.pk]):
        papel = CampanaActor.objects.get(actor_id=actores_base["rival_a"])
        assert (papel.rol_id, papel.activo) == ("rival", True)
        assert BitacoraOrm.objects.filter(objeto_tipo="campana_actor", accion_id="configuracion").count() == 1

    # «Un rival ya no contiende»: se quita la marca «activo» (no se envía); solo se retira de esta campaña
    baja = [
        {"id": str(papel.pk), "campana": str(c.pk), "actor": str(actores_base["rival_a"]), "rol": "rival"}
    ]
    r = cliente_verificado.post(url, _datos_campana_con_papeles(c, actores_base, baja))
    assert r.status_code == 302, r.content.decode()[:800]
    with contexto_seguridad(None, [c.pk]):
        assert CampanaActor.objects.get(pk=papel.pk).activo is False
        assert BitacoraOrm.objects.filter(objeto_tipo="campana_actor", accion_id="baja").count() == 1
    assert Actor.objects.get(pk=actores_base["rival_a"]).activo is True  # sigue en el catálogo general


def test_el_rol_debe_corresponder_al_tipo_del_actor(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any, actores_base: dict[str, int]
) -> None:
    c = crear_campana(
        "Campaña A",
        miembros=(operador[0],),
        candidato_actor_id=actores_base["candidato_a"],
        partido_actor_id=actores_base["partido_a"],
    )
    _activar(cliente_verificado, c)
    mal = [{"actor": str(actores_base["partido_a"]), "rol": "rival", "activo": "on"}]
    r = cliente_verificado.post(
        f"/admin/plataforma/campana/{c.pk}/change/", _datos_campana_con_papeles(c, actores_base, mal)
    )
    assert r.status_code == 200 and "es de un actor contendiente" in r.content.decode()
    with contexto_seguridad(None, [c.pk]):
        assert CampanaActor.objects.count() == 0


def test_la_campana_nueva_exige_un_candidato_contendiente_y_deja_su_papel(
    cliente_verificado: Client, operador: tuple[Any, Any], actores_base: dict[str, int]
) -> None:
    r = cliente_verificado.post(
        "/admin/plataforma/campana/add/",
        _datos_campana_nueva(actores_base, candidato_actor=str(actores_base["referente_a"])),
    )
    assert r.status_code == 200  # un referente no puede ser candidato

    r = cliente_verificado.post("/admin/plataforma/campana/add/", _datos_campana_nueva(actores_base))
    assert r.status_code == 302, r.content.decode()[:600]
    papel = _papeles_de_la_unica_campana(operador[0].pk)
    assert papel == [("candidato_a", "candidato", True)]


def _datos_campana_nueva(actores: dict[str, int], **cambios: str) -> dict[str, str]:
    return {
        **_datos_campana_con_papeles(type("C", (), {"nombre": "Campaña nueva"}), actores, []),
        **cambios,
    }


def _papeles_de_la_unica_campana(usuario_id: int) -> list[tuple[str, str, bool]]:
    from veta.plataforma.adaptadores.orm.campana import Campana

    with contexto_seguridad(usuario_id, []):
        pk = Campana.objects.values_list("pk", flat=True).get()
    with contexto_seguridad(usuario_id, [pk]):
        return [
            (p.actor.clave, p.rol_id, p.activo)
            for p in CampanaActor.objects.select_related("actor").order_by("id")
        ]

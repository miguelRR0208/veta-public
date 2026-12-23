"""Integración: panel de administración con segundo factor (RT-04), alta de campaña desde el panel,
bitácora de solo lectura (UI-13) y registro de accesos en la bitácora (RT-07).

Criterio de E0: sin código TOTP no se entra al panel.
"""

from typing import Any

import pytest
from django.test import Client

from conftest import token_totp
from veta.plataforma.adaptadores.orm.campana import Campana
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad

DATOS_CAMPANA = {
    "nombre": "Campaña del panel",
    "cargo": "gubernatura",
    "cve_ent": "32",
    "demarcacion_clave": "",
    "anio_eleccion": "2027",
    "etapa": "campana",
    "estado": "activa",
    "miembros-TOTAL_FORMS": "0",
    "miembros-INITIAL_FORMS": "0",
    "actores-TOTAL_FORMS": "0",
    "actores-INITIAL_FORMS": "0",
}


def _datos_campana(actores: dict[str, int], **cambios: str) -> dict[str, str]:
    """Formulario de campaña con candidato y partido (obligatorios desde E2)."""
    return {
        **DATOS_CAMPANA,
        "candidato_actor": str(actores["candidato_a"]),
        "partido_actor": str(actores["partido_a"]),
        **cambios,
    }


def _entrar(client: Client, operador: tuple[Any, Any], token: str) -> Any:
    usuario, dispositivo = operador
    return client.post(
        "/admin/login/?next=/admin/",
        {
            "username": usuario.username,
            "password": "contrasena-de-prueba-larga",
            "otp_device": dispositivo.persistent_id,
            "otp_token": token,
        },
    )


def _accesos() -> list[dict[str, Any] | None]:
    with contexto_seguridad(None, []):
        return list(BitacoraOrm.objects.filter(accion_id="acceso").values_list("detalle", flat=True))


# --- Segundo factor en el panel


def test_sin_codigo_totp_no_se_entra_al_panel(client: Client, operador: tuple[Any, Any]) -> None:
    r = _entrar(client, operador, token="000000")
    assert r.status_code == 200  # se queda en el formulario
    assert client.get("/admin/").status_code == 302


def test_sesion_sin_verificar_no_ve_el_panel(client: Client, operador: tuple[Any, Any]) -> None:
    client.force_login(operador[0])
    assert client.get("/admin/").status_code == 302


def test_con_contrasena_y_codigo_totp_se_entra(client: Client, operador: tuple[Any, Any]) -> None:
    r = _entrar(client, operador, token=token_totp(operador[1]))
    assert r.status_code == 302
    assert client.get("/admin/").status_code == 200


# --- Bitácora de accesos (sin datos personales: ni usuario escrito ni contraseña)


def test_el_acceso_correcto_queda_en_la_bitacora(client: Client, operador: tuple[Any, Any]) -> None:
    _entrar(client, operador, token=token_totp(operador[1]))
    with contexto_seguridad(None, []):
        fila = BitacoraOrm.objects.get(accion_id="acceso")
    assert (fila.usuario_id, fila.detalle) == (operador[0].pk, {"resultado": "correcto"})


def test_el_acceso_fallido_queda_sin_el_usuario_que_se_escribio(
    client: Client, operador: tuple[Any, Any]
) -> None:
    client.post("/admin/login/", {"username": "alguien@ejemplo.com", "password": "x", "otp_token": "1"})
    with contexto_seguridad(None, []):
        fila = BitacoraOrm.objects.get(accion_id="acceso")
    assert (fila.usuario_id, fila.detalle) == (None, {"resultado": "fallido"})
    assert "alguien" not in str(fila.detalle)


def test_salir_queda_en_la_bitacora(cliente_verificado: Client) -> None:
    cliente_verificado.post("/admin/logout/")
    assert {"resultado": "salida"} in _accesos()


# --- Alta de campaña desde el panel (pasa por el caso de uso)


def test_alta_de_campana_desde_el_panel_usa_el_caso_de_uso(
    cliente_verificado: Client, operador: tuple[Any, Any], actores_base: dict[str, int]
) -> None:
    r = cliente_verificado.post("/admin/plataforma/campana/add/", _datos_campana(actores_base))
    assert r.status_code == 302, r.content.decode()[:500]
    with contexto_seguridad(operador[0].pk, []):
        c = Campana.objects.get()
        assert list(c.miembros.values_list("usuario_id", "rol_id")) == [(operador[0].pk, "operador")]
    with contexto_seguridad(None, [c.pk]):
        assert BitacoraOrm.objects.filter(accion_id="alta", objeto_id=c.pk).exists()


def test_el_panel_muestra_los_errores_del_dominio(
    cliente_verificado: Client, actores_base: dict[str, int]
) -> None:
    datos = _datos_campana(actores_base, cargo="ayuntamiento")  # sin demarcación
    r = cliente_verificado.post("/admin/plataforma/campana/add/", datos)
    assert r.status_code == 200
    assert "demarcación" in r.content.decode()


def test_el_panel_rechaza_una_segunda_campana_activa_de_la_misma_eleccion(
    cliente_verificado: Client, crear_campana: Any, crear_usuario: Any, actores_base: dict[str, int]
) -> None:
    crear_campana("Otra campaña", miembros=(crear_usuario("otro"),))
    r = cliente_verificado.post("/admin/plataforma/campana/add/", _datos_campana(actores_base), follow=True)
    assert "Ya existe otra campaña activa" in r.content.decode()
    with contexto_seguridad(None, []):
        assert Campana.objects.count() == 0


# --- Bitácora de solo lectura en el panel


def test_la_bitacora_se_consulta_pero_no_se_agrega_ni_cambia_ni_borra(cliente_verificado: Client) -> None:
    assert cliente_verificado.get("/admin/plataforma/bitacoraorm/").status_code == 200
    assert cliente_verificado.get("/admin/plataforma/bitacoraorm/add/").status_code == 403
    with contexto_seguridad(None, []):
        fila = BitacoraOrm.objects.first()
    assert fila is not None  # el acceso del propio operador no aparece aquí; force_login no pasa por login
    assert cliente_verificado.post(f"/admin/plataforma/bitacoraorm/{fila.pk}/delete/").status_code == 403


@pytest.fixture(autouse=True)
def _una_entrada_de_bitacora(request: pytest.FixtureRequest) -> None:
    """La prueba de solo lectura necesita al menos una fila; las demás no se ven afectadas."""
    if request.node.name != "test_la_bitacora_se_consulta_pero_no_se_agrega_ni_cambia_ni_borra":
        return
    request.getfixturevalue("catalogos")
    with contexto_seguridad(None, []):
        BitacoraOrm.objects.create(accion_id="configuracion")


# --- Acción «Usar como campaña activa» (el panel solo edita la campaña activa)


def _usar_como_activa(cliente: Client, *ids: int) -> Any:
    return cliente.post(
        "/admin/plataforma/campana/",
        {"action": "usar_como_activa", "_selected_action": [str(i) for i in ids]},
        follow=True,
    )


def test_usar_como_activa_la_guarda_en_la_sesion_y_en_la_bitacora(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any
) -> None:
    from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA

    a = crear_campana("Campaña A", miembros=(operador[0],))
    r = _usar_como_activa(cliente_verificado, a.pk)
    assert "ahora es la campaña activa" in r.content.decode()
    assert cliente_verificado.session[CLAVE_SESION_CAMPANA] == a.pk
    with contexto_seguridad(None, [a.pk]):
        assert BitacoraOrm.objects.filter(accion_id="acceso", campana_id=a.pk).count() == 1


def test_con_la_campana_activa_ya_se_puede_editar(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any, actores_base: dict[str, int]
) -> None:
    a = crear_campana("Campaña A", miembros=(operador[0],))
    _usar_como_activa(cliente_verificado, a.pk)
    datos = _datos_campana(actores_base, nombre="Campaña A renombrada")
    r = cliente_verificado.post(f"/admin/plataforma/campana/{a.pk}/change/", datos)
    assert r.status_code == 302, r.content.decode()[:500]
    with contexto_seguridad(None, [a.pk]):
        assert Campana.objects.get(pk=a.pk).nombre == "Campaña A renombrada"


def test_usar_como_activa_exige_elegir_exactamente_una(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any
) -> None:
    from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA

    a = crear_campana("Campaña A", miembros=(operador[0],))
    b = crear_campana("Campaña B", anio=2030, miembros=(operador[0],))
    r = _usar_como_activa(cliente_verificado, a.pk, b.pk)
    assert "Elige una sola campaña" in r.content.decode()
    assert CLAVE_SESION_CAMPANA not in cliente_verificado.session


def test_no_se_puede_activar_una_campana_ajena_aunque_se_mande_su_id(
    cliente_verificado: Client, crear_campana: Any, crear_usuario: Any
) -> None:
    from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA

    ajena = crear_campana("Ajena", miembros=(crear_usuario("otro"),))
    _usar_como_activa(cliente_verificado, ajena.pk)
    assert CLAVE_SESION_CAMPANA not in cliente_verificado.session


def test_una_campana_que_no_es_la_activa_se_ve_en_solo_lectura_sin_error(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any, actores_base: dict[str, int]
) -> None:
    a = crear_campana("Campaña A", miembros=(operador[0],))
    assert cliente_verificado.get(f"/admin/plataforma/campana/{a.pk}/change/").status_code == 200
    datos = _datos_campana(actores_base, nombre="No debe cambiar")
    r = cliente_verificado.post(f"/admin/plataforma/campana/{a.pk}/change/", datos)
    assert r.status_code == 403
    with contexto_seguridad(None, [a.pk]):
        assert Campana.objects.get(pk=a.pk).nombre == "Campaña A"

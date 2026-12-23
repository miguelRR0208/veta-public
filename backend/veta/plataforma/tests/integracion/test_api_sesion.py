"""Integración: API de sesión con Django Ninja (ADR-011), segundo factor (RT-04) y CSRF.

Criterio de E0: sin código TOTP no se entra a la API. Incluye la instantánea del OpenAPI y una prueba
por propiedades: ningún id de campaña provoca un error 500.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.test import Client
from hypothesis import HealthCheck, given
from hypothesis import settings as hsettings
from hypothesis import strategies as st

from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad

RUTA_OPENAPI = Path(settings.BASE_DIR) / "openapi.json"


def _campana_con_operador(
    crear_campana: Any, operador: tuple[Any, Any], nombre: str = "Campaña A", **kw: Any
) -> Any:
    usuario, _ = operador
    return crear_campana(nombre, miembros=(usuario,), **kw)


# --- Autenticación


@pytest.mark.django_db
def test_sin_sesion_la_api_responde_401(client: Client) -> None:
    assert client.get("/api/sesion").status_code == 401


def test_con_sesion_pero_sin_segundo_factor_responde_401(client: Client, operador: tuple[Any, Any]) -> None:
    client.force_login(operador[0])
    assert client.get("/api/sesion").status_code == 401


# --- GET /api/sesion


def test_sesion_verificada_devuelve_usuario_y_campanas(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any
) -> None:
    a = _campana_con_operador(crear_campana, operador)
    respuesta = cliente_verificado.get("/api/sesion")
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["usuario"] == {"id": operador[0].pk, "nombre_usuario": "operador-prueba"}
    assert cuerpo["campana_activa"] is None
    assert [c["id"] for c in cuerpo["campanas"]] == [a.pk]
    assert set(cuerpo["campanas"][0]) == {
        "id",
        "nombre",
        "cargo",
        "cve_ent",
        "anio",
        "etapa",
        "estado",
        "candidato",
    }
    # E8 (sesión 7): la clave del actor candidato, para abrir «Entorno político» en él.
    esperado = (
        a.candidato_actor.clave if a.candidato_actor_id is not None else None
    )  # la campaña se lee con su seguridad por fila
    assert cuerpo["campanas"][0]["candidato"] == esperado


# --- POST /api/sesion/campana-activa


def test_elegir_campana_activa_la_guarda_en_la_sesion_y_en_la_bitacora(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any
) -> None:
    a = _campana_con_operador(crear_campana, operador)
    r = cliente_verificado.post(
        "/api/sesion/campana-activa", {"campana_id": a.pk}, content_type="application/json"
    )
    assert r.status_code == 200
    assert r.json()["campana_activa"]["id"] == a.pk
    assert cliente_verificado.get("/api/sesion").json()["campana_activa"]["id"] == a.pk
    with contexto_seguridad(operador[0].pk, [a.pk]):
        assert BitacoraOrm.objects.filter(accion_id="acceso", campana_id=a.pk).count() == 1


def test_elegir_una_campana_ajena_responde_403_y_no_cambia_la_sesion(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any, crear_usuario: Any
) -> None:
    ajena = crear_campana("Campaña ajena", miembros=(crear_usuario("otro-operador"),))
    r = cliente_verificado.post(
        "/api/sesion/campana-activa", {"campana_id": ajena.pk}, content_type="application/json"
    )
    assert r.status_code == 403
    assert cliente_verificado.get("/api/sesion").json()["campana_activa"] is None


def test_miembro_inactivo_no_puede_elegirla(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Any
) -> None:
    a = _campana_con_operador(crear_campana, operador)
    with contexto_seguridad(None, [a.pk]):
        Miembro.objects.filter(campana=a).update(activo=False)
    r = cliente_verificado.post(
        "/api/sesion/campana-activa", {"campana_id": a.pk}, content_type="application/json"
    )
    assert r.status_code == 403


def test_post_sin_token_csrf_se_rechaza(operador: tuple[Any, Any], crear_campana: Any) -> None:
    from django_otp import DEVICE_ID_SESSION_KEY

    a = _campana_con_operador(crear_campana, operador)
    cliente = Client(enforce_csrf_checks=True)
    cliente.force_login(operador[0])
    sesion = cliente.session
    sesion[DEVICE_ID_SESSION_KEY] = operador[1].persistent_id
    sesion.save()
    r = cliente.post("/api/sesion/campana-activa", {"campana_id": a.pk}, content_type="application/json")
    assert r.status_code == 403
    assert cliente.get("/api/sesion").json()["campana_activa"] is None


@hsettings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(valor=st.one_of(st.integers(), st.text(max_size=12), st.none(), st.floats(allow_nan=True)))
def test_ningun_valor_de_campana_provoca_error_500(cliente_verificado: Client, valor: Any) -> None:
    r = cliente_verificado.post(
        "/api/sesion/campana-activa", json.dumps({"campana_id": valor}), content_type="application/json"
    )
    assert r.status_code in {403, 422}


# --- Contrato de la API


@pytest.mark.django_db
def test_el_openapi_coincide_con_la_instantanea() -> None:
    """Si cambia la API a propósito: `python manage.py instantanea_openapi` y revisar el diff."""
    from config.api import api

    actual = json.loads(json.dumps(api.get_openapi_schema()))  # mismas llaves de texto que el archivo
    guardado = json.loads(RUTA_OPENAPI.read_text(encoding="utf-8"))
    assert actual == guardado, "El OpenAPI cambió: regenera la instantánea con instantanea_openapi"


@pytest.mark.django_db
def test_la_documentacion_interactiva_no_es_publica_y_manda_al_inicio_de_sesion_del_panel(
    client: Client,
) -> None:
    r = client.get("/api/docs")
    assert r.status_code == 302
    assert r["Location"].startswith("/admin/login/")

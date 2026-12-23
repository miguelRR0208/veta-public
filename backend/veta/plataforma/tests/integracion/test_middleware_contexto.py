"""El middleware fija, dentro de la transacción de cada petición, solo la campaña activa del usuario
verificado."""

from typing import Any

from django.contrib.sessions.backends.db import SessionStore
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.test import RequestFactory

from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA, ContextoCampanaMiddleware


def _vista_que_lee_contexto(request: HttpRequest) -> HttpResponse:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT current_setting('veta.usuario_id', true), current_setting('veta.campanas', true)"
        )
        usuario, campanas = cursor.fetchone()
    return HttpResponse(f"{usuario}|{campanas}")


def _peticion(usuario: Any, verificado: bool, activa: int | None) -> HttpRequest:
    request = RequestFactory().get("/")
    request.session = SessionStore()
    if activa is not None:
        request.session[CLAVE_SESION_CAMPANA] = activa
    usuario.is_verified = lambda: verificado
    request.user = usuario
    return request


def _correr(request: HttpRequest) -> str:
    return ContextoCampanaMiddleware(_vista_que_lee_contexto)(request).content.decode()


def test_usuario_verificado_y_miembro_obtiene_su_campana_activa(crear_usuario, crear_campana) -> None:
    u = crear_usuario("operador-a")
    a = crear_campana("Campaña A", miembros=(u,))
    assert _correr(_peticion(u, verificado=True, activa=a.pk)) == f"{u.pk}|{a.pk}"


def test_sin_segundo_factor_no_hay_contexto(crear_usuario, crear_campana) -> None:
    u = crear_usuario("operador-a")
    a = crear_campana("Campaña A", miembros=(u,))
    assert _correr(_peticion(u, verificado=False, activa=a.pk)) == "|"


def test_campana_activa_de_la_que_no_es_miembro_se_ignora(crear_usuario, crear_campana) -> None:
    u, otro = crear_usuario("operador-a"), crear_usuario("operador-b")
    b = crear_campana("Campaña B", miembros=(otro,))
    assert _correr(_peticion(u, verificado=True, activa=b.pk)) == f"{u.pk}|"

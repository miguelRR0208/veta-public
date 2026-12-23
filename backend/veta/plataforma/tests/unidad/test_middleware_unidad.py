"""Unidad: middleware de contexto sin base de datos.

Se sustituyen fijar_contexto, la transacción y la consulta de Miembro.
"""

from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

import pytest
from django.http import HttpRequest, HttpResponse

from veta.plataforma.adaptadores.web import middleware as mw


def _usuario(autenticado: bool = True, verificado: bool | None = True, pk: int = 7) -> Any:
    u = SimpleNamespace(is_authenticated=autenticado, pk=pk)
    if verificado is not None:
        u.is_verified = lambda: verificado
    return u


class TestUsuarioVerificado:
    def test_sin_usuario_en_la_peticion(self) -> None:
        assert mw._usuario_verificado(HttpRequest()) is None

    def test_usuario_anonimo(self) -> None:
        r = HttpRequest()
        r.user = _usuario(autenticado=False)  # type: ignore[assignment]
        assert mw._usuario_verificado(r) is None

    def test_sin_django_otp_no_se_considera_verificado(self) -> None:
        r = HttpRequest()
        r.user = _usuario(verificado=None)  # type: ignore[assignment]
        assert mw._usuario_verificado(r) is None

    def test_autenticado_sin_segundo_factor(self) -> None:
        r = HttpRequest()
        r.user = _usuario(verificado=False)  # type: ignore[assignment]
        assert mw._usuario_verificado(r) is None

    def test_verificado_devuelve_su_id_entero(self) -> None:
        r = HttpRequest()
        r.user = _usuario(pk=42)  # type: ignore[assignment]
        assert mw._usuario_verificado(r) == 42


class _ConsultaMiembro:
    def __init__(self, existe: bool) -> None:
        self.existe = existe
        self.filtros: dict[str, Any] = {}

    def filter(self, **filtros: Any) -> "_ConsultaMiembro":
        self.filtros = filtros
        return self

    def exists(self) -> bool:
        return self.existe


@pytest.fixture
def entorno(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Sustituye la base: registra cada fijar_contexto y controla si el usuario es miembro."""
    estado: dict[str, Any] = {"llamadas": [], "consulta": _ConsultaMiembro(existe=True)}
    monkeypatch.setattr(mw.transaction, "atomic", lambda: nullcontext())
    monkeypatch.setattr(mw, "fijar_contexto", lambda u, c: estado["llamadas"].append((u, list(c))))
    consulta = SimpleNamespace(filter=lambda **f: estado["consulta"].filter(**f))
    monkeypatch.setattr(mw.Miembro, "objects", consulta)
    return estado


def _peticion(usuario: Any, activa: Any = None) -> HttpRequest:
    r = HttpRequest()
    r.user = usuario
    r.session = {} if activa is None else {mw.CLAVE_SESION_CAMPANA: activa}  # type: ignore[assignment]
    return r


def _correr(request: HttpRequest) -> HttpResponse:
    return mw.ContextoCampanaMiddleware(lambda r: HttpResponse("ok"))(request)


def test_sin_campana_activa_fija_usuario_sin_campanas(entorno: dict[str, Any]) -> None:
    r = _peticion(_usuario(pk=5))
    _correr(r)
    assert entorno["llamadas"] == [(5, [])]
    assert r.campanas_contexto == []  # type: ignore[attr-defined]


def test_miembro_de_la_activa_fija_esa_campana(entorno: dict[str, Any]) -> None:
    r = _peticion(_usuario(pk=5), activa=9)
    _correr(r)
    assert entorno["llamadas"] == [(5, []), (5, [9])]
    assert entorno["consulta"].filtros == {"campana_id": 9, "usuario_id": 5, "activo": True}


def test_no_miembro_queda_sin_campanas(entorno: dict[str, Any]) -> None:
    entorno["consulta"] = _ConsultaMiembro(existe=False)
    r = _peticion(_usuario(pk=5), activa=9)
    _correr(r)
    assert entorno["llamadas"] == [(5, [])]


def test_no_verificado_ignora_la_campana_de_la_sesion(entorno: dict[str, Any]) -> None:
    r = _peticion(_usuario(verificado=False), activa=9)
    _correr(r)
    assert entorno["llamadas"] == [(None, [])]


@pytest.mark.parametrize("valor", ["abc", "", "1;DROP", 3.5, [1], None])
def test_valor_de_sesion_invalido_no_truena_y_queda_sin_campanas(entorno: dict[str, Any], valor: Any) -> None:
    r = HttpRequest()
    r.user = _usuario(pk=5)  # type: ignore[assignment]
    r.session = {mw.CLAVE_SESION_CAMPANA: valor}  # type: ignore[assignment]
    respuesta = _correr(r)
    assert respuesta.status_code == 200
    assert entorno["llamadas"] == [(5, [])]


def test_la_campana_del_contexto_aparece_en_el_registro_tecnico(entorno: dict[str, Any]) -> None:
    from veta.plataforma.adaptadores.registro import contexto

    contexto.limpiar()
    visto: dict[str, Any] = {}

    def vista(r: HttpRequest) -> HttpResponse:
        visto.update(contexto.actual())
        return HttpResponse("ok")

    mw.ContextoCampanaMiddleware(vista)(_peticion(_usuario(pk=5), activa=9))
    assert visto == {"campana_id": 9}
    contexto.limpiar()

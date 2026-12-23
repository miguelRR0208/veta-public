"""Unidad: id del usuario autenticado de una petición."""

from types import SimpleNamespace

import pytest
from django.http import HttpRequest

from veta.plataforma.adaptadores.web.usuario import id_de_usuario


def _peticion(**usuario: object) -> HttpRequest:
    r = HttpRequest()
    r.user = SimpleNamespace(**usuario)  # type: ignore[assignment]
    return r


def test_devuelve_el_id_entero() -> None:
    assert id_de_usuario(_peticion(is_authenticated=True, pk=12)) == 12


@pytest.mark.parametrize(
    "usuario", [{"is_authenticated": False, "pk": None}, {"is_authenticated": True, "pk": None}]
)
def test_sin_usuario_autenticado_falla(usuario: dict[str, object]) -> None:
    with pytest.raises(PermissionError):
        id_de_usuario(_peticion(**usuario))


def test_peticion_sin_usuario_falla() -> None:
    with pytest.raises(PermissionError):
        id_de_usuario(HttpRequest())

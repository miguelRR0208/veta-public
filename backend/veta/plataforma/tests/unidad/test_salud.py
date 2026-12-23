"""Unidad: /salud responde 200 si la base contesta y 503 si no, sin datos en la respuesta."""

import json

import pytest
from django.test import RequestFactory

from veta.plataforma.adaptadores.api import salud as modulo


class _Cursor:
    def __init__(self, falla: bool) -> None:
        self.falla = falla

    def __enter__(self) -> "_Cursor":
        if self.falla:
            raise ConnectionError("sin base")
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str) -> None:
        assert sql == "SELECT 1"


class _Conexion:
    def __init__(self, falla: bool) -> None:
        self.falla = falla

    def cursor(self) -> _Cursor:
        return _Cursor(self.falla)


@pytest.mark.parametrize(("falla", "codigo", "estado"), [(False, 200, "ok"), (True, 503, "sin_base")])
def test_salud(monkeypatch: pytest.MonkeyPatch, falla: bool, codigo: int, estado: str) -> None:
    monkeypatch.setattr(modulo, "connection", _Conexion(falla))
    respuesta = modulo.salud(RequestFactory().get("/salud"))
    assert respuesta.status_code == codigo
    assert json.loads(respuesta.content) == {"estado": estado}

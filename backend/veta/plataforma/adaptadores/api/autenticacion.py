"""Autenticación de la API (RT-04, ADR-011): la misma sesión de Django, con segundo factor verificado y
protección CSRF en los métodos que escriben (SessionAuth de Django Ninja la aplica)."""

from typing import Any

from django.http import HttpRequest
from ninja.security import SessionAuth


class SesionConSegundoFactor(SessionAuth):
    def authenticate(self, request: HttpRequest, key: str | None) -> Any:
        usuario = request.user
        verificado = getattr(usuario, "is_verified", None)
        if usuario.is_authenticated and verificado is not None and verificado():
            return usuario
        return None


sesion_con_segundo_factor = SesionConSegundoFactor()

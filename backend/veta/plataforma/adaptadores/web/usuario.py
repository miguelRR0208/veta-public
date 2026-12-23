"""Id del usuario autenticado de la petición, para pasarlo a los casos de uso."""

from django.http import HttpRequest


def id_de_usuario(request: HttpRequest) -> int:
    usuario = getattr(request, "user", None)
    pk = getattr(usuario, "pk", None)
    if usuario is None or not getattr(usuario, "is_authenticated", False) or pk is None:
        raise PermissionError("La petición no tiene un usuario autenticado")
    return int(pk)

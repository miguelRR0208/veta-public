"""Id de petición (cabecera X-Request-ID) y una línea de registro por petición, sin la cadena de consulta
(puede traer datos). Va primero en MIDDLEWARE para envolver a todos los demás."""

import logging
import re
import time
import uuid
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from . import contexto

_ID_VALIDO = re.compile(r"^[0-9a-f]{16,64}$")
registrador = logging.getLogger("veta.peticion")


class IdPeticionMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        entrante = request.META.get("HTTP_X_REQUEST_ID", "")
        id_peticion = entrante if _ID_VALIDO.match(entrante) else uuid.uuid4().hex
        token = contexto.iniciar(id_peticion=id_peticion)
        inicio = time.monotonic()
        try:
            respuesta = self.get_response(request)
            respuesta["X-Request-ID"] = id_peticion
            registrador.info(
                "%s %s %s",
                request.method,
                request.path,
                respuesta.status_code,
                extra={
                    "metodo": request.method,
                    "ruta": request.path,
                    "estado": respuesta.status_code,
                    "duracion_ms": round((time.monotonic() - inicio) * 1000, 1),
                },
            )
            return respuesta
        finally:
            contexto.terminar(token)

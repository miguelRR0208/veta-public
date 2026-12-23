"""Chequeo de salud del contenedor web: responde 200 si la base contesta. No requiere sesión ni da datos."""

from django.db import connection
from django.http import HttpRequest, JsonResponse


def salud(request: HttpRequest) -> JsonResponse:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"estado": "sin_base"}, status=503)
    return JsonResponse({"estado": "ok"})

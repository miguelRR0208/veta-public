"""Sirve la SPA compilada (ADR-003): Django entrega `index.html` en cualquier ruta que no sea de la API, del
panel, de estáticos ni de salud; los recursos van por /static/spa/ (whitenoise).

Sin sesión con segundo factor verificado, redirige al inicio de sesión del panel (decisión del 2 nov: la SPA
reutiliza esa sesión). En desarrollo la SPA la sirve Vite en el puerto 5173.
"""

from pathlib import Path

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.http import HttpRequest, HttpResponse

SIN_COMPILAR = (
    "La SPA no está compilada. En desarrollo ábrela en http://127.0.0.1:5173 "
    "(docker compose -f compose.yaml -f compose.dev.yaml up); para la demostración, reconstruye la imagen "
    "(el Dockerfile corre pnpm build)."
)


def _verificado(request: HttpRequest) -> bool:
    usuario = getattr(request, "user", None)
    verificado = getattr(usuario, "is_verified", None)
    return bool(usuario is not None and usuario.is_authenticated and verificado is not None and verificado())


def spa(request: HttpRequest) -> HttpResponse:
    if not _verificado(request):
        return redirect_to_login(request.get_full_path())
    indice = Path(settings.VETA_SPA_DIR) / "index.html"
    if not indice.is_file():
        return HttpResponse(SIN_COMPILAR, status=503, content_type="text/plain; charset=utf-8")
    respuesta = HttpResponse(indice.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")
    respuesta["Cache-Control"] = "no-store"
    return respuesta

"""Una transacción por petición con el contexto de seguridad por fila fijado (RT-05, ADR-025).

Va después de AuthenticationMiddleware y OTPMiddleware. ATOMIC_REQUESTS está apagado: esta capa abre la
transacción, porque el SET LOCAL tiene que ocurrir dentro de ella y ATOMIC_REQUESTS solo envuelve la vista.

- Usuario sin sesión o sin segundo factor verificado: sin usuario ni campañas (no ve datos de campaña).
- Usuario verificado: veta.usuario_id = su id; veta.campanas = la campaña activa de su sesión, solo si
  es miembro activo de ella. Si no, vacío.
"""

from collections.abc import Callable

from django.db import transaction
from django.http import HttpRequest, HttpResponse

from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.seguridad import fijar_contexto
from veta.plataforma.adaptadores.registro import contexto as registro

CLAVE_SESION_CAMPANA = "campana_activa_id"


def _usuario_verificado(request: HttpRequest) -> int | None:
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return None
    verificado = getattr(usuario, "is_verified", None)
    if verificado is None or not verificado():
        return None
    return int(usuario.pk)


def _id_campana(valor: object) -> int | None:
    """Id de campaña guardado en la sesión: entero positivo (o su texto); cualquier otra cosa se ignora."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if valor > 0 else None
    if isinstance(valor, str) and valor.isdigit() and int(valor) > 0:
        return int(valor)
    return None


class ContextoCampanaMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        with transaction.atomic():
            usuario_id = _usuario_verificado(request)
            campanas: list[int] = []
            fijar_contexto(usuario_id, campanas)
            activa = (
                _id_campana(request.session.get(CLAVE_SESION_CAMPANA)) if usuario_id is not None else None
            )
            if activa is not None:
                # La política de campana.miembro deja ver al usuario sus propias membresías.
                es_miembro = Miembro.objects.filter(
                    campana_id=activa, usuario_id=usuario_id, activo=True
                ).exists()
                if es_miembro:
                    campanas = [activa]
                    fijar_contexto(usuario_id, campanas)
            request.campanas_contexto = campanas  # type: ignore[attr-defined]
            registro.fijar(campana_id=campanas[0] if campanas else None)
            return self.get_response(request)

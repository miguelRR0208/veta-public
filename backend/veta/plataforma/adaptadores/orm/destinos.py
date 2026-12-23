"""Consulta con el ORM de las campañas que reciben los hallazgos del paquete (`aplicacion/destinos.py`)."""

from django.contrib.auth import get_user_model

from .campana import Campana
from .seguridad import contexto_seguridad


def campanas_que_reciben_hallazgos(usuario_id: int) -> list[int]:
    # La política de campana.campana deja ver al usuario solo las campañas en las que es miembro activo.
    with contexto_seguridad(usuario_id, []):
        return list(
            Campana.objects.filter(
                recibe_hallazgos_del_paquete=True,
                estado_id="activa",
                miembros__usuario_id=usuario_id,
                miembros__activo=True,
            )
            .order_by("pk")
            .values_list("pk", flat=True)
        )


def campanas_activas_de(usuario_id: int) -> list[int]:
    with contexto_seguridad(usuario_id, []):
        return list(
            Campana.objects.filter(estado_id="activa", miembros__usuario_id=usuario_id, miembros__activo=True)
            .order_by("pk")
            .values_list("pk", flat=True)
            .distinct()
        )


def usuarios_activos() -> list[int]:
    """Usuarios activos (tabla de Django, sin seguridad por fila), del id menor al mayor."""
    return list(get_user_model().objects.filter(is_active=True).order_by("pk").values_list("pk", flat=True))

"""Consulta de la sesión del operador (GET /api/sesion): quién es, sus campañas y cuál está activa.

La campaña activa la valida el middleware (miembro activo); aquí solo se confirma que está en su lista.
"""

from dataclasses import dataclass

from veta.plataforma.dominio.campana import ResumenCampana
from veta.plataforma.puertos.campanas import LectorCampanas


@dataclass(frozen=True)
class DatosSesion:
    usuario_id: int
    nombre_usuario: str
    campana_activa: ResumenCampana | None
    campanas: list[ResumenCampana]


def datos_de_sesion(
    *, usuario_id: int, nombre_usuario: str, campana_activa_id: int | None, lector: LectorCampanas
) -> DatosSesion:
    campanas = sorted(lector.campanas_de(usuario_id), key=lambda c: (c.nombre.casefold(), c.id))
    activa = next((c for c in campanas if c.id == campana_activa_id), None)
    return DatosSesion(usuario_id, nombre_usuario, activa, campanas)

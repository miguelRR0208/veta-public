"""Consulta con el ORM de los integrantes vigentes de cada coalición (`aplicacion/alianzas.py`).

El catálogo de actores y sus vínculos es público (sin campaña), así que no hace falta contexto de seguridad.
"""

from datetime import date

from django.db.models import Q

from .actor import ActorVinculo


def integrantes_vigentes(fecha: date) -> list[tuple[int, int]]:
    filas = ActorVinculo.objects.filter(
        Q(desde__isnull=True) | Q(desde__lte=fecha),
        Q(hasta__isnull=True) | Q(hasta__gte=fecha),
        tipo_id="integra",
    ).values_list("vinculado_id", "actor_id")
    return sorted((int(c), int(a)) for c, a in filas)

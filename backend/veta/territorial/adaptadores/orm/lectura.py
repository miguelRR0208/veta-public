"""Refresco de las vistas de lectura de territorial (ADR-014): las que consumen el mapa y la ficha.

Se refrescan por evento, en concurrente (las lecturas siguen mientras tanto; para eso cada vista tiene un
índice único). El rol de la aplicación puede refrescarlas gracias al permiso MAINTAIN, sin ser dueño.
"""

from collections.abc import Iterable

from django.db import connection

VISTAS = ("lectura.indicador_territorio", "lectura.geometria", "lectura.geometria_electoral")


def refrescar_lectura(vistas: Iterable[str] = VISTAS) -> None:
    with connection.cursor() as cursor:
        for vista in vistas:
            if vista not in VISTAS:
                raise ValueError(f"«{vista}» no es una vista de lectura de territorial")
            cursor.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {vista}")

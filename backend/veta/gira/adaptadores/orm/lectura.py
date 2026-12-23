"""Refresco de las vistas de lectura de gira (ADR-014): `lectura.visita`.

Se refresca en concurrente cuando termina una importación (las lecturas siguen mientras tanto; para eso la
vista tiene un índice único). El rol de la aplicación puede hacerlo gracias al permiso MAINTAIN.
"""

from collections.abc import Iterable

from django.db import connection

VISTAS = ("lectura.visita",)


def refrescar_lectura(vistas: Iterable[str] = VISTAS) -> None:
    with connection.cursor() as cursor:
        for vista in vistas:
            if vista not in VISTAS:
                raise ValueError(f"«{vista}» no es una vista de lectura de gira")
            cursor.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {vista}")

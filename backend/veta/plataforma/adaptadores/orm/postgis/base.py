"""PostGIS de Django más los seis esquemas de VETA (ADR-025).

Los modelos usan `db_table = 'esquema"."tabla'`. La introspección de Django solo lista las tablas del
search_path (public), así que `flush` (pruebas) y otras herramientas no veían las de bronce, plata, oro,
campana, lectura y operacion. Aquí se agregan con el mismo formato que usan los modelos.
"""

from typing import Any

from django.contrib.gis.db.backends.postgis.base import DatabaseWrapper as PostGISDatabaseWrapper
from django.contrib.gis.db.backends.postgis.introspection import PostGISIntrospection

ESQUEMAS_VETA = ("bronce", "plata", "oro", "campana", "lectura", "operacion")


class IntrospeccionVeta(PostGISIntrospection):
    def table_names(self, cursor: Any = None, include_views: bool = False) -> list[str]:
        if cursor is None:
            with self.connection.cursor() as nuevo:
                return self.table_names(nuevo, include_views)
        nombres = set(super().table_names(cursor, include_views))
        tipos = ["r", "p", "v", "m"] if include_views else ["r", "p"]
        cursor.execute(
            "SELECT n.nspname, c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = ANY(%s) AND c.relkind = ANY(%s)",
            [list(ESQUEMAS_VETA), tipos],
        )
        nombres.update(f'{esquema}"."{tabla}' for esquema, tabla in cursor.fetchall())
        return sorted(nombres)


class DatabaseWrapper(PostGISDatabaseWrapper):
    introspection_class = IntrospeccionVeta

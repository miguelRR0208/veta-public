"""Caja envolvente y silueta de las entidades configuradas, en grados (para recortar el mapa base)."""

import json
from collections.abc import Sequence

from django.db import connection

from veta.territorial.dominio.mapa_base import Caja


def caja_de_entidades(cve_ents: Sequence[str]) -> Caja | None:
    """Vacía si ninguna de las entidades tiene geometría (el Marco Geoestadístico aún no se carga)."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT ST_XMin(c), ST_YMin(c), ST_XMax(c), ST_YMax(c)
            FROM (SELECT ST_Extent(ST_Transform(geom, 4326)) AS c
                  FROM oro.entidad WHERE cve_ent = ANY(%s) AND geom IS NOT NULL) AS x
            """,
            [list(cve_ents)],
        )
        fila = cursor.fetchone()
    if fila is None or fila[0] is None:
        return None
    return Caja(*(float(v) for v in fila))


def silueta_de_entidades(cve_ents: Sequence[str]) -> str | None:
    """Contorno de las entidades (unidas) como GeoJSON en EPSG:4326, para recortar el relieve a su forma.
    Vacío si ninguna tiene geometría."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT ST_AsGeoJSON(ST_Transform(ST_Union(geom), 4326), 6)
            FROM oro.entidad WHERE cve_ent = ANY(%s) AND geom IS NOT NULL
            """,
            [list(cve_ents)],
        )
        fila = cursor.fetchone()
    if fila is None or fila[0] is None:
        return None
    rasgo = {"type": "Feature", "properties": {}, "geometry": json.loads(fila[0])}
    return json.dumps({"type": "FeatureCollection", "features": [rasgo]})

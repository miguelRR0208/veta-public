"""Repositorios ORM de los cruces espaciales y las teselas (E7, Sesión 3, RT-14, IC-15, ADR-015).

Las intersecciones las calcula PostGIS en EPSG:6372 (metros): `ST_Intersection` para el área
que cada municipio comparte con la unidad y `ST_Within` para las localidades que caen dentro
por punto en polígono. Las teselas salen en 4326 (`ST_Transform`), que es lo que espera
Tippecanoe. Sin RLS: son tablas de oro, sin `campana_id`.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import Max

from veta.ingesta.aplicacion.consultas import LectorConfigurado
from veta.territorial.aplicacion.calcular_cruces import CruceCalculado, UnidadCruce

from .territorio import CruceEspacial, UnidadEspacial


def _filas(sql: str, parametros: Sequence[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        return list(cursor.fetchall())


class RepositorioCrucesOrm:
    def unidades(self, tipo: str, version_id: int) -> list[UnidadCruce]:
        return [
            UnidadCruce(u.pk, u.tipo, u.clave_origen, u.version_id)
            for u in UnidadEspacial.objects.filter(tipo=tipo, version_id=version_id).order_by("clave_origen")
        ]

    def ultimas_versiones_unidad(self) -> dict[str, int]:
        return {
            fila["tipo"]: fila["ultima"]
            for fila in UnidadEspacial.objects.values("tipo").annotate(ultima=Max("version_id"))
        }

    def es_marco(self, version_id: int) -> bool:
        # La capa de aplicación de ingesta ya sabe qué versión es del Marco (usa CONJUNTO_MG2025
        # por dentro); territorial no importa adaptadores de ingesta (contrato de módulos).
        return LectorConfigurado().es_marco_geoestadistico(version_id)

    def intersecciones(self, unidad_id: int) -> list[tuple[int, Decimal, Decimal]]:
        """(municipio_id, área de la intersección, área total de la unidad), en m² (EPSG:6372)."""
        return [
            (int(municipio_id), Decimal(str(area)), Decimal(str(total)))
            for municipio_id, area, total in _filas(
                """
                SELECT m.territorio_id, ST_Area(ST_Intersection(u.geom, m.geom)), ST_Area(u.geom)
                FROM oro.unidad_espacial u
                JOIN oro.municipio m ON ST_Intersects(u.geom, m.geom)
                WHERE u.id = %s
                """,
                [unidad_id],
            )
        ]

    def localidades_dentro(self, unidad_id: int) -> list[int]:
        return [
            int(f[0])
            for f in _filas(
                """
                SELECT l.territorio_id
                FROM oro.localidad l
                JOIN oro.unidad_espacial u ON ST_Within(l.punto, u.geom)
                WHERE u.id = %s
                """,
                [unidad_id],
            )
        ]

    def reemplazar_cruces(self, unidad_id: int, cruces: list[CruceCalculado]) -> int:
        with transaction.atomic():
            CruceEspacial.objects.filter(unidad_espacial_id=unidad_id).delete()
            CruceEspacial.objects.bulk_create(
                [
                    CruceEspacial(
                        unidad_espacial_id=unidad_id,
                        territorio_id=c.territorio_id,
                        proporcion_area=c.proporcion,
                        metodo=c.metodo,
                    )
                    for c in cruces
                ],
                batch_size=1000,
            )
        return len(cruces)


class RepositorioTeselasOrm:
    """Geometrías para las teselas, con solo las propiedades permitidas de cada capa (R4)."""

    def localidades_de_version(self, version_id: int) -> list[dict[str, Any]]:
        return [
            {
                "geojson": geojson,
                "propiedades": {
                    "cvegeo": cvegeo,
                    "nombre": nombre,
                    "municipio": municipio,
                    "ambito": ambito,
                    "poblacion_2020": poblacion,
                },
            }
            for cvegeo, nombre, municipio, ambito, poblacion, geojson in _filas(
                """
                SELECT t.cvegeo, t.nombre, mt.cvegeo, l.ambito, l.poblacion_2020,
                       ST_AsGeoJSON(ST_Transform(l.punto, 4326), 5)
                FROM oro.localidad l
                JOIN oro.territorio t ON t.id = l.territorio_id
                JOIN oro.municipio m ON m.territorio_id = l.municipio_id
                JOIN oro.territorio mt ON mt.id = m.territorio_id
                WHERE l.version_id = %s AND l.punto IS NOT NULL
                ORDER BY t.cvegeo
                """,
                [version_id],
            )
        ]

    def cobertura_de_version(self, version_id: int) -> list[dict[str, Any]]:
        geometrias = []
        for clave_origen, atributos, geojson in _filas(
            """
            SELECT clave_origen, atributos, ST_AsGeoJSON(ST_Transform(geom, 4326), 5)
            FROM oro.unidad_espacial
            WHERE tipo = 'cobertura_movil' AND version_id = %s
            ORDER BY clave_origen
            """,
            [version_id],
        ):
            atributos = atributos or {}
            geometrias.append(
                {
                    "geojson": geojson,
                    "propiedades": {
                        "clave_origen": clave_origen,
                        "operador": atributos.get("operador"),
                        "tecnologia": atributos.get("tecnologia"),
                    },
                }
            )
        return geometrias

    def red_carretera_de_version(self, version_id: int) -> list[dict[str, Any]]:
        # P-20: la Red Nacional de Caminos 2025 sigue en curso; sin fuente cargada no hay tesela.
        return []

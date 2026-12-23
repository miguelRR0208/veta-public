"""Vistas de lectura electorales de E3 (ADR-014).

- `lectura.fuerza_territorial` (vista simple): el porcentaje de cada partido o columna del acta por municipio
  y elección, desde `lectura.resultado_territorio`. Se lee al momento; no hace falta refrescarla.
- `lectura.geometria_electoral` (materializada): las secciones de cada marco con cartografía y los distritos
  locales como unión de sus secciones (la distritación 2022 ya viene en `mgs_32`), en EPSG:4326 y en dos
  niveles de detalle. Las secciones se simplifican como mosaico (ST_CoverageSimplify) para que no queden
  huecos entre vecinas. Tolerancias en metros sobre EPSG:6372: 40 y 8 (secciones) y 200 y 40 (distritos).
  Un marco sin cartografía (2021) no tiene geometría: se pinta con la del provisional por número (estimado).
  Índice único para el refresco concurrente y permiso MAINTAIN para veta_app.
"""

from django.db import migrations

FUERZA = """
CREATE VIEW lectura.fuerza_territorial AS
SELECT r.eleccion_id, e.cargo, e.anio, r.clave AS cvegeo, p.key AS columna,
       p.value::numeric AS porcentaje, (r.votos ->> p.key)::numeric AS votos
FROM lectura.resultado_territorio r
JOIN oro.eleccion e ON e.id = r.eleccion_id
CROSS JOIN LATERAL jsonb_each_text(r.porcentajes) p
WHERE r.nivel = 'municipio';
GRANT SELECT ON lectura.fuerza_territorial TO veta_app;
"""

GEOMETRIA = """
CREATE MATERIALIZED VIEW lectura.geometria_electoral AS
WITH niveles(nivel_detalle, tolerancia) AS (VALUES (1, 40.0::float8), (2, 8.0::float8)),
secciones AS (
    SELECT s.marco_id, s.seccion, s.distrito_local, t.cvegeo AS municipio, s.geom
    FROM oro.seccion s
    JOIN oro.territorio t ON t.id = s.municipio_id
    WHERE s.geom IS NOT NULL
),
distritos AS (
    SELECT marco_id, distrito_local, ST_Multi(ST_Union(geom)) AS geom
    FROM secciones
    WHERE distrito_local IS NOT NULL
    GROUP BY marco_id, distrito_local
)
SELECT s.marco_id, 'seccion'::text AS nivel, s.seccion AS clave, s.municipio, s.distrito_local, n.nivel_detalle,
       ST_Multi(ST_Transform(
           ST_SetSRID(ST_CoverageSimplify(s.geom, n.tolerancia) OVER (PARTITION BY s.marco_id, n.nivel_detalle), 6372),
           4326
       ))::geometry(MultiPolygon, 4326) AS geom_4326,
       now() AS calculado_en
FROM secciones s
CROSS JOIN niveles n
UNION ALL
SELECT d.marco_id, 'distrito_local'::text, d.distrito_local, NULL, d.distrito_local, n.nivel_detalle,
       ST_Multi(ST_Transform(
           ST_SetSRID(ST_CoverageSimplify(d.geom, n.tolerancia * 5) OVER (PARTITION BY d.marco_id, n.nivel_detalle), 6372),
           4326
       ))::geometry(MultiPolygon, 4326),
       now()
FROM distritos d
CROSS JOIN niveles n;

CREATE UNIQUE INDEX geometria_electoral_llave ON lectura.geometria_electoral (marco_id, nivel, clave, nivel_detalle);
CREATE INDEX geometria_electoral_por_municipio ON lectura.geometria_electoral (marco_id, nivel, municipio);
GRANT SELECT, MAINTAIN ON lectura.geometria_electoral TO veta_app;
"""

QUITAR = """
DROP MATERIALIZED VIEW IF EXISTS lectura.geometria_electoral;
DROP VIEW IF EXISTS lectura.fuerza_territorial;
"""


class Migration(migrations.Migration):
    dependencies = [("territorial", "0012_resultado_territorio")]

    operations = [migrations.RunSQL(sql=FUERZA + GEOMETRIA, reverse_sql=QUITAR)]

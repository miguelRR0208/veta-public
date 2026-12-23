"""Vistas de lectura de territorial (ADR-014) y seguridad por fila de la configuración por campaña (RT-05).

- `lectura.indicador_territorio`: cada valor con la cifra estatal, la diferencia, el periodo anterior dentro
  de la misma metodología (vacío si no hay), el lugar estatal según el sentido (1 = mejor; la misma regla que
  `territorial.dominio.comparacion.lugar_estatal`), fuente, fechas y nota de la metodología.
- `lectura.geometria`: municipios y entidad en EPSG:4326, en dos niveles de detalle. Los municipios se
  simplifican como mosaico (ST_CoverageSimplify) para que no queden huecos ni encimados entre vecinos.
  Tolerancias en metros sobre EPSG:6372: 250 (nivel 1, vista estatal) y 25 (nivel 2, acercamiento).
- Ambas con índice único (refresco concurrente) y permiso MAINTAIN para veta_app (puede refrescarlas).
- `campana.ambito_campana` y `campana.indicador_mapa`: seguridad por fila forzada, con la misma política que
  las demás tablas de campaña (la suite RT-05 lo vigila).

Si cambia una columna de oro o de bronce que usan las vistas, la migración que la cambie debe borrarlas y
volver a crearlas.
"""

from django.db import migrations

INDICADOR_TERRITORIO = """
CREATE MATERIALIZED VIEW lectura.indicador_territorio AS
WITH base AS (
    SELECT v.indicador_id, v.territorio_id, v.periodo_etiqueta, v.periodo_inicio, v.metodologia_id,
           v.valor, v.error_estandar, v.cv, v.limite_inferior, v.limite_superior, v.marcas, v.origen,
           v.version_id, t.nivel, t.cvegeo, t.padre_id, i.sentido
    FROM oro.indicador_valor v
    JOIN oro.territorio t ON t.id = v.territorio_id
    JOIN oro.indicador i ON i.id = v.indicador_id
),
con_estado AS (
    SELECT b.*, e.valor AS valor_estatal
    FROM base b
    LEFT JOIN base e
           ON b.nivel = 'municipio' AND e.territorio_id = b.padre_id AND e.indicador_id = b.indicador_id
          AND e.periodo_etiqueta = b.periodo_etiqueta AND e.metodologia_id = b.metodologia_id
)
SELECT c.indicador_id, c.territorio_id, c.periodo_etiqueta, c.metodologia_id, c.nivel, c.cvegeo,
       c.valor, c.error_estandar, c.cv, c.limite_inferior, c.limite_superior, c.marcas, c.origen,
       c.valor_estatal,
       c.valor - c.valor_estatal AS diferencia_estatal,
       lag(c.valor) OVER anterior AS valor_anterior,
       lag(c.periodo_etiqueta) OVER anterior AS periodo_anterior,
       c.valor - lag(c.valor) OVER anterior AS cambio,
       CASE WHEN c.nivel = 'municipio' AND c.valor IS NOT NULL THEN
           rank() OVER (
               PARTITION BY c.indicador_id, c.periodo_etiqueta, c.metodologia_id, c.padre_id, c.nivel,
                            (c.valor IS NULL)
               ORDER BY CASE WHEN c.sentido = 'mas_es_peor' THEN c.valor END ASC,
                        CASE WHEN c.sentido <> 'mas_es_peor' THEN c.valor END DESC
           )
       END AS lugar_estatal,
       f.siglas AS fuente, cj.nombre AS conjunto, ver.id AS version_id,
       ver.fecha_corte, ver.fecha_publicacion, ver.fecha_obtencion,
       m.version AS metodologia_version, m.nota AS metodologia_nota,
       now() AS calculado_en
FROM con_estado c
JOIN oro.metodologia m ON m.id = c.metodologia_id
JOIN bronce.version ver ON ver.id = c.version_id
JOIN bronce.conjunto cj ON cj.id = ver.conjunto_id
JOIN bronce.fuente f ON f.id = cj.fuente_id
WINDOW anterior AS (PARTITION BY c.indicador_id, c.territorio_id, c.metodologia_id ORDER BY c.periodo_inicio);

CREATE UNIQUE INDEX indicador_territorio_llave
    ON lectura.indicador_territorio (indicador_id, territorio_id, periodo_etiqueta, metodologia_id);
CREATE INDEX indicador_territorio_por_indicador ON lectura.indicador_territorio (indicador_id, periodo_etiqueta);
GRANT SELECT, MAINTAIN ON lectura.indicador_territorio TO veta_app;
"""

GEOMETRIA = """
CREATE MATERIALIZED VIEW lectura.geometria AS
WITH niveles(nivel_detalle, tolerancia) AS (VALUES (1, 250.0::float8), (2, 25.0::float8))
SELECT m.territorio_id, t.cvegeo, 'municipio'::text AS nivel, n.nivel_detalle,
       ST_Multi(ST_Transform(
           -- ST_CoverageSimplify devuelve la geometría sin SRID: se le devuelve el 6372 antes de transformar.
           ST_SetSRID(ST_CoverageSimplify(m.geom, n.tolerancia) OVER (PARTITION BY m.cve_ent, n.nivel_detalle), 6372),
           4326
       ))::geometry(MultiPolygon, 4326) AS geom_4326,
       now() AS calculado_en
FROM oro.municipio m
JOIN oro.territorio t ON t.id = m.territorio_id
CROSS JOIN niveles n
UNION ALL
SELECT e.territorio_id, t.cvegeo, 'entidad'::text, n.nivel_detalle,
       ST_Multi(ST_Transform(ST_SimplifyPreserveTopology(e.geom, n.tolerancia), 4326))::geometry(MultiPolygon, 4326),
       now()
FROM oro.entidad e
JOIN oro.territorio t ON t.id = e.territorio_id
CROSS JOIN niveles n
WHERE e.geom IS NOT NULL;

CREATE UNIQUE INDEX geometria_llave ON lectura.geometria (territorio_id, nivel_detalle);
CREATE INDEX geometria_espacial ON lectura.geometria USING gist (geom_4326);
GRANT SELECT, MAINTAIN ON lectura.geometria TO veta_app;
"""

QUITAR_VISTAS = """
DROP MATERIALIZED VIEW IF EXISTS lectura.geometria;
DROP MATERIALIZED VIEW IF EXISTS lectura.indicador_territorio;
"""


def _rls(tabla: str) -> str:
    return (
        f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY; ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY; "
        f"CREATE POLICY aislamiento_campana ON {tabla} USING (campana_id = ANY (campana.actuales())) "
        f"WITH CHECK (campana_id = ANY (campana.actuales()));"
    )


def _sin_rls(tabla: str) -> str:
    return (
        f"DROP POLICY IF EXISTS aislamiento_campana ON {tabla}; ALTER TABLE {tabla} NO FORCE ROW LEVEL SECURITY; "
        f"ALTER TABLE {tabla} DISABLE ROW LEVEL SECURITY;"
    )


class Migration(migrations.Migration):
    dependencies = [("territorial", "0006_configuracion_campana"), ("ingesta", "0007_plata_eic2025")]

    operations = [
        migrations.RunSQL(sql=_rls("campana.ambito_campana"), reverse_sql=_sin_rls("campana.ambito_campana")),
        migrations.RunSQL(sql=_rls("campana.indicador_mapa"), reverse_sql=_sin_rls("campana.indicador_mapa")),
        migrations.RunSQL(sql=INDICADOR_TERRITORIO + GEOMETRIA, reverse_sql=QUITAR_VISTAS),
    ]

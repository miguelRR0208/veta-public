"""La vista `lectura.indicador_territorio` suma lo que necesita la API (commit 12 de E1).

- `valor_id`: el id de `oro.indicador_valor`, para que la pantalla pida de dónde sale un dato (RT-02, RT-16).
- `periodo_inicio` y `periodo_fin`: para elegir el periodo más reciente sin depender de la etiqueta.
- `total_lugares`: cuántos municipios con valor entran en el lugar estatal («3 de 58»).
- Índice por territorio: la ficha lee todas las cifras de un territorio.

Lo demás queda igual que en 0007 (misma regla del lugar estatal). La vista se borra y se crea de nuevo; la
reversa vuelve a la de 0007.
"""

from importlib import import_module

from django.db import migrations

ANTERIOR = import_module("veta.territorial.migrations.0007_lectura_y_seguridad").INDICADOR_TERRITORIO

INDICADOR_TERRITORIO = """
CREATE MATERIALIZED VIEW lectura.indicador_territorio AS
WITH base AS (
    SELECT v.id AS valor_id, v.indicador_id, v.territorio_id, v.periodo_etiqueta, v.periodo_inicio,
           v.periodo_fin, v.metodologia_id, v.valor, v.error_estandar, v.cv, v.limite_inferior,
           v.limite_superior, v.marcas, v.origen, v.version_id, t.nivel, t.cvegeo, t.padre_id, i.sentido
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
SELECT c.valor_id, c.indicador_id, c.territorio_id, c.periodo_etiqueta, c.periodo_inicio, c.periodo_fin,
       c.metodologia_id, c.nivel, c.cvegeo,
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
       CASE WHEN c.nivel = 'municipio' AND c.valor IS NOT NULL THEN
           count(c.valor) OVER (
               PARTITION BY c.indicador_id, c.periodo_etiqueta, c.metodologia_id, c.padre_id, c.nivel
           )
       END AS total_lugares,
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
CREATE UNIQUE INDEX indicador_territorio_valor ON lectura.indicador_territorio (valor_id);
CREATE INDEX indicador_territorio_por_indicador ON lectura.indicador_territorio (indicador_id, periodo_etiqueta);
CREATE INDEX indicador_territorio_por_territorio ON lectura.indicador_territorio (territorio_id);
GRANT SELECT, MAINTAIN ON lectura.indicador_territorio TO veta_app;
"""

QUITAR = "DROP MATERIALIZED VIEW IF EXISTS lectura.indicador_territorio;"


class Migration(migrations.Migration):
    dependencies = [("territorial", "0007_lectura_y_seguridad")]

    operations = [
        migrations.RunSQL(sql=QUITAR + INDICADOR_TERRITORIO, reverse_sql=QUITAR + ANTERIOR),
    ]

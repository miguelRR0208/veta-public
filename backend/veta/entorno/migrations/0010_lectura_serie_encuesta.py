"""Vista de lectura de las encuestas (E8, ADR-014): `lectura.serie_encuesta`.

Una fila por encuesta vigente, escenario, actor y métrica, con la ficha de la encuesta (sin calificarla:
decisión del usuario del 9 nov 2026), la fecha de la serie (fin del levantamiento o, si la casa no la publicó,
la de la nota, con `tipo_fecha`) y el grupo de la métrica (`oro.metrica_serie`; sin grupo, `otra`). El saldo
entra como métrica `saldo`: buena − mala si hay desglose (`origen = calculado`) y, si no, el publicado
(`origen = publicado`); `saldo_publicado` no sale como métrica aparte. Se refresca en concurrente al importar
un paquete y al capturar una encuesta. VETA no hace encuestas (R10).
"""

from django.db import migrations

SERIE_ENCUESTA = """
CREATE MATERIALIZED VIEW lectura.serie_encuesta AS
WITH enc AS (
    SELECT e.id AS encuesta_id, e.encuesta_id AS encuesta_clave, e.casa, e.cliente,
           e.levantamiento_inicio, e.levantamiento_fin, d.fecha AS fecha_publicacion,
           e.muestra, e.metodo, e.margen_error, e.registrada_ante, e.metodologia_publica, e.coincide_medio,
           coalesce(m.es_propio, false) AS medio_propio,
           coalesce(e.levantamiento_fin, e.levantamiento_inicio, d.fecha) AS fecha,
           CASE WHEN coalesce(e.levantamiento_fin, e.levantamiento_inicio) IS NOT NULL THEN 'levantamiento'
                WHEN d.fecha IS NOT NULL THEN 'publicacion'
                ELSE 'sin_fecha' END AS tipo_fecha
    FROM oro.encuesta e
    LEFT JOIN oro.documento d ON d.id = e.documento_id
    LEFT JOIN oro.medio m ON m.id = d.medio_id
    WHERE e.vigente
), res AS (
    SELECT r.encuesta_id, r.escenario, r.actor_id, r.metrica, r.valor
    FROM oro.encuesta_resultado r
    WHERE r.vigente
), opinion AS (
    SELECT encuesta_id, escenario, actor_id,
           max(valor) FILTER (WHERE metrica = 'opinion_buena') AS buena,
           max(valor) FILTER (WHERE metrica = 'opinion_mala') AS mala,
           max(valor) FILTER (WHERE metrica = 'saldo_publicado') AS publicado
    FROM res
    GROUP BY encuesta_id, escenario, actor_id
), puntos AS (
    SELECT encuesta_id, escenario, actor_id, metrica, valor, 'publicado'::text AS origen
    FROM res
    WHERE metrica <> 'saldo_publicado'
    UNION ALL
    SELECT encuesta_id, escenario, actor_id, 'saldo', buena - mala, 'calculado'
    FROM opinion
    WHERE buena IS NOT NULL AND mala IS NOT NULL
    UNION ALL
    SELECT encuesta_id, escenario, actor_id, 'saldo', publicado, 'publicado'
    FROM opinion
    WHERE publicado IS NOT NULL AND (buena IS NULL OR mala IS NULL)
)
SELECT p.encuesta_id, enc.encuesta_clave, enc.casa, enc.cliente, enc.fecha, enc.tipo_fecha,
       enc.levantamiento_inicio, enc.levantamiento_fin, enc.fecha_publicacion, enc.muestra, enc.metodo,
       enc.margen_error, enc.registrada_ante, enc.metodologia_publica, enc.coincide_medio, enc.medio_propio,
       p.escenario, coalesce(es.nombre, p.escenario) AS escenario_nombre,
       CASE WHEN p.metrica = 'saldo' THEN 'opinion' ELSE coalesce(ms.grupo, 'otra') END AS grupo,
       p.metrica, p.actor_id, a.clave AS actor_clave, a.nombre AS actor_nombre, a.tipo AS actor_tipo,
       p.valor, p.origen, now() AS calculado_en
FROM puntos p
JOIN enc ON enc.encuesta_id = p.encuesta_id
JOIN oro.actor a ON a.id = p.actor_id
LEFT JOIN oro.metrica_serie ms ON ms.metrica = p.metrica
LEFT JOIN oro.escenario_encuesta es ON es.clave = p.escenario;
CREATE UNIQUE INDEX serie_encuesta_llave
    ON lectura.serie_encuesta (encuesta_id, escenario, actor_id, metrica);
GRANT SELECT, MAINTAIN ON lectura.serie_encuesta TO veta_app;
"""
QUITAR = "DROP MATERIALIZED VIEW IF EXISTS lectura.serie_encuesta;"


class Migration(migrations.Migration):
    dependencies = [("entorno", "0009_verificacion_e8")]

    operations = [migrations.RunSQL(sql=SERIE_ENCUESTA, reverse_sql=QUITAR)]

"""Vista de lectura del historial de giras (ADR-014): `lectura.visita`.

Un evento público con municipio, con el actor, el documento que lo respalda y su medio (propio o no, R8) y
con quién estuvo (solo actores del catálogo, R4 y R5). `gira` no importa las tablas de `entorno`: la unión
con el documento se resuelve aquí, en la lectura. Se refresca (en concurrente) cuando `gira` termina de
importar los eventos; el rol de la aplicación puede leerla y refrescarla (MAINTAIN).

`fecha_es_publicacion` viaja a la vista: una fecha de nota no es la fecha de la visita (R11).
"""

from django.db import migrations

VISITA = """
CREATE MATERIALIZED VIEW lectura.visita AS
SELECT e.id AS evento_pk, e.evento_id, e.cvegeo, e.fecha, e.fecha_es_publicacion, e.tipo, e.localidad,
       a.id AS actor_id, a.clave AS actor_clave, a.nombre AS actor_nombre, a.tipo AS actor_tipo,
       e.doc_id, d.titulo AS documento_titulo, d.url AS documento_url,
       m.nombre AS medio, COALESCE(m.es_propio, false) AS medio_propio,
       COALESCE(
           (SELECT array_agg(c.nombre ORDER BY c.nombre)
            FROM oro.evento_actor ea JOIN oro.actor c ON c.id = ea.actor_id
            WHERE ea.evento_id = e.id),
           ARRAY[]::text[]
       ) AS con_quien,
       now() AS calculado_en
FROM oro.evento e
JOIN oro.actor a ON a.id = e.actor_id
LEFT JOIN oro.documento d ON d.doc_id = e.doc_id
LEFT JOIN oro.medio m ON m.id = d.medio_id
WHERE e.vigente AND e.cvegeo IS NOT NULL;

CREATE UNIQUE INDEX visita_llave ON lectura.visita (evento_pk);
CREATE INDEX visita_por_municipio ON lectura.visita (cvegeo, fecha DESC);
GRANT SELECT, MAINTAIN ON lectura.visita TO veta_app;
"""

QUITAR = "DROP MATERIALIZED VIEW IF EXISTS lectura.visita;"


class Migration(migrations.Migration):
    dependencies = [
        ("gira", "0001_eventos"),
        ("entorno", "0003_lectura_discurso"),
        ("plataforma", "0009_actores_y_papel"),
    ]

    operations = [migrations.RunSQL(sql=VISITA, reverse_sql=QUITAR)]

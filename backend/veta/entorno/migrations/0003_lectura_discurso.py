"""Vista de lectura del discurso por municipio (ADR-014): `lectura.discurso_conteo`.

Una fila por municipio, actor y tema con cuántas afirmaciones vigentes hay, cuántas salieron en un medio
propio del aspirante (R8: nunca cuentan como cobertura independiente), en cuántos documentos y de qué
fechas. La ficha del municipio la consulta en lugar de recorrer las afirmaciones. Se refresca (en
concurrente) cuando `entorno` termina de importar un paquete. Es una vista de solo lectura: el rol de la
aplicación puede leerla y refrescarla (MAINTAIN) sin ser dueño.

Nota: el conteo es de afirmaciones que **mencionan** el municipio (R11): no mide cuánto se habló de él
frente a otros, ni es una encuesta (R10).
"""

from django.db import migrations

DISCURSO_CONTEO = """
CREATE MATERIALIZED VIEW lectura.discurso_conteo AS
SELECT am.cvegeo,
       a.actor_id, ac.clave AS actor_clave, ac.nombre AS actor_nombre, ac.tipo AS actor_tipo,
       a.tema_id, t.clave AS tema_clave, t.descripcion AS tema_descripcion,
       count(*) AS afirmaciones,
       count(*) FILTER (WHERE m.es_propio) AS en_medio_propio,
       count(DISTINCT a.documento_id) AS documentos,
       min(d.fecha) AS primera_fecha,
       max(d.fecha) AS ultima_fecha,
       now() AS calculado_en
FROM oro.afirmacion_municipio am
JOIN oro.afirmacion a ON a.id = am.afirmacion_id AND a.vigente
JOIN oro.documento d ON d.id = a.documento_id
JOIN oro.medio m ON m.id = d.medio_id
JOIN oro.actor ac ON ac.id = a.actor_id
JOIN oro.tema_discurso t ON t.id = a.tema_id
GROUP BY am.cvegeo, a.actor_id, ac.clave, ac.nombre, ac.tipo, a.tema_id, t.clave, t.descripcion;

CREATE UNIQUE INDEX discurso_conteo_llave ON lectura.discurso_conteo (cvegeo, actor_id, tema_id);
GRANT SELECT, MAINTAIN ON lectura.discurso_conteo TO veta_app;
"""

QUITAR = "DROP MATERIALIZED VIEW IF EXISTS lectura.discurso_conteo;"


class Migration(migrations.Migration):
    dependencies = [
        ("entorno", "0002_encuestas"),
        ("plataforma", "0009_actores_y_papel"),
    ]

    operations = [migrations.RunSQL(sql=DISCURSO_CONTEO, reverse_sql=QUITAR)]

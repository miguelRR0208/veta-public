"""Contrato de discurso 1.3 (3 dic 2026): redes sociales y percepción; lectura de «Dolor y demanda» por asunto.

- `oro.demanda_ciudadana` suma la cita textual del paquete (anonimizada) y si coincide con su párrafo.
- `oro.percepcion`: lo que se dice de un actor, partido o gobierno (tono y quién lo dice por categoría).
  Pública como la demanda (sin `campana_id`, sin seguridad por fila): son hechos publicados. `cvegeo` nulo =
  estatal.
- `lectura.demanda_senal` y `lectura.percepcion` (ADR-014): una fila por señal o percepción vigente de un
  documento vigente, con lo que necesita la pantalla (asunto, quién lo dice, medio, tipo de documento, cita
  de ejemplo) y nada más: ni notas ni ligas (R5). Se refrescan con la demás lectura de entorno. La cita de
  una señal capturada a mano es su párrafo (ya anonimizado), recortado.
- El conjunto F-40 deja leer las columnas nuevas de `tablas/percepcion.csv` (como en 0014).
"""

import django.db.models.deletion
from django.db import migrations, models

COLUMNAS_PERCEPCION = ("percepcion_id", "sobre", "tono", "quien")
CONJUNTO = ("F-40", "Contrato de discurso 1.1")

LECTURA = """
CREATE MATERIALIZED VIEW lectura.demanda_senal AS
SELECT dc.id,
       dc.cvegeo,
       t.clave AS tema_clave, t.descripcion AS tema_descripcion,
       dc.asunto,
       dc.tipo,
       dc.formulada_por,
       dc.documento_id,
       dc.fecha,
       d.tipo AS documento_tipo,
       d.titulo AS documento_titulo,
       m.clave AS medio_clave, m.nombre AS medio_nombre, m.es_propio AS medio_propio,
       CASE WHEN dc.cita <> '' THEN dc.cita ELSE left(f.texto, 400) END AS cita,
       CASE WHEN dc.cita <> '' THEN dc.cita_coincide ELSE f.id IS NOT NULL END AS cita_verificada,
       now() AS calculado_en
FROM oro.demanda_ciudadana dc
JOIN oro.documento d ON d.id = dc.documento_id AND d.vigente
JOIN oro.medio m ON m.id = d.medio_id
JOIN oro.tema_discurso t ON t.id = dc.tema_id
LEFT JOIN plata.fragmento f ON f.id = dc.fragmento_id
WHERE dc.vigente;

CREATE UNIQUE INDEX demanda_senal_llave ON lectura.demanda_senal (id);
CREATE INDEX demanda_senal_fecha ON lectura.demanda_senal (fecha);
GRANT SELECT, MAINTAIN ON lectura.demanda_senal TO veta_app;

CREATE MATERIALIZED VIEW lectura.percepcion AS
SELECT p.id,
       p.cvegeo,
       p.sobre,
       coalesce(a.nombre, nullif(split_part(b.descripcion, ' (', 1), ''), p.sobre) AS sobre_nombre,
       CASE WHEN a.id IS NOT NULL THEN 'actor' ELSE coalesce(b.tipo, 'otro') END AS sobre_tipo,
       p.tono,
       p.quien,
       t.clave AS tema_clave, t.descripcion AS tema_descripcion,
       p.asunto,
       p.documento_id,
       p.fecha,
       d.tipo AS documento_tipo,
       d.titulo AS documento_titulo,
       m.clave AS medio_clave, m.nombre AS medio_nombre, m.es_propio AS medio_propio,
       p.cita,
       p.cita_coincide AS cita_verificada,
       now() AS calculado_en
FROM oro.percepcion p
JOIN oro.documento d ON d.id = p.documento_id AND d.vigente
JOIN oro.medio m ON m.id = d.medio_id
JOIN oro.tema_discurso t ON t.id = p.tema_id
LEFT JOIN oro.actor a ON a.clave = p.sobre
LEFT JOIN oro.blanco b ON b.clave = p.sobre
WHERE p.vigente;

CREATE UNIQUE INDEX percepcion_llave ON lectura.percepcion (id);
CREATE INDEX percepcion_fecha ON lectura.percepcion (fecha);
GRANT SELECT, MAINTAIN ON lectura.percepcion TO veta_app;
"""

QUITAR_LECTURA = """
DROP MATERIALIZED VIEW IF EXISTS lectura.percepcion;
DROP MATERIALIZED VIEW IF EXISTS lectura.demanda_senal;
"""


def permitir_columnas(apps, schema_editor):
    Conjunto = apps.get_model("ingesta", "Conjunto")
    for conjunto in Conjunto.objects.filter(fuente__clave=CONJUNTO[0], nombre=CONJUNTO[1]):
        campos = list(conjunto.campos_permitidos or [])
        if not campos:  # sin lista se lee todo: no hace falta agregar
            continue
        nuevos = [c for c in COLUMNAS_PERCEPCION if c not in campos]
        if nuevos:
            conjunto.campos_permitidos = campos + nuevos
            conjunto.save(update_fields=["campos_permitidos"])


class Migration(migrations.Migration):

    dependencies = [
        ('entorno', '0014_demanda_paquete'),
        ('plataforma', '0028_documento_redes'),
        ('ingesta', '0015_estimadores_encuesta'),
    ]

    operations = [
        migrations.AddField(
            model_name='demandaciudadana',
            name='cita',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='demandaciudadana',
            name='cita_coincide',
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name='Percepcion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('creado_en', models.DateTimeField(auto_now_add=True)),
                ('creado_por', models.BigIntegerField(blank=True, null=True)),
                ('actualizado_en', models.DateTimeField(auto_now=True)),
                ('actualizado_por', models.BigIntegerField(blank=True, null=True)),
                ('cvegeo', models.TextField(blank=True, null=True)),
                ('sobre', models.TextField()),
                ('tono', models.TextField()),
                ('quien', models.TextField()),
                ('asunto', models.TextField()),
                ('cita', models.TextField(blank=True, default='')),
                ('cita_coincide', models.BooleanField(default=False)),
                ('notas', models.TextField(blank=True, default='')),
                ('fecha', models.DateField()),
                ('vigente', models.BooleanField(default=True)),
                ('clave_paquete', models.TextField(blank=True, null=True, unique=True)),
                ('documento', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='entorno.documento')),
                ('fragmento', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='entorno.fragmento')),
                ('lote', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='entorno.lotecaptura')),
                ('origen_registro', models.ForeignKey(db_column='origen_registro', default='persona', on_delete=django.db.models.deletion.PROTECT, related_name='+', to='plataforma.domorigenregistro')),
                ('tema', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='entorno.temadiscurso')),
            ],
            options={
                'db_table': 'oro"."percepcion',
                'ordering': ['-fecha', 'id'],
                'constraints': [models.CheckConstraint(condition=models.Q(('cvegeo__isnull', True), ('cvegeo__regex', '^\\d{5}$'), _connector='OR'), name='percepcion_cvegeo_municipal_o_estatal'), models.CheckConstraint(condition=models.Q(('tono__in', ('favorable', 'desfavorable', 'mixto'))), name='percepcion_tono'), models.CheckConstraint(condition=models.Q(('quien__in', ('ciudadania', 'organizacion', 'politico', 'columnista', 'medio', 'partido_propio'))), name='percepcion_quien'), models.CheckConstraint(condition=models.Q(('sobre', ''), _negated=True), name='percepcion_con_sobre'), models.CheckConstraint(condition=models.Q(('asunto', ''), _negated=True), name='percepcion_con_asunto')],
            },
        ),
        migrations.RunSQL(sql=LECTURA, reverse_sql=QUITAR_LECTURA),
        migrations.RunPython(permitir_columnas, migrations.RunPython.noop),
    ]

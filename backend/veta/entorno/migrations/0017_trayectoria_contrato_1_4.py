"""Contrato de discurso 1.4 (9 dic 2026): trayectoria con candidaturas, precisión de la fecha y tema de la fuente.

- `oro.dom_tipo_trayectoria` suma `candidatura` (la jornada electoral en que alguien fue candidato, con su
  resultado y la fuente oficial: IEEZ, INE, TEPJF). Se inserta aquí para que una base existente lo tenga antes de
  importar el paquete (`cargar_catalogos` lo mantiene después, desde `dominios.csv`).
- `oro.trayectoria.fecha_precision` (dia, mes, anio): una fecha de solo año se guarda como AAAA-01-01 y se muestra
  como el año.
- `oro.trayectoria.tema_fuente`: el tema tal como lo clasifica la fuente oficial (p. ej. el SIL), etiquetas separadas
  por «;». VETA lo traduce a su catálogo con `catalogos/discurso/temas_fuente.csv`; la regla de palabras queda de
  respaldo.
- El conjunto F-40 deja leer las dos columnas nuevas de `tablas/trayectoria.csv` (como en 0014 y 0015).
"""

from django.db import migrations, models

CANDIDATURA = (
    "INSERT INTO oro.dom_tipo_trayectoria (clave, nombre, orden, activo) "
    "VALUES ('candidatura', 'Candidatura', 6, true) ON CONFLICT (clave) DO NOTHING;"
)
COLUMNAS = ("fecha_precision", "tema_fuente")
CONJUNTO = ("F-40", "Contrato de discurso 1.1")


def permitir_columnas(apps, schema_editor):
    Conjunto = apps.get_model("ingesta", "Conjunto")
    for conjunto in Conjunto.objects.filter(fuente__clave=CONJUNTO[0], nombre=CONJUNTO[1]):
        campos = list(conjunto.campos_permitidos or [])
        if not campos:  # sin lista se lee todo: no hace falta agregar
            continue
        nuevos = [c for c in COLUMNAS if c not in campos]
        if nuevos:
            conjunto.campos_permitidos = campos + nuevos
            conjunto.save(update_fields=["campos_permitidos"])


class Migration(migrations.Migration):

    dependencies = [
        ('entorno', '0016_ubicacion_de_cifras'),
        ('ingesta', '0015_estimadores_encuesta'),
        ('plataforma', '0028_documento_redes'),
    ]

    operations = [
        migrations.AddField(
            model_name='trayectoria',
            name='fecha_precision',
            field=models.TextField(default='dia'),
        ),
        migrations.AddField(
            model_name='trayectoria',
            name='tema_fuente',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddConstraint(
            model_name='trayectoria',
            constraint=models.CheckConstraint(condition=models.Q(('fecha_precision__in', ('dia', 'mes', 'anio'))), name='trayectoria_fecha_precision'),
        ),
        migrations.RunSQL(CANDIDATURA, migrations.RunSQL.noop),
        migrations.RunPython(permitir_columnas, migrations.RunPython.noop),
    ]

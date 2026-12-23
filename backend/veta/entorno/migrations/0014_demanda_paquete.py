"""Contrato de discurso 1.2 (2 dic 2026): la demanda viaja en el paquete.

- `oro.demanda_ciudadana` suma `asunto` (de qué se queja la gente, lista viva) y `clave_paquete` (el
  `senal_id` estable del paquete; nulo en lo capturado a mano, que el importador nunca toca).
- El conjunto F-40 («Contrato de discurso 1.1») deja leer las columnas nuevas de `tablas/demanda.csv`. La
  semilla no actualiza conjuntos que ya existen, por eso va aquí.
"""

from django.db import migrations, models

COLUMNAS_DEMANDA = ("senal_id", "municipio", "asunto", "formulada_por", "fragmento")
CONJUNTO = ("F-40", "Contrato de discurso 1.1")


def permitir_columnas(apps, schema_editor):
    Conjunto = apps.get_model("ingesta", "Conjunto")
    for conjunto in Conjunto.objects.filter(fuente__clave=CONJUNTO[0], nombre=CONJUNTO[1]):
        campos = list(conjunto.campos_permitidos or [])
        if not campos:  # sin lista se lee todo: no hace falta agregar
            continue
        nuevos = [c for c in COLUMNAS_DEMANDA if c not in campos]
        if nuevos:
            conjunto.campos_permitidos = campos + nuevos
            conjunto.save(update_fields=["campos_permitidos"])


class Migration(migrations.Migration):
    dependencies = [
        ("entorno", "0013_conversacion_e9"),
        ("ingesta", "0015_estimadores_encuesta"),
    ]

    operations = [
        migrations.AddField(
            model_name="demandaciudadana",
            name="asunto",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="demandaciudadana",
            name="clave_paquete",
            field=models.TextField(blank=True, null=True, unique=True),
        ),
        migrations.RunPython(permitir_columnas, migrations.RunPython.noop),
    ]

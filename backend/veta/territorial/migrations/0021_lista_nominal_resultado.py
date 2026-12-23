"""C-23 (13 nov 2026): la lista nominal de la jornada en el resultado de cada territorio. Se llena al recalcular
los resultados (`actualizar_resultados`); mientras tanto queda vacía."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("territorial", "0020_quejas_publicadas"),
    ]

    operations = [
        migrations.AddField(
            model_name="resultadoterritorio",
            name="lista_nominal",
            field=models.IntegerField(blank=True, null=True),
        ),
    ]

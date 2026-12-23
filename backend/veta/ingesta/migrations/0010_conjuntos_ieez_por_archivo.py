# Opción A (4 nov 2026): un conjunto por archivo del IEEZ, no por hoja. La siembra no borra conjuntos que
# salen del CSV (su historia de versiones depende de ellos), así que esta migración retira los cinco
# conjuntos por hoja que sembró el commit 1 de E3: se borran si nada los usa; si algo los protege (una
# versión o un indicador), quedan como no permitidos para que no se puedan elegir al subir un archivo.

from django.db import migrations, transaction
from django.db.models import ProtectedError

POR_HOJA = (
    "Cómputos 2020-2021 por casilla, gubernatura (hoja 20210720_1830_COMP_GOB_Zac)",
    "Cómputos 2020-2021 por casilla, diputaciones (hoja 20210722_2135_COMP_DIP_Zac)",
    "Cómputos 2020-2021 por casilla, ayuntamientos (hoja 20210720_1830_COMP_AYU_Zac)",
    "Cómputos 2023-2024 por casilla, ayuntamientos (hoja AYUNTAMIENTOS)",
    "Cómputos 2023-2024 por casilla, diputaciones (hoja DIPUTACIONES)",
)


def retirar_conjuntos_por_hoja(apps, schema_editor):
    Conjunto = apps.get_model("ingesta", "Conjunto")
    for conjunto in Conjunto.objects.filter(fuente__clave="F-19", nombre__in=POR_HOJA):
        try:
            with transaction.atomic():
                conjunto.delete()
        except ProtectedError:
            Conjunto.objects.filter(pk=conjunto.pk).update(permitido=False)


class Migration(migrations.Migration):
    dependencies = [
        ("ingesta", "0009_plata_ieez_computo_casilla"),
    ]

    operations = [migrations.RunPython(retirar_conjuntos_por_hoja, migrations.RunPython.noop)]

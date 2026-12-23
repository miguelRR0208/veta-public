"""8 dic 2026: cada cifra citada se respalda con el párrafo que la contiene (decisión del usuario).

- `oro.cifra_citada.localizador`: el párrafo de su documento donde está escrita la cifra (puede no ser el de su
  afirmación); `ubicacion`: cómo se encontró (`afirmacion`, `vecino`, `documento`) o por qué no hay
  (`no_aparece`, `sin_texto`). La importación del paquete los calcula; aquí se calculan para las cifras que ya
  están en la base, con la misma regla (`veta.entorno.dominio.ubicacion_cifras`).
- La regla de validación `cifra_no_aparece` (D-04) se inserta para que una base existente la tenga antes de la
  siguiente carga (`cargar_catalogos` la mantiene después).
"""

from decimal import Decimal
from typing import Any

from django.db import migrations, models

from veta.entorno.dominio.fragmentos import Fragmento as FragmentoDominio
from veta.entorno.dominio.ubicacion_cifras import ubicar

REGLA = (
    "INSERT INTO oro.dom_regla_validacion (clave, nombre, orden, activo) "
    "VALUES ('cifra_no_aparece', 'La cifra no aparece en el documento citado', 29, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


def ubicar_existentes(apps: Any, schema_editor: Any) -> None:
    CifraCitada = apps.get_model("entorno", "CifraCitada")
    Fragmento = apps.get_model("entorno", "Fragmento")
    por_documento: dict[int, list[FragmentoDominio]] = {}
    for c in CifraCitada.objects.select_related("afirmacion").iterator():
        a = c.afirmacion
        if a.documento_id not in por_documento:
            por_documento[a.documento_id] = [
                FragmentoDominio(f.localizador, f.texto, f.orden, f.dudoso)
                for f in Fragmento.objects.filter(documento_texto__documento_id=a.documento_id).order_by(
                    "orden"
                )
            ]
        fragmentos = por_documento[a.documento_id]
        u = ubicar(
            Decimal(c.valor),
            Decimal(c.valor_maximo) if c.valor_maximo is not None else None,
            c.unidad,
            c.indicador_texto,
            a.localizador,
            fragmentos,
            con_texto=bool(fragmentos),
        )
        CifraCitada.objects.filter(pk=c.pk).update(localizador=u.localizador, ubicacion=u.como)


class Migration(migrations.Migration):
    dependencies = [
        ("entorno", "0015_percepcion_y_redes"),
        ("ingesta", "0015_estimadores_encuesta"),
        ("plataforma", "0028_documento_redes"),
        ("territorial", "0024_union_con_develop"),
    ]

    operations = [
        migrations.AddField(
            model_name="cifracitada",
            name="localizador",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="cifracitada",
            name="ubicacion",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="cifracitada",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("ubicacion__isnull", True),
                    ("ubicacion__in", ["afirmacion", "vecino", "documento", "no_aparece", "sin_texto"]),
                    _connector="OR",
                ),
                name="cifra_ubicacion_valida",
            ),
        ),
        migrations.RunSQL(REGLA, migrations.RunSQL.noop),
        migrations.RunPython(ubicar_existentes, migrations.RunPython.noop),
    ]

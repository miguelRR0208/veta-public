"""9 dic 2026: un hallazgo del paquete puede citar escucha social (decisión del usuario).

Las señales de demanda ya eran un tipo de evidencia (`demanda_ciudadana`, E11); se suma `percepcion` (lo que se
dice de un actor, contrato 1.3, D-48 → `oro.percepcion`). El valor del catálogo se inserta aquí para que una
base existente lo tenga antes de importar el siguiente paquete (`cargar_catalogos` lo mantiene después) y el
disparador que valida la evidencia aprende su tabla.
"""

from django.db import migrations

TIPO = (
    "INSERT INTO oro.dom_tipo_evidencia (clave, nombre, orden, activo) "
    "VALUES ('percepcion', 'Percepción (lo que se dice de un actor)', 11, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


def _funcion(con_percepcion: bool) -> str:
    percepcion = "        WHEN 'percepcion' THEN 'oro.percepcion'\n" if con_percepcion else ""
    return f"""
CREATE OR REPLACE FUNCTION campana.validar_evidencia() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    tabla text;
    existe boolean;
BEGIN
    tabla := CASE NEW.tipo_evidencia
        WHEN 'afirmacion' THEN 'oro.afirmacion'
        WHEN 'encuesta' THEN 'oro.encuesta'
        WHEN 'encuesta_resultado' THEN 'oro.encuesta_resultado'
        WHEN 'cifra_citada' THEN 'oro.cifra_citada'
        WHEN 'evento' THEN 'oro.evento'
        WHEN 'trayectoria' THEN 'oro.trayectoria'
        WHEN 'propuesta' THEN 'oro.propuesta'
        WHEN 'indicador_valor' THEN 'oro.indicador_valor'
        WHEN 'demanda_ciudadana' THEN 'oro.demanda_ciudadana'
{percepcion}        ELSE NULL
    END;
    IF tabla IS NULL THEN
        RAISE EXCEPTION 'El tipo de evidencia "%" todavía no tiene tabla de hechos', NEW.tipo_evidencia
            USING ERRCODE = 'check_violation';
    END IF;
    EXECUTE format('SELECT EXISTS (SELECT 1 FROM %s WHERE id = $1)', tabla) INTO existe USING NEW.referencia_id;
    IF NOT existe THEN
        RAISE EXCEPTION 'La evidencia % de tipo "%" no existe en %', NEW.referencia_id, NEW.tipo_evidencia, tabla
            USING ERRCODE = 'foreign_key_violation';
    END IF;
    RETURN NEW;
END
$$;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("hallazgos", "0009_ataque_intensificado"),
        ("entorno", "0016_ubicacion_de_cifras"),
    ]

    operations = [
        migrations.RunSQL(TIPO, migrations.RunSQL.noop),
        migrations.RunSQL(sql=_funcion(True), reverse_sql=_funcion(False)),
    ]

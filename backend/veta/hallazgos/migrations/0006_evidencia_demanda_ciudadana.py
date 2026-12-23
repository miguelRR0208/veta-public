"""E11, sesión 3 (decisión 18): tipo de evidencia `demanda_ciudadana` (D-48 → `oro.demanda_ciudadana`).

La regla `coincidencia_demanda` cita las señales de demanda ciudadana (independientes) del tema en el
municipio. El valor del catálogo se inserta aquí para que una base existente lo tenga antes de que la regla lo
use (`cargar_catalogos` lo mantiene después) y el disparador que valida la evidencia aprende su tabla.
"""

from django.db import migrations

TIPO = (
    "INSERT INTO oro.dom_tipo_evidencia (clave, nombre, orden, activo) "
    "VALUES ('demanda_ciudadana', 'Señal de demanda ciudadana', 10, true) ON CONFLICT (clave) DO NOTHING;"
)


def _funcion(con_demanda: bool) -> str:
    demanda = "        WHEN 'demanda_ciudadana' THEN 'oro.demanda_ciudadana'\n" if con_demanda else ""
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
{demanda}        ELSE NULL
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
        ("hallazgos", "0005_contraste_revision"),
        ("entorno", "0013_conversacion_e9"),
        ("plataforma", "0027_parametros_gira_e11"),
    ]

    operations = [
        migrations.RunSQL(sql=TIPO, reverse_sql=migrations.RunSQL.noop),
        migrations.RunSQL(sql=_funcion(True), reverse_sql=_funcion(False)),
    ]

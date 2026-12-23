"""Seguridad por fila de los hallazgos (RT-05, ADR-025) y validación de su evidencia (RF-G-10).

- Las cinco tablas llevan `campana_id`: seguridad por fila activa y **forzada** con la política genérica
  `aislamiento_campana`, como todas las tablas de campaña (el SQL va aquí y no en `HabilitarRLS` porque un
  módulo no importa los adaptadores de otro; igual que en `territorial`).
- `campana.hallazgo_evidencia` es una referencia polimórfica (tipo + llave): ninguna llave foránea puede
  validarla, así que lo hace un disparador. Comprueba que la llave exista en la tabla que dice el tipo. Los
  tipos cuya tabla aún no existe (`resultado_electoral`, de E3) se rechazan con un mensaje claro en lugar de
  aceptar una referencia que no se puede comprobar.
"""

from django.db import migrations

FUNCION = """
CREATE FUNCTION campana.validar_evidencia() RETURNS trigger LANGUAGE plpgsql AS $$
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
        ELSE NULL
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

CREATE TRIGGER hallazgo_evidencia_valida
    BEFORE INSERT OR UPDATE OF tipo_evidencia, referencia_id ON campana.hallazgo_evidencia
    FOR EACH ROW EXECUTE FUNCTION campana.validar_evidencia();
"""

QUITAR = """
DROP TRIGGER IF EXISTS hallazgo_evidencia_valida ON campana.hallazgo_evidencia;
DROP FUNCTION IF EXISTS campana.validar_evidencia();
"""


def _rls(tabla: str) -> str:
    return (
        f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY; ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY; "
        f"CREATE POLICY aislamiento_campana ON {tabla} USING (campana_id = ANY (campana.actuales())) "
        f"WITH CHECK (campana_id = ANY (campana.actuales()));"
    )


def _sin_rls(tabla: str) -> str:
    return (
        f"DROP POLICY IF EXISTS aislamiento_campana ON {tabla}; "
        f"ALTER TABLE {tabla} NO FORCE ROW LEVEL SECURITY; ALTER TABLE {tabla} DISABLE ROW LEVEL SECURITY;"
    )


TABLAS = (
    "campana.hallazgo",
    "campana.hallazgo_actor",
    "campana.hallazgo_tema",
    "campana.hallazgo_municipio",
    "campana.hallazgo_evidencia",
)


class Migration(migrations.Migration):
    dependencies = [
        ("hallazgos", "0001_hallazgos_de_campana"),
        ("gira", "0001_eventos"),
        ("territorial", "0005_indicador_valor"),
    ]

    operations = [
        *(migrations.RunSQL(sql=_rls(t), reverse_sql=_sin_rls(t)) for t in TABLAS),
        migrations.RunSQL(sql=FUNCION, reverse_sql=QUITAR),
    ]

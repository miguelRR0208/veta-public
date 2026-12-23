"""bronce.version es la raíz del linaje (RT-02, RT-16): no se edita ni se borra.

- Un disparador rechaza cualquier cambio salvo el estado (recibida → procesada, cuarentena…) y las
  columnas de auditoría de ese cambio. Aplica a todos los roles, incluido el dueño.
- El rol de la aplicación (veta_app) no puede borrar ni truncar versiones.
"""

from django.db import migrations

DISPARADOR = """
CREATE FUNCTION bronce.version_inmutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (to_jsonb(NEW) - ARRAY['estado', 'actualizado_en', 'actualizado_por'])
       IS DISTINCT FROM
       (to_jsonb(OLD) - ARRAY['estado', 'actualizado_en', 'actualizado_por']) THEN
        RAISE EXCEPTION 'bronce.version es inmutable: solo puede cambiar su estado (id %)', OLD.id
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER version_inmutable
    BEFORE UPDATE ON bronce.version
    FOR EACH ROW EXECUTE FUNCTION bronce.version_inmutable();
"""

QUITAR_DISPARADOR = """
DROP TRIGGER IF EXISTS version_inmutable ON bronce.version;
DROP FUNCTION IF EXISTS bronce.version_inmutable();
"""


class Migration(migrations.Migration):
    dependencies = [("ingesta", "0001_bronce")]

    operations = [
        migrations.RunSQL(sql=DISPARADOR, reverse_sql=QUITAR_DISPARADOR),
        migrations.RunSQL(
            sql="REVOKE DELETE, TRUNCATE ON bronce.version FROM veta_app;",
            reverse_sql="GRANT DELETE ON bronce.version TO veta_app;",
        ),
    ]

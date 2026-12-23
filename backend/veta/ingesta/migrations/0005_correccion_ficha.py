"""ADR-041: la ficha de una versión se puede corregir, solo en modo de corrección y solo en sus campos.

El disparador de 0002 rechazaba todo salvo el estado. Ahora, si la transacción activó el modo de corrección
(`set_config('veta.correccion_ficha', 'on', true)`, lo hace el comando `corregir_ficha`), también deja
cambiar la ficha y sus fechas. La huella, la ruta, el tamaño, el conjunto y el mecanismo siguen inmutables.
No es una barrera contra un rol malicioso (cualquier rol puede activar el modo): evita cambios por descuido;
la bitácora registra cada corrección con su motivo.
"""

from django.db import migrations

NUEVA = """
CREATE OR REPLACE FUNCTION bronce.version_inmutable() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    libres text[] := ARRAY['estado', 'actualizado_en', 'actualizado_por'];
BEGIN
    IF current_setting('veta.correccion_ficha', true) = 'on' THEN
        libres := libres || ARRAY['ficha', 'fecha_obtencion', 'fecha_publicacion', 'fecha_corte'];
    END IF;
    IF (to_jsonb(NEW) - libres) IS DISTINCT FROM (to_jsonb(OLD) - libres) THEN
        RAISE EXCEPTION 'bronce.version es inmutable: solo puede cambiar su estado (id %)', OLD.id
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$$;
"""

ANTERIOR = """
CREATE OR REPLACE FUNCTION bronce.version_inmutable() RETURNS trigger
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
"""


class Migration(migrations.Migration):
    dependencies = [("ingesta", "0004_plata_mg2025")]

    operations = [migrations.RunSQL(sql=NUEVA, reverse_sql=ANTERIOR)]

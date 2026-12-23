"""Esquemas de las zonas de datos y permisos del rol de la aplicación (ADR-013, ADR-025).

Corre como veta_owner (servicio `migrar`). Crea los seis esquemas y da a veta_app solo lectura y escritura
de filas (SELECT, INSERT, UPDATE, DELETE): nada de crear, alterar ni truncar. Los privilegios por defecto
cubren las tablas que creen las migraciones siguientes; el GRANT sobre lo existente cubre las tablas de
Django que se hayan creado antes que esta migración. La bitácora le quita UPDATE y DELETE en su migración.
"""

from django.db import migrations

ESQUEMAS = ["bronce", "plata", "oro", "campana", "lectura", "operacion"]
TODOS = ", ".join([*ESQUEMAS, "public"])

ADELANTE = [
    *[f"CREATE SCHEMA IF NOT EXISTS {e} AUTHORIZATION veta_owner;" for e in ESQUEMAS],
    f"GRANT USAGE ON SCHEMA {TODOS} TO veta_app;",
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {TODOS} TO veta_app;",
    f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {TODOS} TO veta_app;",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE veta_owner IN SCHEMA {TODOS} "
    "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO veta_app;",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE veta_owner IN SCHEMA {TODOS} "
    "GRANT USAGE, SELECT ON SEQUENCES TO veta_app;",
]

ATRAS = [
    f"ALTER DEFAULT PRIVILEGES FOR ROLE veta_owner IN SCHEMA {TODOS} "
    "REVOKE USAGE, SELECT ON SEQUENCES FROM veta_app;",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE veta_owner IN SCHEMA {TODOS} "
    "REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM veta_app;",
    # RESTRICT: no borra un esquema que ya tenga tablas.
    *[f"DROP SCHEMA IF EXISTS {e} RESTRICT;" for e in reversed(ESQUEMAS)],
]


class Migration(migrations.Migration):
    initial = True
    dependencies: list[tuple[str, str]] = []

    operations = [migrations.RunSQL(sql=ADELANTE, reverse_sql=ATRAS)]

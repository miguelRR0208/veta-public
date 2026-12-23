"""Crea o pone al día el rol `veta_respaldo` (E6, ADR-032). Lo corre el servicio migrar; es idempotente.

El rol solo lee (`pg_read_all_data`) y pasa por encima de la seguridad por fila (`BYPASSRLS`): un respaldo
que omitiera las filas de alguna campaña no serviría para restaurar. No crea ni cambia nada más. Crear roles
pide al superusuario de la imagen (`POSTGRES_USER`), que ya está en el archivo de secretos; si falta su
contraseña o la de `VETA_RESPALDO_PASSWORD`, avisa y no hace nada (el respaldo dirá qué falta).
"""

import os
from typing import Any

import psycopg
from django.conf import settings
from django.core.management.base import BaseCommand
from psycopg import sql

ROL = "veta_respaldo"


class Command(BaseCommand):
    help = "Crea o actualiza el rol de solo lectura con el que se respalda la base (idempotente)."

    def handle(self, *args: Any, **opciones: Any) -> None:
        contrasena = str(settings.VETA_RESPALDO_DB_CONTRASENA)
        superusuario = os.environ.get("POSTGRES_USER", "")
        clave_super = os.environ.get("POSTGRES_PASSWORD", "")
        if not contrasena or not superusuario or not clave_super:
            self.stdout.write("veta_respaldo: sin VETA_RESPALDO_PASSWORD o sin superusuario; no se tocó nada")
            return
        base = settings.DATABASES["default"]
        nombre = str(base["NAME"])
        with psycopg.connect(
            host=str(base["HOST"]),
            port=str(base["PORT"]),
            dbname="postgres",
            user=superusuario,
            password=clave_super,
            autocommit=True,
        ) as conexion:
            existe = conexion.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [ROL]).fetchone()
            orden = "ALTER ROLE {} WITH" if existe else "CREATE ROLE {} WITH"
            conexion.execute(
                sql.SQL(
                    orden + " LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT BYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(ROL), sql.Literal(contrasena))
            )
            conexion.execute(sql.SQL("GRANT pg_read_all_data TO {}").format(sql.Identifier(ROL)))
            conexion.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(nombre), sql.Identifier(ROL)
                )
            )
        self.stdout.write(f"{ROL}: {'actualizado' if existe else 'creado'}")

"""Secretos de las fuentes (RT-06, R9): tokens de API en `~/.config/veta/.env`, fuera del repositorio.

El conjunto guarda solo el **nombre** de la variable (`VETA_TOKEN_BANXICO`); el valor se lee del entorno del
proceso en el momento de usarlo y nunca se escribe en la base, en la bitácora ni en el registro técnico.
Solo se leen variables con el prefijo `VETA_TOKEN_`: una configuración no puede pedir la contraseña de la
base ni otro secreto del sistema.
"""

import os
import re

PATRON_SECRETO = re.compile(r"^VETA_TOKEN_[A-Z0-9_]+$")


class SecretosEntorno:
    def obtener(self, nombre: str) -> str | None:
        if not PATRON_SECRETO.fullmatch(nombre):
            return None
        valor = os.environ.get(nombre, "").strip()
        return valor or None

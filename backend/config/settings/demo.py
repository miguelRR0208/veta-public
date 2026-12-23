"""Demostración local (y base del servidor posterior).

Ningún valor por defecto inseguro: si falta un secreto, no arranca.
"""

from .base import *  # noqa: F403
from .base import DATABASES, SECRET_KEY
from .validacion import validar_secretos

DEBUG = False

validar_secretos(SECRET_KEY, str(DATABASES["default"]["PASSWORD"]))

# La demostración escucha solo en 127.0.0.1 por HTTP (ADR-009). Al desplegar con HTTPS se activan
# SESSION_COOKIE_SECURE, CSRF_COOKIE_SECURE y SECURE_HSTS_SECONDS en un archivo de settings del servidor.
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

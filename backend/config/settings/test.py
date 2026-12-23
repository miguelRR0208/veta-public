"""Pruebas: pytest contra PostGIS real (ADR-023). La base de pruebas la crea veta_owner desde template1,
que ya trae postgis y pgcrypto. Las pruebas de seguridad por fila se conectan además como veta_app."""

from .base import *  # noqa: F403
from .base import DATABASES, env

SECRET_KEY = "solo-pruebas"  # noqa: S105  valor fijo de pruebas, no es un secreto
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

DATABASES["default"]["USER"] = "veta_owner"
DATABASES["default"]["PASSWORD"] = env("VETA_OWNER_PASSWORD")
DATABASES["default"]["TEST"] = {"NAME": "test_veta"}

# Servidor local de prueba de los revisores (E6): HTTP solo hacia 127.0.0.1 y sin esperas entre peticiones.
VETA_RED_PERMITIR_LOCAL = True
VETA_RED_ESPERA_S = 0.0
# Las pruebas usan siempre las plantillas ficticias; las de datos reales leen VETA_PRIVADO_DIR del entorno.
VETA_PRIVADO_DIR = None

Q_CLUSTER = {**Q_CLUSTER, "sync": True}  # noqa: F405  las tareas corren en el mismo proceso

# En pruebas no se corre collectstatic: almacén simple, sin manifiesto.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# whitenoise sirve archivos compilados; en pruebas no hay carpeta de estáticos.
MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]  # noqa: F405

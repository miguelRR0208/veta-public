"""Validaciones de la configuración que no deben depender de importar un archivo de settings."""

from django.core.exceptions import ImproperlyConfigured

LARGO_MINIMO_CLAVE = 40


def validar_secretos(secret_key: str, contrasena_base: str) -> None:
    """Detiene el arranque si falta un secreto: `demo` no tiene valores por defecto inseguros."""
    if not secret_key or len(secret_key) < LARGO_MINIMO_CLAVE:
        raise ImproperlyConfigured(
            f"DJANGO_SECRET_KEY falta o es demasiado corta (mínimo {LARGO_MINIMO_CLAVE} caracteres)."
        )
    if not contrasena_base:
        raise ImproperlyConfigured(
            "Falta la contraseña del rol de la base (VETA_APP_PASSWORD o VETA_OWNER_PASSWORD)."
        )

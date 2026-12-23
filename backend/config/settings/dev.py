"""Desarrollo local: servidor de desarrollo de Django con el código montado."""

from .base import *  # noqa: F403
from .base import env

DEBUG = True
SECRET_KEY = env("DJANGO_SECRET_KEY") or "solo-desarrollo-no-usar-en-demo"

# La SPA en desarrollo llega por el proxy de Vite (127.0.0.1:5173), que reenvía a web:8000.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "web"]  # noqa: F405
CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]

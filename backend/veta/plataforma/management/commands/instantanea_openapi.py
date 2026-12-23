"""Escribe backend/openapi.json: el contrato de la API que vigila la prueba de instantánea y del que se
generan los tipos de TypeScript del frontend (ADR-011). Correrlo solo cuando la API cambia a propósito."""

import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand

RUTA = Path(settings.BASE_DIR) / "openapi.json"


class Command(BaseCommand):
    help = "Regenera la instantánea del OpenAPI (backend/openapi.json)."

    def handle(self, *args: Any, **opciones: Any) -> None:
        from config.api import api

        esquema = api.get_openapi_schema()
        RUTA.write_text(
            json.dumps(esquema, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        self.stdout.write(f"OpenAPI escrito en {RUTA.name}")

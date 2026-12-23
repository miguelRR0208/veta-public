"""Historial de versiones de la configuración de cálculo (campana.parametros), solo lectura.

Se edita en «Configuración electoral de la campaña» (territorial): cada guardado crea una versión nueva.
La seguridad por fila deja ver solo las versiones de la campaña activa (RT-05).
"""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from veta.plataforma.adaptadores.orm.configuracion import ParametrosCampana


@admin.register(ParametrosCampana)
class ParametrosCampanaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = [
        "id",
        "vigente_desde",
        "margen_disputa",
        "peso_oportunidad",
        "peso_electoral",
        "peso_necesidad",
        "peso_atencion",
        "reparto_combinaciones",
        "creado_por",
    ]
    ordering = ["-id"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

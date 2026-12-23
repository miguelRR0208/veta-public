"""Panel electoral (E3, commit 9): partidos (nombre y ámbito, que se siembran por sigla) y candidaturas
(quién encabezó cada opción; se importan desde CSV y se corrigen aquí). Cada cambio queda en la bitácora.

Las sumas, casillas y votos no se editan en el panel: vienen de la autoridad y se corrigen recargando.
"""

from typing import Any

from django import forms
from django.contrib import admin
from django.http import HttpRequest

from veta.plataforma.aplicacion.operacion import registrar_en_bitacora

from ..orm.electoral import Candidatura, Partido

# Los valores de la restricción `partido_ambito_valido`. Vacío = por confirmar: se guarda como nulo y no
# como «», que la base rechaza (pasaba al ligar el actor desde la lista).
AMBITOS_PARTIDO = [("", "Por confirmar"), ("nacional", "Nacional"), ("local", "Local")]


def _usuario(request: HttpRequest) -> int | None:
    usuario = getattr(request, "user", None)
    return int(usuario.pk) if usuario is not None and usuario.pk is not None else None


@admin.register(Partido)
class PartidoAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ["clave", "nombre", "ambito", "actor"]
    list_editable = ["nombre", "ambito", "actor"]
    autocomplete_fields = ["actor"]
    search_fields = ["clave", "nombre"]
    readonly_fields = ["clave"]
    ordering = ["clave"]

    def formfield_for_dbfield(self, db_field: Any, request: HttpRequest, **kwargs: Any) -> Any:
        if db_field.name == "ambito":
            return forms.TypedChoiceField(
                choices=AMBITOS_PARTIDO, required=False, empty_value=None, label="Ámbito"
            )
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False  # se siembran desde las boletas

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def save_model(self, request: HttpRequest, obj: Partido, form: Any, change: bool) -> None:
        super().save_model(request, obj, form, change)
        registrar_en_bitacora(
            "cambio", objeto_tipo="oro.partido", objeto_id=obj.pk, usuario_id=_usuario(request)
        )


@admin.register(Candidatura)
class CandidaturaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = [
        "nombre_candidatura",
        "eleccion",
        "demarcacion_nivel",
        "demarcacion_clave",
        "partidos",
        "opcion_columna",
        "actor",
        "fuente",
    ]
    list_filter = ["eleccion", "demarcacion_nivel", "fuente"]
    search_fields = ["nombre_candidatura", "demarcacion_clave"]
    autocomplete_fields = ["actor"]
    readonly_fields = ["fuente"]

    def save_model(self, request: HttpRequest, obj: Candidatura, form: Any, change: bool) -> None:
        if not change:
            obj.fuente = "panel"
        super().save_model(request, obj, form, change)
        registrar_en_bitacora(
            "cambio" if change else "alta",
            objeto_tipo="oro.candidatura",
            objeto_id=obj.pk,
            usuario_id=_usuario(request),
        )

    def delete_model(self, request: HttpRequest, obj: Candidatura) -> None:
        registrar_en_bitacora(
            "baja", objeto_tipo="oro.candidatura", objeto_id=obj.pk, usuario_id=_usuario(request)
        )
        super().delete_model(request, obj)

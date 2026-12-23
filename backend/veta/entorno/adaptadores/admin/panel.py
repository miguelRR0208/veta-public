"""Panel del operador para el discurso (E2): solo consulta.

Los hechos del discurso entran por el paquete (M-08) y no se corrigen a mano: un error se arregla en el
origen y se importa una versión nueva, que deja el valor anterior en «cambios del discurso». La captura y la
revisión dentro de VETA llegan en E10. Nada aquí guarda comentarios ni perfiles de personas (R5).
"""

from typing import Any

from django.contrib import admin
from django.db.models import Model
from django.http import HttpRequest

from ..orm.conversacion import Sector
from ..orm.discurso import (
    Blanco,
    CifraCitada,
    DiscursoCambio,
    Documento,
    Encuesta,
    EncuestaResultado,
    TemaDiscurso,
)


class SoloConsulta(admin.ModelAdmin):  # type: ignore[type-arg]
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


def _registrar(
    modelo: type[Model],
    columnas: tuple[str, ...],
    filtros: tuple[str, ...] = (),
    busqueda: tuple[str, ...] = (),
) -> None:
    clase = type(
        f"{modelo.__name__}Admin",
        (SoloConsulta,),
        {
            "list_display": columnas,
            "list_filter": filtros,
            "search_fields": busqueda,
            "list_select_related": True,
            "readonly_fields": [f.name for f in modelo._meta.fields],
        },
    )
    admin.site.register(modelo, clase)


# Medio: editable en panel_recoleccion (E10, sesión 3).
# Trayectoria: panel_registros; Afirmacion: panel_validacion (sesión 5).
_registrar(
    Documento,
    ("doc_id", "fecha", "medio", "tipo", "titulo"),
    ("tipo", "formato", "vigente"),
    ("doc_id", "titulo"),
)
# Propuesta: panel_propuestas (E9, sesión 2).
_registrar(
    CifraCitada,
    ("cifra_id", "indicador_texto", "valor", "valor_maximo", "unidad", "estado"),
    ("estado", "vigente"),
    ("cifra_id", "indicador_texto"),
)
_registrar(
    Encuesta,
    ("encuesta_id", "casa", "levantamiento_fin", "registrada_ante", "metodologia_publica"),
    ("registrada_ante", "vigente"),
    ("encuesta_id", "casa"),
)
_registrar(
    EncuestaResultado,
    ("resultado_id", "encuesta", "escenario", "actor", "metrica", "valor"),
    ("metrica", "vigente"),
    ("resultado_id",),
)
_registrar(TemaDiscurso, ("clave", "descripcion", "ambito"), ("vigente",), ("clave",))
_registrar(Blanco, ("clave", "tipo", "actor"), ("tipo", "vigente"), ("clave",))
_registrar(DiscursoCambio, ("tabla", "clave", "version", "creado_en"), ("tabla",), ("clave",))


@admin.register(Sector)
class SectorAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Sectores a los que se dirige el discurso (E9, RF-M3-10): catálogo cerrado y editable. Grupos de
    población o de actividad, nunca personas (R4). Se retiran con «vigente», no se borran."""

    list_display = ("clave", "nombre", "descripcion", "vigente")
    list_filter = ("vigente",)
    search_fields = ("clave", "nombre")
    fields = ("clave", "nombre", "descripcion", "vigente")

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

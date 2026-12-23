"""Panel de la trayectoria y los registros legislativos (IC-11, E10 sesión 5).

La trayectoria sigue siendo de solo consulta (los hechos no se corrigen a mano); se agregan «Inventariar
SITL» (por registro de la semilla, en segundo plano) y la acción «Traer el texto de la Gaceta» para las piezas
que el operador elige (en el prototipo, la columna `relevante` de `t1`).
"""

from typing import Any

from django.contrib import admin, messages
from django.db.models import Exists, OuterRef, QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import URLPattern, path, reverse

from veta.entorno.adaptadores import semillas
from veta.entorno.dominio.sitl import TIPOS_CON_TEXTO

from ..orm.discurso import Trayectoria
from ..orm.recoleccion import DocumentoCrudo
from ..tareas import registros as tareas
from . import panel_consistencia
from .panel import SoloConsulta

MAX_GACETA = 20  # piezas por acción: las descargas son pocas y espaciadas


@admin.register(Trayectoria)
class TrayectoriaAdmin(SoloConsulta):
    list_display = ("registro_id", "actor", "fecha", "tipo", "autoria", "origen", "texto")
    list_filter = ("tipo", "autoria", "actor", "vigente")
    search_fields = ("registro_id", "descripcion")
    list_select_related = ("actor", "tipo", "autoria", "primera_version__conjunto")
    change_list_template = "admin/entorno/trayectoria/change_list.html"
    actions = ["traer_gaceta", "poner_fuente"]

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> list[str]:
        return [f.name for f in Trayectoria._meta.fields]

    def get_queryset(self, request: HttpRequest) -> QuerySet[Trayectoria]:
        return (
            super()
            .get_queryset(request)
            .annotate(con_texto=Exists(DocumentoCrudo.objects.filter(doc_id=OuterRef("registro_id"))))
        )

    @admin.display(description="origen")
    def origen(self, obj: Trayectoria) -> str:
        conjunto = obj.primera_version.conjunto.nombre  # type: ignore[attr-defined]
        return {
            "Registros legislativos": "VETA (SITL)",
            "Captura de trayectoria": "VETA (a mano)",
        }.get(conjunto, "Paquete")

    @admin.display(description="texto en VETA", boolean=True)
    def texto(self, obj: Trayectoria) -> bool:
        return bool(getattr(obj, "con_texto", False))

    @admin.action(description="Traer el texto de la Gaceta (iniciativas y puntos de acuerdo)")
    def traer_gaceta(self, request: HttpRequest, queryset: QuerySet[Trayectoria]) -> None:
        elegidas = list(queryset.filter(tipo_id__in=TIPOS_CON_TEXTO).values_list("registro_id", flat=True))
        if len(elegidas) > MAX_GACETA:
            self.message_user(request, f"Elige a lo más {MAX_GACETA} piezas por vez.", messages.WARNING)
            return
        for registro_id in elegidas:
            tareas.encolar_gaceta(registro_id, request.user.pk)
        omitidas = queryset.count() - len(elegidas)
        texto = f"{len(elegidas)} piezas en la cola; entran al siguiente lote de trayectoria al terminar."
        if omitidas:
            texto += f" {omitidas} no son iniciativas ni puntos de acuerdo y se omiten."
        self.message_user(request, texto, messages.SUCCESS if elegidas else messages.WARNING)

    @admin.action(description="Poner la fuente oficial a una pista (elige una)")
    def poner_fuente(self, request: HttpRequest, queryset: QuerySet[Trayectoria]) -> HttpResponse | None:
        if queryset.count() != 1:
            self.message_user(request, "Elige un solo registro.", messages.WARNING)
            return None
        registro_id = queryset.values_list("registro_id", flat=True)[0]
        return HttpResponseRedirect(reverse("admin:entorno_trayectoria_fuente", args=[registro_id]))

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        return super().changelist_view(
            request,
            {
                **(extra_context or {}),
                "inventariar": reverse("admin:entorno_trayectoria_inventariar"),
                "registrar": reverse("admin:entorno_trayectoria_registrar"),
            },
        )

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "inventariar/",
                self.admin_site.admin_view(self.inventariar),
                name="entorno_trayectoria_inventariar",
            ),
            path(
                "registrar/",
                self.admin_site.admin_view(lambda r: panel_consistencia.vista_registrar(self, r)),
                name="entorno_trayectoria_registrar",
            ),
            path(
                "fuente/<str:registro_id>/",
                self.admin_site.admin_view(
                    lambda r, registro_id: panel_consistencia.vista_fuente(self, r, registro_id)
                ),
                name="entorno_trayectoria_fuente",
            ),
        ]
        return propias + super().get_urls()

    def inventariar(self, request: HttpRequest) -> HttpResponse:
        registros = semillas.registros_legislativos()
        if request.method == "POST":
            clave = request.POST.get("registro", "")
            if clave in registros:
                tareas.encolar_inventario(clave, request.user.pk)
                messages.success(request, f"El inventario de {clave} quedó en la cola.")
            else:
                messages.error(request, "Ese registro no está en la semilla.")
            return HttpResponseRedirect(reverse("admin:entorno_trayectoria_changelist"))
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Inventariar SITL",
            "registros": list(registros.values()),
        }
        return render(request, "admin/entorno/trayectoria/inventariar.html", contexto)

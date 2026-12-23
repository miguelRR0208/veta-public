"""Panel del operador para los hallazgos (E2).

Los hallazgos son privados de la campaña (RT-05): el panel muestra los de la campaña activa de quien
consulta. Solo se consultan: la revisión (revisar, descartar, corregir) llega con el motor de hallazgos en E5.
Cada hallazgo lista su evidencia, que se abre en el visor de la aplicación.

Los hallazgos del paquete entran solos, en borrador, a las campañas que activaron esa opción cuando el
operador sube el paquete (ver `adaptadores/tareas/automatica.py`). El botón «Importar…» sirve para repetirlo
o para una campaña que no lo tenía activado; no duplica nada ni pisa lo que ya se haya revisado.
"""

from typing import Any

from django.contrib import admin, messages
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.urls import URLPattern, path, reverse
from django.utils.html import format_html_join
from django.views.decorators.http import require_POST

from veta.hallazgos.aplicacion.importar_hallazgos import DiscursoSinImportar
from veta.ingesta.aplicacion import linaje

from ..orm.hallazgo import Hallazgo, HallazgoEvidencia
from ..tareas.importacion import importar, version_del_paquete
from ..tareas.linaje_y_retiro import DESTINO_HALLAZGO


class SoloConsulta(admin.TabularInline):  # type: ignore[type-arg]
    extra = 0
    can_delete = False

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


class EvidenciaEnLinea(SoloConsulta):
    model = HallazgoEvidencia
    fields = ["tipo_evidencia", "clave", "referencia_id"]
    readonly_fields = ["tipo_evidencia", "clave", "referencia_id"]


@admin.register(Hallazgo)
class HallazgoAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ["hallazgo_id", "fecha", "tipo", "confianza", "caducidad", "estado", "origen"]
    list_filter = ["estado", "tipo", "confianza", "origen"]
    search_fields = ["hallazgo_id", "oracion"]
    list_select_related = True
    inlines = [EvidenciaEnLinea]
    readonly_fields = [*(f.name for f in Hallazgo._meta.fields), "versiones_de_origen"]
    change_list_template = "admin/hallazgos/hallazgo/lista.html"

    @admin.display(description="Versiones de origen (linaje)")
    def versiones_de_origen(self, obj: Hallazgo) -> str:
        """UI-11 (E6): enlace a la ficha de las versiones de bronce de su evidencia."""
        ids = linaje.versiones_de(DESTINO_HALLAZGO, int(obj.pk))
        filas = ((reverse("admin:ingesta_version_change", args=[i]), i) for i in ids)
        return format_html_join(", ", '<a href="{}">versión {}</a>', filas) or "—"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "importar/",
                self.admin_site.admin_view(require_POST(self.importar)),
                name="hallazgos_hallazgo_importar",
            )
        ]
        return propias + super().get_urls()

    def importar(self, request: HttpRequest) -> HttpResponse:
        """Importa los hallazgos de la última versión procesada del paquete a la campaña activa."""
        destino = HttpResponseRedirect(reverse("admin:hallazgos_hallazgo_changelist"))
        activas: list[int] = getattr(request, "campanas_contexto", [])
        if not activas:
            self.message_user(request, "Elige primero una campaña activa.", level=messages.ERROR)
            return destino
        version = version_del_paquete()
        if version is None:
            self.message_user(
                request, "Todavía no hay ningún paquete de discurso procesado.", level=messages.ERROR
            )
            return destino
        try:
            r = importar(activas[0], version, usuario_id=request.user.pk)
        except DiscursoSinImportar as error:
            self.message_user(request, str(error), level=messages.ERROR)
            return destino
        nivel = messages.SUCCESS if r.estado == "completa" else messages.WARNING
        self.message_user(
            request,
            f"Versión {version}: {r.estado}. Leídos {r.filas_leidas}, creados {r.creados}, "
            f"ya existentes {r.ya_existentes}, detenidos {r.detenidos}.",
            level=nivel,
        )
        for p in r.problemas:
            if p.accion == "detener":
                self.message_user(request, f"Fila {p.fila}: {p.detalle}", level=messages.WARNING)
        return destino

"""Respaldos en el panel (E6, sesión 4; decisión del 6 nov): lista de solo consulta y «Respaldar ahora».

La lista muestra tipo, clase, fecha, tamaño, huella y el resultado de la última prueba de restauración con los
conteos por esquema. Nadie edita ni borra un registro: la rotación la hace la tarea. «Respaldar ahora» encola
un respaldo manual de la base y del volumen `bronce` (por ejemplo, antes de actualizar la base real).
La consulta completa con filtros es UI-13 (E12).
"""

from typing import Any

from django.contrib import admin, messages
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed, HttpResponseRedirect
from django.urls import URLPattern, path, reverse
from django.utils.html import format_html_join
from django_q.tasks import async_task

from veta.plataforma.dominio.respaldos import por_esquema

from ..orm.operacion import Respaldo

FUNCION_AHORA = "veta.plataforma.adaptadores.tareas.respaldos.respaldar_ahora"


def _tamano(n: int) -> str:
    valor = float(n)
    for unidad in ("B", "KB", "MB"):
        if valor < 1024:
            return f"{valor:,.0f} B" if unidad == "B" else f"{valor:,.1f} {unidad}"
        valor /= 1024
    return f"{valor:,.1f} GB"


@admin.register(Respaldo)
class RespaldoAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ["momento", "tipo", "clase", "tamano", "huella", "prueba", "en_disco"]
    list_filter = ["tipo", "clase", "restauracion_correcta"]
    date_hierarchy = "momento"
    change_list_template = "admin/plataforma/respaldo/lista.html"
    readonly_fields = (
        "momento",
        "tipo",
        "clase",
        "ruta",
        "sha256",
        "tamano",
        "conteos_por_esquema",
        "restauracion_probada_en",
        "restauracion_correcta",
        "resultado_prueba",
        "eliminado_en",
        "creado_por",
    )
    fields = readonly_fields

    @admin.display(description="tamaño")
    def tamano(self, obj: Respaldo) -> str:
        return _tamano(obj.bytes)

    @admin.display(description="huella (SHA-256)")
    def huella(self, obj: Respaldo) -> str:
        return f"{obj.sha256[:12]}…"

    @admin.display(description="prueba de restauración")
    def prueba(self, obj: Respaldo) -> str:
        if obj.restauracion_probada_en is None:
            return "sin probar"
        estado = "correcta" if obj.restauracion_correcta else "no cuadra"
        return f"{estado} ({obj.restauracion_probada_en:%Y-%m-%d %H:%M})"

    @admin.display(description="en disco", boolean=True)
    def en_disco(self, obj: Respaldo) -> bool:
        return obj.eliminado_en is None

    @admin.display(description="conteos al respaldar (por esquema)")
    def conteos_por_esquema(self, obj: Respaldo) -> str:
        conteos = {str(k): int(v) for k, v in (obj.conteos or {}).items()}
        filas = conteos.items() if obj.tipo == "bronce" else por_esquema(conteos).items()
        return format_html_join("", "<div>{}: {}</div>", ((k, f"{v:,}") for k, v in filas)) or "—"

    @admin.display(description="resultado de la prueba")
    def resultado_prueba(self, obj: Respaldo) -> str:
        detalle = obj.restauracion_detalle or {}
        if "error" in detalle:
            return str(detalle["error"])
        filas = [(k, f"{int(v):,}") for k, v in (detalle.get("por_esquema") or {}).items()]
        filas += [("diferencia", d) for d in detalle.get("diferencias") or []]
        return format_html_join("", "<div>{}: {}</div>", filas) or "—"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "ahora/", self.admin_site.admin_view(self.respaldar_ahora), name="plataforma_respaldo_ahora"
            ),
        ]
        return propias + super().get_urls()

    def respaldar_ahora(self, request: HttpRequest) -> HttpResponse:
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_view_permission(request):
            return HttpResponseRedirect(reverse("admin:index"))
        async_task(FUNCION_AHORA, request.user.pk, task_name="respaldar_ahora")
        self.message_user(
            request,
            "Respaldo encolado (base y bronce). Aparece en esta lista al terminar; si falla, deja un aviso.",
            level=messages.SUCCESS,
        )
        return HttpResponseRedirect(reverse("admin:plataforma_respaldo_changelist"))

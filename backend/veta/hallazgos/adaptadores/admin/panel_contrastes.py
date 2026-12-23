"""Página «Posibles contrastes» del panel (E9, sesión 3; decisión del 11 nov: va en el panel).

Arriba, los pares pendientes de la campaña activa: por tema y rival, lo que propone cada lado (texto,
concreción y fecha), un campo para la oración y los botones «Confirmar contraste» y «Descartar». Abajo, lo ya
decidido (filtrable por rival y decisión). Confirmar crea un hallazgo `contraste` en borrador (se revisa en la
bandeja de hallazgos, R7). Si la IA estuviera encendida, su sugerencia se muestra marcada.
"""

from typing import Any

from django.contrib import admin, messages
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.urls import URLPattern, path, reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from veta.hallazgos.aplicacion import contrastes as casos
from veta.hallazgos.dominio.contrastes import ORACION_MAXIMA

from ..orm.hallazgo import ContrasteRevision


def _campana(request: HttpRequest) -> int | None:
    contexto = getattr(request, "campanas_contexto", [])
    return int(contexto[0]) if contexto else None


@admin.register(ContrasteRevision)
class ContrasteRevisionAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    change_list_template = "admin/hallazgos/contrasterevision/change_list.html"
    list_display = ("creado_en", "tema", "candidato", "rival", "decision", "hallazgo")
    list_filter = ("decision", "rival")
    list_select_related = ("tema", "candidato", "rival", "hallazgo")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "decidir/",
                self.admin_site.admin_view(require_POST(self.decidir)),
                name="hallazgos_contrasterevision_decidir",
            )
        ]
        return propias + super().get_urls()

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        campana = _campana(request)
        pendientes = casos.pendientes(campana, usuario_id=request.user.pk) if campana is not None else []
        rival = request.GET.get("rival__id__exact")
        if rival:
            pendientes = [p for p in pendientes if str(p.posible.rival_id) == rival]
        extra = {
            **(extra_context or {}),
            "pendientes": pendientes,
            "sin_campana": campana is None,
            "decidir": reverse("admin:hallazgos_contrasterevision_decidir"),
            "oracion_maxima": ORACION_MAXIMA,
        }
        return super().changelist_view(request, extra)

    def decidir(self, request: HttpRequest) -> HttpResponse:
        volver = HttpResponseRedirect(reverse("admin:hallazgos_contrasterevision_changelist"))
        campana = _campana(request)
        if campana is None:
            messages.error(request, "Elige una campaña activa: los contrastes son de cada campaña.")
            return volver
        try:
            tema, rival = int(request.POST["tema"]), int(request.POST["rival"])
            huella = request.POST["huella"]
        except (KeyError, ValueError):
            messages.error(request, "Faltan datos del par: recarga la página.")
            return volver
        try:
            if request.POST.get("accion") == "descartar":
                casos.descartar(campana, tema, rival, huella, usuario_id=request.user.pk)
                messages.success(
                    request, "Descartado: no vuelve mientras lo que propone cada lado siga igual."
                )
            else:
                hallazgo_id = casos.confirmar(
                    campana, tema, rival, huella, request.POST.get("oracion", ""),
                    usuario_id=request.user.pk, hoy=timezone.localdate(),
                )  # fmt: skip
                messages.success(
                    request, f"Nació {hallazgo_id} en borrador: revísalo en la bandeja de hallazgos."
                )
        except (casos.ContrasteInvalido, casos.NoPendiente) as e:
            messages.error(request, str(e))
        return volver

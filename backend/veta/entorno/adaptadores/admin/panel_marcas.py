"""Panel de las marcas de revisión (E9, sesión 2; RF-M3-05).

- En afirmaciones: «Marcar posible desinformación» (elige una) pide el motivo y una nota sin datos de
  personas.
- «Marcas de revisión»: lista de la campaña activa con «Descartar tras revisar» y «Volver a marcada».

Marcar no responde ni interactúa con nada: deja el caso para revisión humana (R6, R7).
"""

from typing import Any

from django import forms
from django.apps import apps
from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse

from veta.entorno.aplicacion import marcas as casos
from veta.entorno.dominio.marcas import AVISO_NOTA, NOTA_MAXIMA, EntradaMarca

from ..orm.conversacion import MarcaRevision
from ..orm.repositorio_marcas import RepositorioMarcasOrm
from .panel import SoloConsulta

DESINFORMACION = "posible_desinformacion"


def campana_activa(request: HttpRequest) -> int | None:
    contexto = getattr(request, "campanas_contexto", [])
    return int(contexto[0]) if contexto else None


class FormularioMarca(forms.Form):
    motivo = forms.ChoiceField(label="Motivo")
    nota = forms.CharField(
        label="Nota (por qué; sin nombres ni datos de personas)",
        widget=forms.Textarea(attrs={"rows": 3}),
        max_length=NOTA_MAXIMA,
        required=False,
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        motivos = apps.get_model("plataforma", "DomMotivoMarcaRevision").objects.filter(activo=True)
        motivo = self.fields["motivo"]
        if isinstance(motivo, forms.ChoiceField):
            motivo.choices = list(motivos.values_list("clave", "nombre"))


def vista_marcar(admin_: Any, request: HttpRequest, afirmacion_id: str) -> HttpResponse:
    volver = HttpResponseRedirect(reverse("admin:entorno_afirmacion_changelist"))
    campana = campana_activa(request)
    if campana is None:
        messages.error(request, "Elige una campaña activa: las marcas son de cada campaña.")
        return volver
    formulario = FormularioMarca(request.POST or None)
    if request.method == "POST" and formulario.is_valid():
        entrada = EntradaMarca(
            DESINFORMACION, formulario.cleaned_data["motivo"], "afirmacion", afirmacion_id,
            formulario.cleaned_data["nota"],
        )  # fmt: skip
        try:
            casos.marcar(RepositorioMarcasOrm(), campana, entrada, usuario_id=request.user.pk)
        except (casos.MarcaInvalida, casos.MarcaRepetida, casos.NoEncontrada) as e:
            formulario.add_error(None, str(e))
        else:
            messages.success(request, f"Se marcó {afirmacion_id} para revisión.")
            return volver
    contexto = {
        **admin_.admin_site.each_context(request),
        "opts": admin_.model._meta,
        "title": f"Marcar posible desinformación: {afirmacion_id}",
        "formulario": formulario,
        "ayuda": AVISO_NOTA,
    }
    return render(request, "admin/entorno/trayectoria/formulario.html", contexto)


@admin.register(MarcaRevision)
class MarcaRevisionAdmin(SoloConsulta):
    list_display = ("creado_en", "tipo", "motivo", "objeto_tipo", "objeto_clave", "estado", "nota")
    list_filter = ("tipo", "estado", "objeto_tipo")
    search_fields = ("objeto_clave",)
    actions = ["descartar", "volver_a_marcada"]

    def get_queryset(self, request: HttpRequest) -> QuerySet[MarcaRevision]:
        campana = campana_activa(request)
        return super().get_queryset(request).filter(campana_id=campana if campana is not None else -1)

    def _cambiar(self, request: HttpRequest, queryset: QuerySet[MarcaRevision], estado: str) -> None:
        campana = campana_activa(request)
        if campana is None:
            self.message_user(request, "Elige una campaña activa.", messages.WARNING)
            return
        for pk in queryset.values_list("pk", flat=True):
            casos.cambiar_estado(RepositorioMarcasOrm(), campana, pk, estado, usuario_id=request.user.pk)
        self.message_user(request, f"{queryset.count()} marcas: {estado}.")

    @admin.action(description="Descartar tras revisar")
    def descartar(self, request: HttpRequest, queryset: QuerySet[MarcaRevision]) -> None:
        self._cambiar(request, queryset, "descartada")

    @admin.action(description="Volver a marcada")
    def volver_a_marcada(self, request: HttpRequest, queryset: QuerySet[MarcaRevision]) -> None:
        self._cambiar(request, queryset, "marcada")

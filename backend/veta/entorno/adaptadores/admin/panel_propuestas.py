"""Página «Propuestas» del panel (E9, sesión 2; RF-M3-12; decisión del 11 nov).

Lista las propuestas (del paquete y nacidas en VETA) y «Consolidar afirmaciones»: elige afirmaciones de tipo
propuesta o compromiso del mismo actor que aún no están en una propuesta, escribe la descripción corta, el
tema y la concreción, y confirma que es una propuesta de gobierno. Si el tema es electoral o no tiene ámbito,
se avisa y hay que confirmarlo. `/captura` no cambia. Mientras no se consolidan, las reglas las cuentan «por
consolidar».
"""

from typing import Any

from django import forms
from django.apps import apps
from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import URLPattern, path, reverse
from django.utils import timezone

from veta.entorno.aplicacion import consolidar_propuestas as casos
from veta.entorno.dominio.consolidar import DESCRIPCION_MAXIMA, EntradaPropuesta, avisos_de_tema

from ..orm.discurso import Propuesta, TemaDiscurso
from ..orm.repositorio_consolidar import RepositorioConsolidarOrm
from .panel import SoloConsulta


class FormularioPropuesta(forms.Form):
    descripcion = forms.CharField(label="Descripción corta", max_length=DESCRIPCION_MAXIMA)
    tema = forms.ChoiceField(label="Tema")
    concrecion = forms.ChoiceField(label="Concreción")
    es_de_gobierno = forms.BooleanField(
        label="Es una propuesta de gobierno (no estrategia electoral)", required=False
    )
    confirmo_tema = forms.BooleanField(
        label="Confirmo el tema aunque sea electoral o sin ámbito", required=False
    )
    notas = forms.CharField(label="Notas", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        concreciones = apps.get_model("plataforma", "DomConcrecion").objects.filter(activo=True)
        temas = TemaDiscurso.objects.filter(vigente=True).order_by("descripcion")
        for nombre, valores in (
            ("tema", list(temas.values_list("clave", "descripcion"))),
            ("concrecion", list(concreciones.values_list("clave", "nombre"))),
        ):
            campo = self.fields[nombre]
            if isinstance(campo, forms.ChoiceField):
                campo.choices = valores


def vista_consolidar(admin_: Any, request: HttpRequest) -> HttpResponse:
    repo = RepositorioConsolidarOrm()
    actor = request.GET.get("actor") or None
    formulario = FormularioPropuesta(request.POST or None)
    elegidas = request.POST.getlist("afirmacion") if request.method == "POST" else []
    avisos: list[str] = []
    if request.method == "POST" and formulario.is_valid():
        d = formulario.cleaned_data
        avisos = avisos_de_tema(d["tema"], repo.temas())
        if avisos and not d["confirmo_tema"]:
            formulario.add_error("confirmo_tema", avisos[0])
        else:
            entrada = EntradaPropuesta(
                tuple(elegidas), d["descripcion"], d["tema"], d["concrecion"], d["es_de_gobierno"], d["notas"]
            )
            try:
                propuesta_id = casos.consolidar(
                    repo, entrada, usuario_id=request.user.pk, obtenido_por=f"usuario:{request.user.pk}",
                    hoy=timezone.localdate(),
                )  # fmt: skip
            except casos.ConsolidacionInvalida as e:
                for error in e.errores:
                    formulario.add_error(None, error)
            else:
                messages.success(request, f"Se consolidó {propuesta_id}.")
                return HttpResponseRedirect(reverse("admin:entorno_propuesta_changelist"))
    contexto = {
        **admin_.admin_site.each_context(request),
        "opts": admin_.model._meta,
        "title": "Consolidar afirmaciones en una propuesta",
        "formulario": formulario,
        "pendientes": repo.por_consolidar(actor),
        "elegidas": set(elegidas),
        "actor": actor or "",
    }
    return render(request, "admin/entorno/propuesta/consolidar.html", contexto)


@admin.register(Propuesta)
class PropuestaAdmin(SoloConsulta):
    change_list_template = "admin/entorno/propuesta/change_list.html"
    list_display = ("propuesta_id", "actor", "tema", "concrecion", "descripcion_corta", "origen", "vigente")
    list_filter = ("concrecion", "vigente", "actor")
    search_fields = ("propuesta_id", "descripcion_corta")
    list_select_related = ("actor", "tema", "concrecion", "primera_version__conjunto")
    actions = ["retirar"]

    @admin.display(description="origen")
    def origen(self, obj: Propuesta) -> str:
        conjunto = obj.primera_version.conjunto.nombre  # type: ignore[attr-defined]
        return "VETA (consolidada)" if conjunto == casos.CONJUNTO else "Paquete"

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "consolidar/",
                self.admin_site.admin_view(lambda r: vista_consolidar(self, r)),
                name="entorno_propuesta_consolidar",
            )
        ]
        return propias + super().get_urls()

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        extra = {**(extra_context or {}), "consolidar": reverse("admin:entorno_propuesta_consolidar")}
        return super().changelist_view(request, extra)

    @admin.action(description="Retirar (solo las consolidadas en VETA)")
    def retirar(self, request: HttpRequest, queryset: QuerySet[Propuesta]) -> None:
        retiradas, de_paquete = 0, []
        for propuesta_id in queryset.values_list("propuesta_id", flat=True):
            try:
                casos.retirar(RepositorioConsolidarOrm(), propuesta_id, usuario_id=request.user.pk)
                retiradas += 1
            except casos.NoPermitido:
                de_paquete.append(propuesta_id)
        self.message_user(request, f"{retiradas} propuestas retiradas.")
        if de_paquete:
            self.message_user(
                request, f"No se retiran las del paquete: {', '.join(de_paquete)}.", messages.WARNING
            )

"""Panel del operador para las giras (E2; E11).

Los eventos del paquete no se corrigen a mano: se corrigen en su origen. Desde E11 el operador registra aquí
visitas nuevas («Registrar visita», decisión del 12 nov), cada una con un documento público vigente que la
respalde (G1 a G4) y con actores del catálogo como quien encabeza y acompañantes (R4, R5): nada de asistentes
ni texto libre sobre personas. Solo las visitas registradas en VETA se pueden retirar.
"""

from typing import Any

from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import URLPattern, path, reverse
from django.utils import timezone

from veta.gira.aplicacion import indicadores_demanda as demanda_casos
from veta.gira.aplicacion import registrar_visita as casos
from veta.gira.dominio.demanda import SENTIDOS
from veta.gira.dominio.visitas import ORIGEN_VETA
from veta.plataforma.aplicacion import catalogo_actores, operacion

from ..orm.demanda import IndicadorDemanda
from ..orm.eventos import Evento, EventoCambio
from ..orm.repositorio_demanda import RepositorioIndicadoresDemandaOrm
from ..orm.repositorio_visitas import RepositorioVisitasOrm


class SoloConsulta(admin.ModelAdmin):  # type: ignore[type-arg]
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


class FormularioVisita(forms.Form):
    actor = forms.TypedChoiceField(label="Quién encabeza", coerce=int)
    acompanantes = forms.TypedMultipleChoiceField(
        label="Acompañantes (solo actores del catálogo)", coerce=int, required=False
    )
    cvegeo = forms.ChoiceField(label="Municipio")
    localidad = forms.CharField(label="Localidad", max_length=120, required=False)
    fecha = forms.DateField(label="Fecha (AAAA-MM-DD)")
    fecha_es_publicacion = forms.BooleanField(
        label="La fecha es la de la nota (no se conoce la del evento)", required=False
    )
    tipo = forms.ChoiceField(label="Tipo de evento")
    doc_id = forms.CharField(label="Documento público que la respalda (doc_id)", max_length=80)

    def __init__(self, *args: Any, municipios: list[tuple[str, str]], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        actores = sorted(
            ((a.id, f"{a.nombre} ({a.clave})") for a in catalogo_actores.catalogo().values() if a.activo),
            key=lambda x: x[1],
        )
        tipos = apps.get_model("plataforma", "DomTipoEvento").objects.filter(activo=True)
        opciones: dict[str, list[tuple[Any, str]]] = {
            "actor": list(actores),
            "acompanantes": list(actores),
            "cvegeo": [(c, f"{n} ({c})") for c, n in municipios],
            "tipo": list(tipos.values_list("clave", "nombre")),
        }
        for nombre, valores in opciones.items():
            campo = self.fields[nombre]
            if isinstance(campo, forms.ChoiceField):
                campo.choices = valores


def vista_registrar(admin_: Any, request: HttpRequest) -> HttpResponse:
    repo = RepositorioVisitasOrm()
    formulario = FormularioVisita(
        request.POST or None, municipios=repo.municipios(list(settings.VETA_ENTIDADES))
    )
    if request.method == "POST" and formulario.is_valid():
        d = formulario.cleaned_data
        try:
            visita = casos.VisitaNueva(
                actor_id=d["actor"],
                doc_id=d["doc_id"].strip(),
                cvegeo=d["cvegeo"],
                fecha=d["fecha"],
                fecha_es_publicacion=d["fecha_es_publicacion"],
                tipo=d["tipo"],
                localidad=d["localidad"].strip(),
                acompanantes=tuple(d["acompanantes"]),
            )
            evento_id = casos.registrar(
                repo, visita, usuario_id=request.user.pk, obtenido_por=f"usuario:{request.user.pk}",
                hoy=timezone.localdate(), transaccion=transaction.atomic,
            )  # fmt: skip
        except casos.VisitaInvalida as e:
            formulario.add_error(None, str(e))
        else:
            messages.success(request, f"Se registró la visita {evento_id}.")
            return HttpResponseRedirect(reverse("admin:gira_evento_changelist"))
    contexto = {
        **admin_.admin_site.each_context(request),
        "opts": admin_.model._meta,
        "title": "Registrar visita",
        "formulario": formulario,
    }
    return render(request, "admin/gira/evento/registrar.html", contexto)


@admin.register(Evento)
class EventoAdmin(SoloConsulta):
    change_list_template = "admin/gira/evento/change_list.html"
    list_display = [
        "evento_id",
        "fecha",
        "fecha_es_publicacion",
        "actor",
        "tipo",
        "cvegeo",
        "origen_registro",
        "vigente",
    ]
    list_filter = ["tipo", "fecha_es_publicacion", "origen_registro", "vigente"]
    search_fields = ["evento_id", "cvegeo", "doc_id"]
    list_select_related = True
    readonly_fields = [f.name for f in Evento._meta.fields]
    actions = ["retirar"]

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "registrar/",
                self.admin_site.admin_view(lambda r: vista_registrar(self, r)),
                name="gira_evento_registrar",
            )
        ]
        return propias + super().get_urls()

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        extra = {**(extra_context or {}), "registrar": reverse("admin:gira_evento_registrar")}
        return super().changelist_view(request, extra)

    @admin.action(description="Retirar (solo las visitas registradas en VETA)")
    def retirar(self, request: HttpRequest, queryset: QuerySet[Evento]) -> None:
        retiradas, otras = 0, []
        for evento_id, origen in queryset.values_list("evento_id", "origen_registro_id"):
            try:
                if origen != ORIGEN_VETA:
                    raise casos.NoPermitido(evento_id)
                casos.retirar(
                    RepositorioVisitasOrm(),
                    evento_id,
                    usuario_id=request.user.pk,
                    transaccion=transaction.atomic,
                )
                retiradas += 1
            except casos.NoPermitido:
                otras.append(evento_id)
        self.message_user(request, f"{retiradas} visitas retiradas.")
        if otras:
            self.message_user(
                request,
                f"No se retiran las del paquete ni las ya retiradas: {', '.join(otras)}.",
                messages.WARNING,
            )


class FormularioIndicadorDemanda(forms.ModelForm):  # type: ignore[type-arg]
    tema = forms.ChoiceField(label="Tema de la demanda")
    indicador = forms.ChoiceField(label="Indicador oficial (con lado adverso)")

    class Meta:
        model = IndicadorDemanda
        fields = ["tema", "indicador"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        repo = RepositorioIndicadoresDemandaOrm()
        opciones = {
            "tema": [(t, t) for t in sorted(repo.temas())],
            "indicador": [(i, i) for i, s in sorted(repo.sentidos().items()) if s in SENTIDOS],
        }
        for nombre, valores in opciones.items():
            campo = self.fields[nombre]
            if isinstance(campo, forms.ChoiceField):
                campo.choices = valores

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        if datos.get("tema") and datos.get("indicador"):
            try:
                demanda_casos.validar(datos["tema"], datos["indicador"], RepositorioIndicadoresDemandaOrm())
            except demanda_casos.DemandaInvalida as e:
                raise forms.ValidationError(str(e)) from e
        return datos


@admin.register(IndicadorDemanda)
class IndicadorDemandaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """«Indicadores de la demanda» (UI-02): qué indicador se cruza con cada tema en la campaña activa. Se
    siembra con `configurar_demanda <campana>`; la coincidencia describe, no afirma causa (R11)."""

    form = FormularioIndicadorDemanda
    list_display = ["tema", "indicador", "campana"]
    list_filter = ["tema"]

    def _campana(self, request: HttpRequest) -> int | None:
        activas: list[int] = getattr(request, "campanas_contexto", [])
        return activas[0] if activas else None

    def get_queryset(self, request: HttpRequest) -> QuerySet[IndicadorDemanda]:
        return super().get_queryset(request).filter(campana_id=self._campana(request))

    def has_add_permission(self, request: HttpRequest) -> bool:
        return self._campana(request) is not None and super().has_add_permission(request)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False  # se borra y se agrega otro: así cada cambio queda en la bitácora como alta o baja

    def save_model(self, request: HttpRequest, obj: IndicadorDemanda, form: Any, change: bool) -> None:
        campana = self._campana(request)
        if campana is None:
            raise PermissionDenied("Elige primero una campaña activa")
        obj.campana_id = campana
        if request.user.pk is not None:
            obj.creado_por = int(request.user.pk)
        super().save_model(request, obj, form, change)
        operacion.registrar_en_bitacora(
            "alta", objeto_tipo=demanda_casos.TABLA, objeto_id=obj.pk, campana_id=obj.campana_id,
            usuario_id=request.user.pk, detalle={"tema": obj.tema, "indicador": obj.indicador},
        )  # fmt: skip

    def delete_model(self, request: HttpRequest, obj: IndicadorDemanda) -> None:
        detalle = {"tema": obj.tema, "indicador": obj.indicador}
        pk, campana_id = obj.pk, obj.campana_id
        super().delete_model(request, obj)
        operacion.registrar_en_bitacora(
            "baja", objeto_tipo=demanda_casos.TABLA, objeto_id=pk, campana_id=campana_id,
            usuario_id=request.user.pk, detalle=detalle,
        )  # fmt: skip

    def delete_queryset(self, request: HttpRequest, queryset: QuerySet[IndicadorDemanda]) -> None:
        for obj in queryset:
            self.delete_model(request, obj)


@admin.register(EventoCambio)
class EventoCambioAdmin(SoloConsulta):
    list_display = ["clave", "version", "creado_en"]
    search_fields = ["clave"]
    list_select_related = True
    readonly_fields = [f.name for f in EventoCambio._meta.fields]

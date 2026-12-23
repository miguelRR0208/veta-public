"""Validación de afirmaciones (UI-11, RF-G-05; E10 sesión 5).

- **Afirmaciones:** sigue siendo de solo consulta; se suman filtros para encontrar lo que pide revisión
  (origen, por clasificar, cita por debajo del umbral) y acciones para marcar el estado de verificación de las
  capturadas en VETA (las del paquete se corrigen en el origen).
- **Valores propuestos:** lista de lo que el operador escribió fuera de catálogo al capturar; cada uno se
  resuelve en su página: nuevo en el catálogo, asignado a uno existente o rechazado.
"""

from decimal import Decimal
from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import URLPattern, path, reverse
from django.utils.html import format_html

from veta.entorno.adaptadores import semillas
from veta.entorno.aplicacion import validacion
from veta.entorno.dominio.captura import TEMA_POR_CLASIFICAR

from ..orm.discurso import Afirmacion, Blanco, TemaDiscurso
from ..orm.recoleccion import ValorPropuesto
from ..orm.repositorio_validacion import RepositorioValidacionOrm
from .panel import SoloConsulta


class OrigenFiltro(admin.SimpleListFilter):
    title = "origen"
    parameter_name = "origen"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, str]]:
        return [("veta", "Capturada en VETA"), ("paquete", "Paquete del prototipo")]

    def queryset(self, request: HttpRequest, queryset: QuerySet[Any]) -> QuerySet[Any]:
        if self.value() == "veta":
            return queryset.filter(lote_captura__isnull=False)
        if self.value() == "paquete":
            return queryset.filter(lote_captura__isnull=True)
        return queryset


class RevisionFiltro(admin.SimpleListFilter):
    title = "pide revisión"
    parameter_name = "revision"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, str]]:
        return [
            ("por_clasificar", "Por clasificar (valor propuesto pendiente)"),
            ("cita_baja", "Cita por debajo del umbral"),
        ]

    def queryset(self, request: HttpRequest, queryset: QuerySet[Any]) -> QuerySet[Any]:
        if self.value() == "por_clasificar":
            return queryset.filter(
                Q(tema__clave=TEMA_POR_CLASIFICAR) | Q(valores_propuestos__estado_id="pendiente")
            ).distinct()
        if self.value() == "cita_baja":
            umbral = Decimal(str(semillas.parametros().umbral_cita))
            return queryset.filter(coincidencia_cita__lt=umbral)
        return queryset


@admin.register(Afirmacion)
class AfirmacionAdmin(SoloConsulta):
    list_display = (
        "afirmacion_id",
        "actor",
        "tema",
        "tipo",
        "forma",
        "coincidencia",
        "estado_verificacion",
        "pendientes",
        "vigente",
    )
    list_filter = (OrigenFiltro, RevisionFiltro, "estado_verificacion", "tipo", "forma", "vigente")
    search_fields = ("afirmacion_id", "texto")
    list_select_related = ("actor", "tema", "tipo", "forma", "estado_verificacion")
    actions = [
        "marcar_verificada",
        "marcar_por_verificar_audio",
        "marcar_por_verificar_fuente",
        "marcar_contradicha",
        "posturas_que_se_contradicen",
        "contrastar_con_registro",
        "marcar_posible_desinformacion",
    ]

    @admin.action(description="Posturas que se contradicen (elige dos del mismo actor): hallazgo en borrador")
    def posturas_que_se_contradicen(self, request: HttpRequest, queryset: QuerySet[Afirmacion]) -> None:
        from . import panel_consistencia

        panel_consistencia.marcar_posturas(
            self, request, list(queryset.values_list("afirmacion_id", flat=True))
        )

    @admin.action(description="Marcar posible desinformación (elige una): solo para revisión")
    def marcar_posible_desinformacion(
        self, request: HttpRequest, queryset: QuerySet[Afirmacion]
    ) -> HttpResponse | None:
        if queryset.count() != 1:
            self.message_user(request, "Elige una sola afirmación.", messages.WARNING)
            return None
        afirmacion_id = queryset.values_list("afirmacion_id", flat=True)[0]
        return HttpResponseRedirect(reverse("admin:entorno_afirmacion_marcar", args=[afirmacion_id]))

    @admin.action(description="Contrastar con el registro oficial (elige una)")
    def contrastar_con_registro(
        self, request: HttpRequest, queryset: QuerySet[Afirmacion]
    ) -> HttpResponse | None:
        if queryset.count() != 1:
            self.message_user(request, "Elige una sola afirmación.", messages.WARNING)
            return None
        afirmacion_id = queryset.values_list("afirmacion_id", flat=True)[0]
        return HttpResponseRedirect(reverse("admin:entorno_afirmacion_contrastar", args=[afirmacion_id]))

    def get_urls(self) -> list[URLPattern]:
        from . import panel_consistencia, panel_marcas

        propias = [
            path(
                "contrastar/<str:afirmacion_id>/",
                self.admin_site.admin_view(
                    lambda r, afirmacion_id: panel_consistencia.vista_contrastar(self, r, afirmacion_id)
                ),
                name="entorno_afirmacion_contrastar",
            ),
            path(
                "marcar/<str:afirmacion_id>/",
                self.admin_site.admin_view(
                    lambda r, afirmacion_id: panel_marcas.vista_marcar(self, r, afirmacion_id)
                ),
                name="entorno_afirmacion_marcar",
            ),
        ]
        return propias + super().get_urls()

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> list[str]:
        return [f.name for f in Afirmacion._meta.fields]

    def get_queryset(self, request: HttpRequest) -> QuerySet[Afirmacion]:
        return (
            super()
            .get_queryset(request)
            .annotate(
                n_pendientes=Count("valores_propuestos", filter=Q(valores_propuestos__estado_id="pendiente"))
            )
        )

    @admin.display(description="cita")
    def coincidencia(self, obj: Afirmacion) -> str:
        return "—" if obj.coincidencia_cita is None else f"{obj.coincidencia_cita:.0%}"

    @admin.display(description="valores por resolver")
    def pendientes(self, obj: Afirmacion) -> str:
        n = getattr(obj, "n_pendientes", 0)
        if not n:
            return "—"
        url = (
            reverse("admin:entorno_valorpropuesto_changelist")
            + f"?afirmacion__afirmacion_id={obj.afirmacion_id}"
        )
        return format_html('<a href="{}">{}</a>', url, n)

    def _marcar(self, request: HttpRequest, queryset: QuerySet[Afirmacion], estado: str) -> None:
        ids = list(queryset.values_list("afirmacion_id", flat=True))
        with transaction.atomic():
            cambiadas, omitidas = validacion.marcar_verificacion(
                RepositorioValidacionOrm(), ids, estado, usuario_id=request.user.pk
            )
        texto = f"{cambiadas} afirmaciones cambiaron."
        if omitidas:
            texto += f" {omitidas} no se cambian: son del paquete o ya no están vigentes."
        self.message_user(request, texto, messages.SUCCESS if cambiadas else messages.WARNING)

    @admin.action(description="Marcar verificadas (capturadas en VETA)")
    def marcar_verificada(self, request: HttpRequest, queryset: QuerySet[Afirmacion]) -> None:
        self._marcar(request, queryset, "verificado")

    @admin.action(description="Marcar por verificar contra el audio")
    def marcar_por_verificar_audio(self, request: HttpRequest, queryset: QuerySet[Afirmacion]) -> None:
        self._marcar(request, queryset, "por_verificar_audio")

    @admin.action(description="Marcar por verificar contra la fuente")
    def marcar_por_verificar_fuente(self, request: HttpRequest, queryset: QuerySet[Afirmacion]) -> None:
        self._marcar(request, queryset, "por_verificar_fuente")

    @admin.action(description="Marcar contradichas")
    def marcar_contradicha(self, request: HttpRequest, queryset: QuerySet[Afirmacion]) -> None:
        self._marcar(request, queryset, "contradicho")


class FormularioResolver(forms.Form):
    accion = forms.ChoiceField(label="Qué hacer", widget=forms.RadioSelect)
    existente = forms.ChoiceField(label="Valor del catálogo", required=False)
    clave = forms.CharField(label="Clave nueva", required=False, help_text="Vacía: se deriva del valor")
    descripcion = forms.CharField(label="Descripción", required=False)
    ambito = forms.ChoiceField(label="Ámbito (tema nuevo)", required=False)
    tipo_blanco = forms.ChoiceField(label="Tipo (blanco nuevo)", required=False)

    def __init__(self, *args: Any, valor: ValorPropuesto, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        acciones = []
        if valor.campo != "actor_mencionado":
            acciones.append((validacion.NUEVO, "Agregarlo al catálogo como nuevo"))
        acciones.append((validacion.EXISTENTE, "Asignarlo a un valor que ya existe"))
        if valor.campo != "tema":
            acciones.append((validacion.RECHAZAR, "Rechazarlo (no se liga nada)"))
        self.fields["accion"].choices = acciones  # type: ignore[attr-defined]
        if valor.campo == "tema":
            opciones = TemaDiscurso.objects.filter(vigente=True).exclude(clave=TEMA_POR_CLASIFICAR)
            catalogo = [(t.clave, f"{t.clave} — {t.descripcion}") for t in opciones]
        elif valor.campo == "blanco":
            catalogo = [(b.clave, b.clave) for b in Blanco.objects.filter(vigente=True)]
        else:
            from django.apps import apps

            actores = apps.get_model("plataforma", "Actor").objects.order_by("clave")
            catalogo = [(a.clave, f"{a.clave} — {a.nombre}") for a in actores]
        self.fields["existente"].choices = [("", "—"), *catalogo]  # type: ignore[attr-defined]
        ambitos = sorted({t for t in TemaDiscurso.objects.values_list("ambito", flat=True) if t})
        self.fields["ambito"].choices = [("", "—"), *[(a, a) for a in ambitos]]  # type: ignore[attr-defined]
        self.fields["tipo_blanco"].choices = [("", "—"), *[(t, t) for t in validacion.TIPOS_BLANCO]]  # type: ignore[attr-defined]
        if not self.is_bound:
            self.initial = {"descripcion": valor.valor}


class EstadoValorFiltro(admin.SimpleListFilter):
    title = "estado"
    parameter_name = "estado"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, str]]:
        return [
            ("pendiente", "Pendiente (por omisión)"),
            ("aceptado", "Aceptado"),
            ("rechazado", "Rechazado"),
            ("todos", "Todos"),
        ]

    def queryset(self, request: HttpRequest, queryset: QuerySet[Any]) -> QuerySet[Any]:
        valor = self.value() or "pendiente"
        return queryset if valor == "todos" else queryset.filter(estado_id=valor)


@admin.register(ValorPropuesto)
class ValorPropuestoAdmin(SoloConsulta):
    list_display = ("valor", "campo", "afirmacion_enlace", "estado", "creado_en", "resolver_enlace")
    list_filter = (EstadoValorFiltro, "campo")
    search_fields = ("valor", "afirmacion__afirmacion_id")
    list_select_related = ("afirmacion", "estado")

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> list[str]:
        return [f.name for f in ValorPropuesto._meta.fields]

    @admin.display(description="afirmación")
    def afirmacion_enlace(self, obj: ValorPropuesto) -> str:
        a = obj.afirmacion
        url = reverse("admin:entorno_afirmacion_change", args=[a.pk])
        return format_html('<a href="{}">{}</a> · {}', url, a.afirmacion_id, a.texto[:90])

    @admin.display(description="")
    def resolver_enlace(self, obj: ValorPropuesto) -> str:
        if obj.estado_id != "pendiente":  # type: ignore[attr-defined]
            return "—"
        return format_html(
            '<a class="button" href="{}">Resolver</a>', reverse("admin:entorno_valor_resolver", args=[obj.pk])
        )

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "<int:pk>/resolver/", self.admin_site.admin_view(self.resolver), name="entorno_valor_resolver"
            )
        ]
        return propias + super().get_urls()

    def resolver(self, request: HttpRequest, pk: int) -> HttpResponse:
        valor = get_object_or_404(ValorPropuesto.objects.select_related("afirmacion"), pk=pk)
        formulario = FormularioResolver(request.POST or None, valor=valor)
        if request.method == "POST" and formulario.is_valid():
            d = formulario.cleaned_data
            decision = validacion.Decision(
                d["accion"],
                clave=d["existente"] if d["accion"] == validacion.EXISTENTE else d["clave"],
                descripcion=d["descripcion"],
                ambito=d["ambito"],
                tipo_blanco=d["tipo_blanco"],
            )
            try:
                with transaction.atomic():
                    estado = validacion.resolver_valor(
                        RepositorioValidacionOrm(), pk, decision, usuario_id=request.user.pk
                    )
            except validacion.ErrorValidacion as error:
                formulario.add_error(None, str(error))
            else:
                messages.success(request, f"«{valor.valor}» quedó {estado}.")
                return HttpResponseRedirect(reverse("admin:entorno_valorpropuesto_changelist"))
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Resolver valor propuesto",
            "valor": valor,
            "formulario": formulario,
        }
        return render(request, "admin/entorno/valorpropuesto/resolver.html", contexto)

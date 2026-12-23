"""Panel de los anuncios de la Biblioteca de Anuncios de Meta capturados a mano (E9, sesión 2; ADR-028, M-06).

Decisión del 11 nov: la captura vive en el panel, como «Registrar trayectoria» de E8. «Capturar anuncio» da de
alta o recaptura (mismo id: se actualiza con una versión nueva); «Recapturar» abre el formulario con lo
guardado; «Retirar» lo deja no vigente. Sin demografía, alcance ni impresiones (R4, R5).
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

from veta.entorno.aplicacion import captura_anuncios as casos
from veta.entorno.dominio.captura_anuncios import AVISO, RESUMEN_MAXIMO, EntradaAnuncio

from ..orm.conversacion import AnuncioPolitico
from ..orm.discurso import TemaDiscurso
from ..orm.repositorio_anuncios import RepositorioAnunciosOrm
from .panel import SoloConsulta


class FormularioAnuncio(forms.Form):
    anuncio_id = forms.CharField(label="Id del anuncio en la Biblioteca", max_length=25)
    url_biblioteca = forms.URLField(
        label="Liga de la Biblioteca (https://www.facebook.com/ads/library/…)", assume_scheme="https"
    )
    actor = forms.ChoiceField(label="Actor (contendiente, partido o coalición)")
    anunciante = forms.CharField(label="Página que lo publica", max_length=200)
    pagado_por = forms.CharField(label="«Pagado por»", max_length=200, required=False)
    fecha_inicio = forms.DateField(
        label="Inicio de circulación", widget=forms.DateInput(attrs={"type": "date"})
    )
    fecha_fin = forms.DateField(
        label="Fin (vacío si sigue activo)", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    gasto_minimo = forms.DecimalField(label="Gasto mínimo publicado", required=False, min_value=0)
    gasto_maximo = forms.DecimalField(label="Gasto máximo publicado (vacío si no tiene tope)", required=False)
    moneda = forms.CharField(label="Moneda", max_length=3, initial="MXN")
    plataformas = forms.MultipleChoiceField(label="Plataformas", widget=forms.CheckboxSelectMultiple)
    tema = forms.ChoiceField(label="Tema (opcional)", required=False)
    resumen = forms.CharField(
        label="Resumen del mensaje", max_length=RESUMEN_MAXIMO, widget=forms.Textarea(attrs={"rows": 3})
    )
    capturado_en = forms.DateField(
        label="Día en que se consultó la Biblioteca", widget=forms.DateInput(attrs={"type": "date"})
    )
    notas = forms.CharField(label="Notas", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        actores = apps.get_model("plataforma", "Actor").objects.filter(activo=True).order_by("nombre")
        plataformas = apps.get_model("plataforma", "DomPlataformaAnuncio").objects.filter(activo=True)
        temas = TemaDiscurso.objects.filter(vigente=True).order_by("descripcion")
        opciones = {
            "actor": list(actores.values_list("clave", "nombre")),
            "plataformas": list(plataformas.values_list("clave", "nombre")),
            "tema": [("", "—"), *temas.values_list("clave", "descripcion")],
        }
        for nombre, valores in opciones.items():
            campo = self.fields[nombre]
            if isinstance(campo, forms.ChoiceField):
                campo.choices = valores

    def entrada(self) -> EntradaAnuncio:
        d = self.cleaned_data
        return EntradaAnuncio(
            anuncio_id=d["anuncio_id"],
            actor=d["actor"],
            anunciante=d["anunciante"],
            fecha_inicio=d["fecha_inicio"],
            resumen=d["resumen"],
            url_biblioteca=d["url_biblioteca"],
            plataformas=tuple(d["plataformas"]),
            capturado_en=d["capturado_en"],
            pagado_por=d["pagado_por"],
            fecha_fin=d["fecha_fin"],
            gasto_minimo=d["gasto_minimo"],
            gasto_maximo=d["gasto_maximo"],
            moneda=d["moneda"].upper(),
            tema=d["tema"] or None,
            notas=d["notas"],
        )


def _inicial(anuncio_id: str) -> dict[str, Any]:
    a = AnuncioPolitico.objects.filter(anuncio_id=anuncio_id).select_related("actor", "tema").first()
    if a is None:
        return {"capturado_en": timezone.localdate()}
    return {
        "anuncio_id": a.anuncio_id, "url_biblioteca": a.url_biblioteca, "actor": a.actor.clave,
        "anunciante": a.anunciante, "pagado_por": a.pagado_por, "fecha_inicio": a.fecha_inicio,
        "fecha_fin": a.fecha_fin, "gasto_minimo": a.gasto_minimo, "gasto_maximo": a.gasto_maximo,
        "moneda": a.moneda, "plataformas": list(a.plataformas.values_list("plataforma_id", flat=True)),
        "tema": a.tema.clave if a.tema else "", "resumen": a.resumen, "capturado_en": timezone.localdate(),
        "notas": a.notas,
    }  # fmt: skip


@admin.register(AnuncioPolitico)
class AnuncioPoliticoAdmin(SoloConsulta):
    change_list_template = "admin/entorno/anunciopolitico/change_list.html"
    list_display = (
        "anuncio_id", "actor", "anunciante", "fecha_inicio", "fecha_fin", "gasto_minimo", "gasto_maximo",
        "moneda", "tema", "capturado_en", "vigente",
    )  # fmt: skip
    list_filter = ("actor", "vigente", "tema")
    search_fields = ("anuncio_id", "anunciante", "resumen")
    actions = ["recapturar", "retirar"]

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "capturar/",
                self.admin_site.admin_view(self.capturar),
                name="entorno_anunciopolitico_capturar",
            )
        ]
        return propias + super().get_urls()

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        extra = {**(extra_context or {}), "capturar": reverse("admin:entorno_anunciopolitico_capturar")}
        return super().changelist_view(request, extra)

    def capturar(self, request: HttpRequest) -> HttpResponse:
        formulario = FormularioAnuncio(request.POST or None, initial=_inicial(request.GET.get("anuncio", "")))
        if request.method == "POST" and formulario.is_valid():
            try:
                anuncio_id, creado = casos.registrar(
                    RepositorioAnunciosOrm(),
                    formulario.entrada(),
                    usuario_id=request.user.pk,
                    obtenido_por=f"usuario:{request.user.pk}",
                    hoy=timezone.localdate(),
                )
            except casos.AnuncioInvalido as e:
                for error in e.errores:
                    formulario.add_error(None, error)
            else:
                messages.success(
                    request, f"{'Se capturó' if creado else 'Se recapturó'} el anuncio {anuncio_id}."
                )
                return HttpResponseRedirect(reverse("admin:entorno_anunciopolitico_changelist"))
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Capturar anuncio de la Biblioteca (M-06)",
            "formulario": formulario,
            "ayuda": AVISO,
        }
        return render(request, "admin/entorno/trayectoria/formulario.html", contexto)

    @admin.action(description="Recapturar (elige uno): abre el formulario con lo guardado")
    def recapturar(self, request: HttpRequest, queryset: QuerySet[AnuncioPolitico]) -> HttpResponse | None:
        if queryset.count() != 1:
            self.message_user(request, "Elige un solo anuncio.", messages.WARNING)
            return None
        anuncio_id = queryset.values_list("anuncio_id", flat=True)[0]
        return HttpResponseRedirect(
            f"{reverse('admin:entorno_anunciopolitico_capturar')}?anuncio={anuncio_id}"
        )

    @admin.action(description="Retirar (deja de contar; no se borra)")
    def retirar(self, request: HttpRequest, queryset: QuerySet[AnuncioPolitico]) -> None:
        for anuncio_id in queryset.values_list("anuncio_id", flat=True):
            casos.retirar(RepositorioAnunciosOrm(), anuncio_id, usuario_id=request.user.pk)
        self.message_user(request, f"{queryset.count()} anuncios retirados.")

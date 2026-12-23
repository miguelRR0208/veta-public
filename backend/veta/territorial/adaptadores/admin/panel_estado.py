"""Panel de «Mi estado» (E13, sesión 6; UI-15, RF-M1-15).

- **Temas y tarjetas:** la estructura viene de la semilla (`backend/catalogos/estado/`); aquí solo se decide
  qué se muestra (`visible`), desde la propia lista. No se agrega ni se borra nada.
- **Oraciones de lectura:** las arma una plantilla con los datos de oro y esperan revisión (R7, R11).
  Guardar es revisar: el texto tal cual o redactado de otra forma, sin números fuera de sus datos. La acción
  «Revisar sin cambios» acepta varias a la vez. Una oración retirada (llegaron datos nuevos) queda de solo
  lectura: es el rastro.
"""

from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Case, IntegerField, QuerySet, Value, When
from django.http import HttpRequest
from django.utils.html import format_html, format_html_join
from django.utils.text import Truncator

from veta.territorial.aplicacion import lecturas_estado as casos
from veta.territorial.dominio.citables import DatoNoCitable, validar_frase

from ..orm.estado import EstadoLectura, EstadoTarjeta, EstadoTema
from ..orm.repositorio_lecturas_estado import RepositorioLecturasOrm

POR_REVISAR, REVISADA, RETIRADA = "por_revisar", "revisada", "retirada"
ESTADOS = ((POR_REVISAR, "Por revisar"), (REVISADA, "Revisada"), (RETIRADA, "Retirada"))


class SoloVisibleEditable(admin.ModelAdmin):  # type: ignore[type-arg]
    """Estructura sembrada: de solo lectura salvo `visible`; sin agregar ni borrar."""

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        return [c.name for c in self.model._meta.fields if c.name not in ("visible", "id")]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(EstadoTema)
class EstadoTemaAdmin(SoloVisibleEditable):
    list_display = ("clave", "titulo", "padre", "orden", "visible")
    list_display_links = ("clave", "titulo")
    list_editable = ("visible",)
    list_select_related = ("padre",)
    ordering = ("orden", "clave")


class FiltroPorTema(admin.SimpleListFilter):
    title = "tema"
    parameter_name = "tema"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, str]]:
        temas = EstadoTema.objects.filter(padre__isnull=True).order_by("orden", "clave")
        return [(t.clave, t.titulo) for t in temas]

    def queryset(self, request: HttpRequest, queryset: QuerySet[EstadoTarjeta]) -> QuerySet[EstadoTarjeta]:
        valor = self.value()
        return queryset.filter(subtema__padre__clave=valor) if valor else queryset


@admin.register(EstadoTarjeta)
class EstadoTarjetaAdmin(SoloVisibleEditable):
    list_display = ("clave", "titulo", "subtema", "tipo", "nivel", "visible")
    list_display_links = ("clave", "titulo")
    list_editable = ("visible",)
    list_filter = (FiltroPorTema, "visible")
    list_select_related = ("subtema",)
    search_fields = ("clave", "titulo")


class FiltroEstado(admin.SimpleListFilter):
    title = "estado"
    parameter_name = "estado"

    def lookups(self, request: HttpRequest, model_admin: Any) -> tuple[tuple[str, str], ...]:
        return ESTADOS

    def queryset(self, request: HttpRequest, queryset: QuerySet[EstadoLectura]) -> QuerySet[EstadoLectura]:
        return {
            POR_REVISAR: queryset.filter(vigente=True, revisada_en__isnull=True),
            REVISADA: queryset.filter(vigente=True, revisada_en__isnull=False),
            RETIRADA: queryset.filter(vigente=False),
        }.get(self.value() or "", queryset)


class FormularioLectura(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = EstadoLectura
        fields = ("texto",)
        widgets = {"texto": forms.Textarea(attrs={"rows": 4, "cols": 90})}
        help_texts = {
            "texto": "Guardar es revisar. Puedes redactarla de otra forma, sin números que no estén en sus "
            "datos."
        }

    def clean_texto(self) -> str:
        texto = str(self.cleaned_data.get("texto", ""))
        if not self.instance.vigente:
            raise forms.ValidationError("La oración ya no está vigente: llegaron datos nuevos.")
        try:
            return validar_frase(texto, self.instance.valores)
        except DatoNoCitable as error:
            raise forms.ValidationError(str(error).replace("en el dato", "en sus datos")) from error


@admin.register(EstadoLectura)
class EstadoLecturaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioLectura
    list_display = ("de_que", "periodo", "estado", "texto_corto", "creado_en")
    list_display_links = ("de_que", "texto_corto")
    list_filter = (FiltroEstado,)
    list_select_related = ("tema", "tarjeta")
    search_fields = ("texto", "tema__titulo", "tarjeta__titulo")
    actions = ["revisar_sin_cambios"]

    def get_queryset(self, request: HttpRequest) -> QuerySet[EstadoLectura]:
        orden = Case(
            When(vigente=True, revisada_en__isnull=True, then=Value(0)),
            When(vigente=True, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
        return super().get_queryset(request).annotate(_orden_estado=orden).order_by("_orden_estado", "-id")

    @admin.display(description="De qué")
    def de_que(self, obj: EstadoLectura) -> str:
        if obj.tema is not None:
            return f"Tema: {obj.tema.titulo}"
        return f"Tarjeta: {obj.tarjeta.titulo}" if obj.tarjeta is not None else "—"

    @admin.display(description="Estado")
    def estado(self, obj: EstadoLectura) -> str:
        if not obj.vigente:
            return "retirada"
        return "revisada" if obj.revisada_en is not None else "por revisar"

    @admin.display(description="Texto")
    def texto_corto(self, obj: EstadoLectura) -> str:
        return Truncator(obj.texto).chars(90)

    @admin.display(description="De dónde sale cada número")
    def valores_legibles(self, obj: EstadoLectura) -> str:
        if not obj.valores:
            return "—"
        filas = ((nombre, texto) for nombre, texto in obj.valores.items())
        return format_html("<ul>{}</ul>", format_html_join("", "<li>{}: {}</li>", filas))

    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        return (
            "de_que",
            "periodo",
            "estado",
            "texto_generado",
            "cifra_texto",
            "etiqueta",
            "valores_legibles",
            "texto",
        )

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        fijos = (
            "de_que",
            "periodo",
            "estado",
            "texto_generado",
            "cifra_texto",
            "etiqueta",
            "valores_legibles",
        )
        return fijos if obj is not None and obj.vigente else (*fijos, "texto")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        if obj is not None and not obj.vigente:
            return False  # retirada: solo lectura
        return super().has_change_permission(request, obj)

    def save_model(self, request: HttpRequest, obj: EstadoLectura, form: Any, change: bool) -> None:
        try:
            with transaction.atomic():
                casos.revisar_lectura(
                    obj.pk,
                    texto=form.cleaned_data["texto"],
                    repo=RepositorioLecturasOrm(),
                    usuario_id=request.user.pk,
                )
        except casos.LecturaInvalida as error:
            messages.error(request, str(error))

    @admin.action(description="Revisar sin cambios")
    def revisar_sin_cambios(self, request: HttpRequest, queryset: QuerySet[EstadoLectura]) -> None:
        repo, hechas, errores = RepositorioLecturasOrm(), 0, []
        for lectura in queryset:
            try:
                with transaction.atomic():
                    casos.revisar_lectura(lectura.pk, repo=repo, usuario_id=request.user.pk)
                hechas += 1
            except (casos.LecturaInvalida, casos.NoEncontrada) as error:
                errores.append(f"{self.de_que(lectura)} ({lectura.pk}): {error}")
        if hechas:
            messages.success(request, f"{hechas} revisadas.")
        for aviso in errores:
            messages.warning(request, aviso)

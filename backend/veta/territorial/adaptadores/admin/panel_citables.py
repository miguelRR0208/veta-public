"""Datos citables en el panel (E5, sesión 2; RF-M1-11, decisión AD).

- **Marcar:** el operador elige el territorio (clave INEGI) y el indicador; VETA toma el valor más reciente,
  con su periodo anterior en la misma metodología si lo hay, y genera la frase. Si el tema ya tenía otro dato
  citable vigente en ese territorio, se retira: la cifra oficial es una sola.
- **Revisar:** guardar la frase (tal cual o redactada de otra forma, sin cifras nuevas) es revisarla (R7).
  La acción «Revisar sin cambios» acepta varias a la vez.
- **Retirar:** el dato deja de ser vigente. No se borra: queda el rastro.

Solo lo revisado y vigente se usa (cifra titular del motor de hallazgos). Cuando llega un valor más reciente
VETA propone el dato nuevo sin revisar y deja un aviso.
"""

from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpRequest
from django.urls import reverse
from django.utils.html import format_html_join

from veta.ingesta.aplicacion import linaje
from veta.territorial.aplicacion import datos_citables as casos
from veta.territorial.dominio.citables import DatoNoCitable, validar_frase, validar_valor

from ..orm.destacados import DatoCitable
from ..orm.indicadores import Indicador
from ..orm.repositorio_destacados import RepositorioCitablesOrm
from ..tareas.linaje_y_retiro import DESTINO_CITABLE

SOLO_LECTURA = (
    "territorio",
    "tema",
    "indicador_valor",
    "indicador_valor_anterior",
    "revisado_en",
    "vigente",
    "versiones_de_origen",
)


def enlaces_de_linaje(destino_tipo: str, destino_id: int) -> str:
    """UI-11 (E6): enlaces a las versiones de bronce de las que depende el dato (su ficha y su linaje)."""
    ids = linaje.versiones_de(destino_tipo, destino_id)
    filas = ((reverse("admin:ingesta_version_change", args=[i]), i) for i in ids)
    return format_html_join(", ", '<a href="{}">versión {}</a>', filas) or "—"


class FormularioMarcar(forms.ModelForm):  # type: ignore[type-arg]
    cvegeo = forms.CharField(label="Territorio (clave INEGI de la entidad o del municipio)", max_length=5)
    indicador = forms.ModelChoiceField(queryset=Indicador.objects.order_by("nombre"), label="Indicador")

    class Meta:
        model = DatoCitable
        fields: tuple[str, ...] = ()

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        indicador, cvegeo = datos.get("indicador"), datos.get("cvegeo")
        if indicador is not None and cvegeo:
            valor = RepositorioCitablesOrm().valor_mas_reciente(indicador.pk, cvegeo.strip())
            if valor is None:
                raise forms.ValidationError("Ese indicador no tiene valor en ese territorio.")
            try:
                validar_valor(valor.cv, valor.marcas)
            except DatoNoCitable as error:
                raise forms.ValidationError(str(error)) from error
        return datos


class FormularioRevisar(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = DatoCitable
        fields = ("frase",)
        widgets = {"frase": forms.Textarea(attrs={"rows": 3, "cols": 90})}
        help_texts = {
            "frase": "Guardar es revisar. Puedes redactarla de otra forma, sin cifras que no estén en el "
            "dato."
        }

    def clean_frase(self) -> str:
        frase = str(self.cleaned_data.get("frase", ""))
        if not self.instance.vigente:
            raise forms.ValidationError("El dato ya no está vigente.")
        valor = RepositorioCitablesOrm().valor(self.instance.indicador_valor_id)
        if valor is None:
            raise forms.ValidationError("No se encontró el valor del dato.")
        try:
            return validar_frase(frase, valor.frase()[1])
        except DatoNoCitable as error:
            raise forms.ValidationError(str(error)) from error


@admin.register(DatoCitable)
class DatoCitableAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("frase", "territorio", "tema", "revisado", "vigente")
    list_filter = ("vigente", ("revisado_en", admin.EmptyFieldListFilter))
    search_fields = ("frase", "territorio__nombre", "territorio__cvegeo")
    actions = ["revisar_sin_cambios", "retirar"]

    @admin.display(boolean=True, description="Revisado")
    def revisado(self, obj: DatoCitable) -> bool:
        return obj.revisado_en is not None

    @admin.display(description="Versiones de origen (linaje)")
    def versiones_de_origen(self, obj: DatoCitable) -> str:
        return enlaces_de_linaje(DESTINO_CITABLE, int(obj.pk))

    def get_form(self, request: HttpRequest, obj: Any = None, change: bool = False, **kwargs: Any) -> Any:
        kwargs["form"] = FormularioRevisar if obj is not None else FormularioMarcar
        kwargs["fields"] = ("frase",) if obj is not None else ("cvegeo", "indicador")
        return super().get_form(request, obj, change, **kwargs)

    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        return ("frase", *SOLO_LECTURA) if obj is not None else ("cvegeo", "indicador")

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        return SOLO_LECTURA if obj is not None else ()

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @transaction.atomic
    def save_model(self, request: HttpRequest, obj: DatoCitable, form: Any, change: bool) -> None:
        repo, usuario = RepositorioCitablesOrm(), request.user.pk
        if change:
            casos.revisar_dato_citable(
                obj.pk, frase=form.cleaned_data["frase"], repo=repo, usuario_id=usuario
            )
            return
        nuevo = casos.marcar_dato_citable(
            form.cleaned_data["indicador"].pk,
            form.cleaned_data["cvegeo"].strip(),
            repo=repo,
            usuario_id=usuario,
        )
        guardado = DatoCitable.objects.get(pk=nuevo)
        obj.pk, obj.frase = guardado.pk, guardado.frase

    @admin.action(description="Revisar sin cambios")
    def revisar_sin_cambios(self, request: HttpRequest, queryset: QuerySet[DatoCitable]) -> None:
        self._en_lote(request, queryset, casos.revisar_dato_citable, "revisados")

    @admin.action(description="Retirar (deja de ser la cifra oficial)")
    def retirar(self, request: HttpRequest, queryset: QuerySet[DatoCitable]) -> None:
        self._en_lote(request, queryset, casos.retirar_dato_citable, "retirados")

    def _en_lote(
        self, request: HttpRequest, queryset: QuerySet[DatoCitable], caso: Any, palabra: str
    ) -> None:
        repo, hechos, errores = RepositorioCitablesOrm(), 0, []
        for dato in queryset:
            try:
                with transaction.atomic():
                    caso(dato.pk, repo=repo, usuario_id=request.user.pk)
                hechos += 1
            except (DatoNoCitable, casos.NoEncontrado) as error:
                errores.append(f"{dato.pk}: {error}")
        if hechos:
            messages.success(request, f"{hechos} {palabra}.")
        for aviso in errores:
            messages.warning(request, aviso)

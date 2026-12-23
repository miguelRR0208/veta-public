"""Panel de la recolección del discurso (E10, sesión 3) y edición de medios.

- **Recolección por campaña:** día, hora y traslape de la corrida semanal; resultado de la última corrida y
  «Lanzar corrida» (campaña, desde, hasta). Se llega desde el Centro de datos. Las corridas también quedan
  como versiones del conjunto «Recolección de discurso» (F-40) en el Centro de datos.
- **Medios (hallazgo 7 de la sesión 1):** editables. Al editar, el medio pasa a ser de VETA (sin versión de
  paquete) y el siguiente paquete del prototipo ya no lo cambia. Marcar medio propio decide la cobertura (R8).
"""

from datetime import timedelta
from typing import Any

from django import forms
from django.contrib import admin, messages
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import URLPattern, path, reverse
from django.utils import timezone
from django_q.tasks import async_task

from veta.entorno.dominio import programacion
from veta.plataforma.aplicacion import operacion

from ..orm.discurso import Medio
from ..orm.recoleccion import RecoleccionCampana
from ..tareas.recoleccion import FUNCION_CORRER

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MAX_DIAS_CORRIDA = programacion.MAX_DIAS_CORRIDA


class FormularioRecoleccion(forms.ModelForm):  # type: ignore[type-arg]
    dia_semana = forms.TypedChoiceField(label="Día", choices=list(enumerate(DIAS)), coerce=int)

    class Meta:
        model = RecoleccionCampana
        fields = ("activa", "dia_semana", "hora", "traslape_dias")


class FormularioLanzar(forms.Form):
    campana = forms.TypedChoiceField(label="Campaña", coerce=int)
    desde = forms.DateField(label="Desde", widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(
        label="Hasta",
        widget=forms.DateInput(attrs={"type": "date"}),
        help_text="No se incluye (como el prototipo)",
    )

    def __init__(self, *args: Any, campanas: list[tuple[int, str]], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["campana"].choices = campanas  # type: ignore[attr-defined]
        if not self.is_bound:
            hoy = timezone.localdate()
            self.initial = {"desde": hoy - timedelta(days=7), "hasta": hoy + timedelta(days=1)}

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        desde, hasta = datos.get("desde"), datos.get("hasta")
        if desde and hasta:
            if desde >= hasta:
                raise forms.ValidationError("«Desde» debe ser anterior a «hasta»")
            if (hasta - desde).days > MAX_DIAS_CORRIDA:
                raise forms.ValidationError(f"Una corrida cubre a lo más {MAX_DIAS_CORRIDA} días")
        return datos


@admin.register(RecoleccionCampana)
class RecoleccionCampanaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioRecoleccion
    list_display = (
        "campana",
        "activa",
        "dia",
        "hora",
        "traslape_dias",
        "ultima_corrida",
        "ultima_hasta",
        "resultado",
    )
    readonly_fields = ("campana", "ultima_corrida", "ultima_hasta", "ultima_version", "ultimo_resultado")
    fields = ("campana", "activa", "dia_semana", "hora", "traslape_dias", *readonly_fields[1:])
    change_list_template = "admin/entorno/recoleccioncampana/lista.html"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.display(description="día")
    def dia(self, obj: RecoleccionCampana) -> str:
        return DIAS[obj.dia_semana]

    @admin.display(description="última corrida")
    def resultado(self, obj: RecoleccionCampana) -> str:
        r = obj.ultimo_resultado or {}
        if not r:
            return "—"
        if "reutilizada" in r:
            return f"usó la corrida {r['reutilizada']} de otra campaña"
        return (
            f"{r.get('nuevas', 0)} nuevas de {r.get('encontradas', 0)}; "
            f"{r.get('a_lectura_manual', 0)} a lectura manual; {len(r.get('lotes') or [])} lotes; "
            f"{r.get('errores', 0)} errores; {r.get('avisos', 0)} avisos"
        )

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        # Cada campaña activa del usuario tiene su registro (lunes 5:00 por omisión).
        for campana_id in getattr(request, "campanas_contexto", []):
            RecoleccionCampana.objects.get_or_create(campana_id=campana_id)
        return super().changelist_view(
            request, {**(extra_context or {}), "lanzar": reverse("admin:entorno_recoleccion_lanzar")}
        )

    def save_model(self, request: HttpRequest, obj: RecoleccionCampana, form: Any, change: bool) -> None:
        super().save_model(request, obj, form, change)
        operacion.registrar_en_bitacora(
            "cambio",
            objeto_tipo="campana.recoleccion",
            objeto_id=obj.pk,
            usuario_id=request.user.pk,
            detalle={"paso": "ritmo_recoleccion", "campos": sorted(form.changed_data)},
        )

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path("lanzar/", self.admin_site.admin_view(self.lanzar), name="entorno_recoleccion_lanzar")
        ]
        return propias + super().get_urls()

    def lanzar(self, request: HttpRequest) -> HttpResponse:
        campanas = [
            (r.campana_id, str(r.campana))
            for r in RecoleccionCampana.objects.select_related("campana").order_by("campana_id")
        ]
        formulario = FormularioLanzar(request.POST or None, campanas=campanas)
        if request.method == "POST" and formulario.is_valid():
            d = formulario.cleaned_data
            async_task(
                FUNCION_CORRER,
                d["desde"].isoformat(),
                d["hasta"].isoformat(),
                request.user.pk,
                d["campana"],
                task_name="recolectar_discurso_a_mano",
            )
            messages.success(
                request,
                "La corrida quedó en la cola; su resultado aparece aquí y en el Centro de datos al terminar.",
            )
            return HttpResponseRedirect(reverse("admin:entorno_recoleccioncampana_changelist"))
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Lanzar corrida de prensa",
            "formulario": formulario,
        }
        return render(request, "admin/entorno/recoleccioncampana/lanzar.html", contexto)


@admin.register(Medio)
class MedioAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "clave",
        "nombre",
        "dominio",
        "metodo",
        "lectura_automatica",
        "es_propio",
        "propio_de",
        "por_clasificar",
        "de_veta",
    )
    list_filter = ("es_propio", "por_clasificar", "lectura_automatica", "vigente")
    search_fields = ("clave", "nombre", "dominio")
    fields = (
        "clave",
        "nombre",
        "dominio",
        "metodo",
        "lectura_automatica",
        "es_propio",
        "propio_de",
        "por_clasificar",
    )
    readonly_fields = ("clave",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.display(description="de VETA", boolean=True)
    def de_veta(self, obj: Medio) -> bool:
        return obj.primera_version_id is None

    def save_model(self, request: HttpRequest, obj: Medio, form: Any, change: bool) -> None:
        # Al editarlo pasa a ser de VETA: la sincronización del paquete no toca lo que no vino de un paquete.
        obj.version = None
        obj.primera_version = None
        super().save_model(request, obj, form, change)
        operacion.registrar_en_bitacora(
            "cambio",
            objeto_tipo="oro.medio",
            objeto_id=obj.pk,
            usuario_id=request.user.pk,
            detalle={"paso": "medio_editado", "clave": obj.clave, "campos": sorted(form.changed_data)},
        )
        if "es_propio" in form.changed_data:
            messages.warning(
                request,
                "Cambió la marca de medio propio: decide si cuenta como cobertura independiente (R8).",
            )

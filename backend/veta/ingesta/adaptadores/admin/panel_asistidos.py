"""Panel de los mecanismos asistidos (E6, sesión 3). La pantalla completa de UI-11 llega en la sesión 4.

- Descargas asistidas (M-03): consulta; se cierran solas al llegar el archivo, o el operador las descarta.
- Solicitudes de transparencia (M-07): alta y seguimiento. Si se deja vacía, la fecha límite se calcula con
  los plazos y días inhábiles configurados (y se vuelve a calcular al pasar a prórroga).
- Plazos y días inhábiles de transparencia: los confirma el operador; la ley no se supone.
- Tablas de PDF (M-05): una persona aprueba o descarta cada una (R7); al no quedar pendientes, la versión se
  procesa a plata.
- Plantilla de captura (M-06): desde la lista de conjuntos, para los que usan el procesador genérico.

Cada cambio queda en la bitácora.
"""

from typing import Any

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from veta.ingesta.aplicacion import seguimiento, tablas_pdf
from veta.ingesta.dominio.tabular import leer_esquema
from veta.plataforma.aplicacion import operacion as servicios

from ..archivos.plantilla import generar_plantilla, territorios_vigentes
from ..orm.bronce import Conjunto
from ..orm.repositorio_seguimiento import RepositorioSeguimientoOrm, RepositorioTablasPdfOrm
from ..orm.seguimiento import (
    DescargaAsistida,
    DiaInhabil,
    PlazoTransparencia,
    SolicitudTransparencia,
    TablaPdf,
)
from ..tareas.procesamiento import procesar

FILAS_VISTA_PREVIA = 40


def _bitacora(
    accion: str, objeto_tipo: str, objeto_id: int, usuario_id: int | None, detalle: dict[str, Any]
) -> None:
    servicios.registrar_en_bitacora(
        accion, objeto_tipo=objeto_tipo, objeto_id=objeto_id, usuario_id=usuario_id, detalle=detalle
    )


# ----------------------------------------------------------------------------------- M-03
@admin.register(DescargaAsistida)
class DescargaAsistidaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ["conjunto", "estado", "detectado_en", "metadata_modified", "enlace", "motivo", "version"]
    list_filter = ["estado"]
    actions = ["descartar"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.display(description="Dónde bajarlo")
    def enlace(self, obj: DescargaAsistida) -> str:
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer">abrir</a>', obj.url_navegador
        )

    @admin.action(description="Descartar (no se bajará este archivo)")
    def descartar(self, request: HttpRequest, consulta: QuerySet[DescargaAsistida]) -> None:
        with transaction.atomic():
            for d in consulta.filter(estado_id="pendiente"):
                d.estado_id = "descartada"
                d.actualizado_por = request.user.pk
                d.save(update_fields=["estado", "actualizado_por", "actualizado_en"])
                _bitacora(
                    "cambio", "bronce.descarga_asistida", d.pk, request.user.pk, {"estado": "descartada"}
                )


# ----------------------------------------------------------------------------------- M-07
class FormularioSolicitud(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = SolicitudTransparencia
        fields = [
            "folio",
            "dependencia",
            "conjunto",
            "texto_solicitud",
            "fecha_envio",
            "fecha_limite",
            "estado",
        ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["fecha_limite"].required = False
        self.fields[
            "fecha_limite"
        ].help_text = (
            "Vacía = se calcula con los plazos en días hábiles configurados. Si no hay plazos, escríbela."
        )

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        envio = datos.get("fecha_envio")
        estado = getattr(datos.get("estado"), "pk", None)
        cambio_a_prorroga = estado == "prorroga" and getattr(self.instance, "estado_id", None) != "prorroga"
        if envio and (not datos.get("fecha_limite") or cambio_a_prorroga):
            calculada = seguimiento.fecha_limite(
                envio, repo=RepositorioSeguimientoOrm(), prorroga=estado == "prorroga"
            )
            if calculada is None and not datos.get("fecha_limite"):
                self.add_error(
                    "fecha_limite", "No hay plazos de transparencia configurados: escribe la fecha límite"
                )
            elif calculada is not None:
                datos["fecha_limite"] = calculada
        return datos


@admin.register(SolicitudTransparencia)
class SolicitudTransparenciaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioSolicitud
    list_display = [
        "folio",
        "dependencia",
        "estado",
        "fecha_envio",
        "fecha_limite",
        "conjunto",
        "version_respuesta",
    ]
    list_filter = ["estado", "dependencia"]
    search_fields = ["folio", "dependencia"]

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def save_model(self, request: HttpRequest, obj: SolicitudTransparencia, form: Any, change: bool) -> None:
        if not change:
            obj.creado_por = request.user.pk
        if change and "fecha_limite" in form.changed_data:
            obj.avisada_en = None  # nueva fecha límite: se vuelve a avisar
        obj.actualizado_por = request.user.pk
        super().save_model(request, obj, form, change)
        _bitacora(
            "cambio" if change else "alta",
            "bronce.solicitud_transparencia",
            obj.pk,
            request.user.pk,
            {"campos": form.changed_data},
        )


class _ConBitacora(admin.ModelAdmin):  # type: ignore[type-arg]
    objeto_tipo = ""

    def save_model(self, request: HttpRequest, obj: Any, form: Any, change: bool) -> None:
        if not change:
            obj.creado_por = request.user.pk
        obj.actualizado_por = request.user.pk
        super().save_model(request, obj, form, change)
        _bitacora(
            "cambio" if change else "alta",
            self.objeto_tipo,
            obj.pk,
            request.user.pk,
            {"campos": form.changed_data},
        )

    def delete_model(self, request: HttpRequest, obj: Any) -> None:
        _bitacora("baja", self.objeto_tipo, obj.pk, request.user.pk, {})
        super().delete_model(request, obj)


@admin.register(PlazoTransparencia)
class PlazoTransparenciaAdmin(_ConBitacora):
    objeto_tipo = "bronce.plazo_transparencia"
    list_display = ["clave", "dias_habiles", "nota"]
    fields = ["clave", "dias_habiles", "nota"]


@admin.register(DiaInhabil)
class DiaInhabilAdmin(_ConBitacora):
    objeto_tipo = "bronce.dia_inhabil"
    list_display = ["fecha", "motivo"]
    fields = ["fecha", "motivo"]


# ----------------------------------------------------------------------------------- M-05
DECISIONES = [("", "Sin decidir"), ("aprobar", "Aprobar"), ("descartar", "Descartar")]


class FormularioTablaPdf(forms.ModelForm):  # type: ignore[type-arg]
    decision = forms.ChoiceField(choices=DECISIONES, required=False)

    class Meta:
        model = TablaPdf
        fields = ["filas_encabezado", "nota"]


@admin.register(TablaPdf)
class TablaPdfAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioTablaPdf
    list_display = ["__str__", "version", "pagina", "indice", "estado", "revisado_en"]
    list_filter = ["estado"]
    readonly_fields = ("version", "pagina", "indice", "estado", "revisado_por", "revisado_en", "vista_previa")
    fields = (*readonly_fields, "filas_encabezado", "nota", "decision")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.display(description="Celdas extraídas (página y tabla de origen)")
    def vista_previa(self, obj: TablaPdf) -> str:
        filas = obj.celdas[:FILAS_VISTA_PREVIA]
        cuerpo = format_html_join(
            "", "<tr>{}</tr>", ((format_html_join("", "<td>{}</td>", ((c,) for c in f)),) for f in filas)
        )
        return format_html('<table class="vista-previa-pdf">{}</table>', cuerpo)

    def save_model(self, request: HttpRequest, obj: TablaPdf, form: Any, change: bool) -> None:
        decision = form.cleaned_data.get("decision")
        if not decision:
            messages.info(request, "Sin decisión: la tabla sigue pendiente")
            return
        try:
            with transaction.atomic():
                revisada = tablas_pdf.revisar_tabla(
                    obj.pk,
                    aprobar=decision == "aprobar",
                    usuario_id=request.user.pk,
                    momento=timezone.now(),
                    repo=RepositorioTablasPdfOrm(),
                    filas_encabezado=form.cleaned_data.get("filas_encabezado"),
                    nota=form.cleaned_data.get("nota") or "",
                )
        except tablas_pdf.RevisionInvalida as error:
            messages.error(request, str(error))
            return
        if revisada.lista:
            resultado = procesar(revisada.version_id)
            messages.success(
                request,
                f"Sin tablas pendientes: la versión {revisada.version_id} se procesó ({resultado.estado})",
            )


# ----------------------------------------------------------------------------------- M-06
def descargar_plantilla(request: HttpRequest, conjunto: Conjunto) -> HttpResponse | None:
    esquema, errores = leer_esquema(conjunto.esquema_esperado)
    if esquema is None:
        detalle = "; ".join(errores) or "su esquema esperado no usa el procesador genérico"
        messages.error(request, f"«{conjunto.nombre}» no tiene plantilla: {detalle}")
        return None
    territorios = territorios_vigentes(esquema.clave.nivel, [str(e) for e in settings.VETA_ENTIDADES])
    contenido = generar_plantilla(esquema, conjunto.nombre, territorios)
    respuesta = HttpResponse(
        contenido, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    respuesta["Content-Disposition"] = f'attachment; filename="plantilla_conjunto_{conjunto.pk}.xlsx"'
    _bitacora("exportacion", "bronce.conjunto", conjunto.pk, request.user.pk, {"plantilla": "M-06"})
    return respuesta

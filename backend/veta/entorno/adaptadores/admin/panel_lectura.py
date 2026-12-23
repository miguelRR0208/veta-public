"""Panel de la cola de lectura manual (E10, sesión 3; UI-11). Diseño aceptado el 9 nov.

Lista por relevancia (protagonista primero) y fecha; «Abrir nota» abre la página del medio en otra pestaña
(VETA no la carga). En la ficha, el operador pega solo el cuerpo o sube un PDF o un texto; también puede
descartar la nota o marcarla no recuperable con un motivo de D-74. Cada cambio queda en la bitácora.
"""

import io
from pathlib import Path
from typing import Any

import pdfplumber
from django import forms
from django.contrib import admin, messages
from django.db.models import Case, IntegerField, QuerySet, TextField, Value, When
from django.db.models.functions import Cast
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import URLPattern, path, reverse
from django.utils.html import format_html
from django_q.tasks import async_task

from veta.entorno.aplicacion import lectura_manual as casos
from veta.entorno.aplicacion.recolectar import resumen_texto
from veta.plataforma.aplicacion import catalogo_actores

from ..orm.recoleccion import LecturaManual
from ..orm.repositorio_prensa import RepositorioLecturaManualOrm
from ..tareas.recoleccion import FUNCION_PROCESAR, configuracion

MAX_ARCHIVO = 10 * 1024 * 1024
NIVELES_VISIBLES = ("protagonista", "protagonista_sin_texto", "mencionado")
ESTADOS_ENTRADA = (
    ("bloqueado", "Bloqueado"),
    ("sin_url", "Sin URL"),
    ("texto_corto", "Texto corto"),
    ("error", "Error"),
)


class FormularioPegar(forms.Form):
    texto = forms.CharField(
        label="Pega solo el cuerpo de la nota",
        required=False,
        widget=forms.Textarea(attrs={"rows": 16, "style": "width: 100%"}),
        help_text="Sin menús, comentarios ni publicidad. Los nombres de personas del público se anonimizan.",
    )
    archivo = forms.FileField(label="O sube un PDF o un texto (.txt)", required=False)

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        archivo = datos.get("archivo")
        texto = (datos.get("texto") or "").strip()
        if archivo is not None:
            if archivo.size > MAX_ARCHIVO:
                raise forms.ValidationError("El archivo pasa de 10 MB")
            contenido = archivo.read()
            sufijo = Path(archivo.name).suffix.lower()
            if sufijo == ".pdf":
                with pdfplumber.open(io.BytesIO(contenido)) as pdf:
                    texto = "\n".join(p.extract_text() or "" for p in pdf.pages).strip()
            elif sufijo == ".txt":
                texto = contenido.decode("utf-8-sig", "replace").strip()
            else:
                raise forms.ValidationError("Solo se aceptan PDF o .txt")
        if not texto:
            raise forms.ValidationError("Pega el cuerpo de la nota o sube un archivo con texto")
        datos["texto"] = texto
        return datos


class FormularioCerrar(forms.Form):
    motivo_tipo = forms.ModelChoiceField(
        label="Motivo",
        queryset=LecturaManual._meta.get_field("motivo_tipo").related_model.objects.none(),  # type: ignore[union-attr]
        empty_label="— elige —",
    )
    motivo = forms.CharField(label="Nota corta (opcional)", required=False, max_length=casos.MAX_MOTIVO)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        modelo = LecturaManual._meta.get_field("motivo_tipo").related_model
        self.fields["motivo_tipo"].queryset = modelo.objects.filter(activo=True)  # type: ignore[attr-defined, union-attr]


class FiltroEntrada(admin.SimpleListFilter):
    title = "motivo de entrada"
    parameter_name = "entrada"

    def lookups(self, request: HttpRequest, model_admin: Any) -> Any:
        return ESTADOS_ENTRADA

    def queryset(self, request: HttpRequest, queryset: QuerySet[Any]) -> QuerySet[Any]:
        return queryset.filter(documento_crudo__estado_texto_id=self.value()) if self.value() else queryset


class FiltroActor(admin.SimpleListFilter):
    title = "actor"
    parameter_name = "actor"

    def lookups(self, request: HttpRequest, model_admin: Any) -> Any:
        return [
            (a.clave, a.nombre)
            for a in catalogo_actores.catalogo().values()
            if a.activo and a.tipo == "contendiente"
        ]

    def queryset(self, request: HttpRequest, queryset: QuerySet[Any]) -> QuerySet[Any]:
        if not self.value():
            return queryset
        campo = f"documento_crudo__texto__relevancia__{self.value()}__nivel__in"
        return queryset.filter(**{campo: list(NIVELES_VISIBLES)})


ORDEN = ("rango", "-documento_crudo__fecha_publicacion", "pk")


def _orden(queryset: QuerySet[Any]) -> QuerySet[Any]:
    """Protagonista primero, luego mencionado, luego lo demás; dentro, lo más reciente primero."""
    return _anotar(queryset).order_by(*ORDEN)


def _anotar(queryset: QuerySet[Any]) -> QuerySet[Any]:
    return queryset.annotate(
        _rel=Cast("documento_crudo__texto__relevancia", TextField()),
        rango=Case(
            When(_rel__contains='"protagonista', then=Value(0)),
            When(_rel__contains='"mencionado"', then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        ),
    )


@admin.register(LecturaManual)
class LecturaManualAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("titulo", "medio", "fecha_publicacion", "actores", "entrada", "robots", "estado", "abrir")
    list_filter = ("estado", FiltroEntrada, "documento_crudo__medio", FiltroActor)
    search_fields = ("documento_crudo__titulo", "documento_crudo__doc_id")
    list_select_related = ("documento_crudo__medio", "documento_crudo__texto", "estado")

    def get_queryset(self, request: HttpRequest) -> QuerySet[LecturaManual]:
        # Se anota antes de ordenar: el orden del panel usa la anotación `rango`.
        return _orden(self.model._default_manager.get_queryset())

    def get_ordering(self, request: HttpRequest) -> list[str]:
        return list(ORDEN)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.display(description="título")
    def titulo(self, obj: LecturaManual) -> str:
        enlace = reverse("admin:entorno_lecturamanual_atender", args=[obj.pk])
        return format_html('<a href="{}">{}</a>', enlace, obj.documento_crudo.titulo)

    @admin.display(description="medio")
    def medio(self, obj: LecturaManual) -> str:
        m = obj.documento_crudo.medio
        if m is None:
            return "—"
        return format_html("{} <strong>(medio propio)</strong>", m.nombre) if m.es_propio else m.nombre

    @admin.display(description="fecha de publicación", ordering="documento_crudo__fecha_publicacion")
    def fecha_publicacion(self, obj: LecturaManual) -> Any:
        return obj.documento_crudo.fecha_publicacion

    @admin.display(description="actores")
    def actores(self, obj: LecturaManual) -> str:
        texto = getattr(obj.documento_crudo, "texto", None)
        relevancia = texto.relevancia if texto is not None else {}
        partes = [
            f"{a} ({v.get('nivel')})"
            for a, v in sorted(relevancia.items())
            if isinstance(v, dict) and v.get("nivel") in NIVELES_VISIBLES
        ]
        return "; ".join(partes) or "—"

    @admin.display(description="motivo de entrada")
    def entrada(self, obj: LecturaManual) -> str:
        c = obj.documento_crudo
        return f"{c.estado_texto_id}: {c.nota_estado}" if c.nota_estado else str(c.estado_texto_id)

    @admin.display(description="robots.txt")
    def robots(self, obj: LecturaManual) -> str:
        valor = obj.documento_crudo.robots_permitido
        return "no lo permite (aviso)" if valor is False else "—"

    @admin.display(description="")
    def abrir(self, obj: LecturaManual) -> str:
        url = obj.documento_crudo.url or obj.documento_crudo.enlace_agregador
        if not url:
            return "—"
        return format_html('<a href="{}" target="_blank" rel="noopener noreferrer">Abrir nota</a>', url)

    def change_view(self, request: HttpRequest, object_id: str, *args: Any, **kwargs: Any) -> HttpResponse:
        return HttpResponseRedirect(reverse("admin:entorno_lecturamanual_atender", args=[object_id]))

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "<int:pk>/atender/",
                self.admin_site.admin_view(self.atender),
                name="entorno_lecturamanual_atender",
            )
        ]
        return propias + super().get_urls()

    def _siguiente(self, request: HttpRequest, actual: int) -> HttpResponseRedirect:
        pendientes = _orden(LecturaManual.objects.filter(estado_id=casos.PENDIENTE).exclude(pk=actual))
        siguiente = pendientes.values_list("pk", flat=True).first()
        if siguiente is None:
            messages.info(request, "No quedan notas pendientes en la cola")
            return HttpResponseRedirect(reverse("admin:entorno_lecturamanual_changelist"))
        return HttpResponseRedirect(reverse("admin:entorno_lecturamanual_atender", args=[siguiente]))

    def atender(self, request: HttpRequest, pk: int) -> HttpResponse:
        lectura = get_object_or_404(
            LecturaManual.objects.select_related("documento_crudo__medio", "estado", "motivo_tipo"), pk=pk
        )
        repo = RepositorioLecturaManualOrm()
        accion = request.POST.get("accion", "")
        pegar_f = FormularioPegar(
            request.POST if accion.startswith("guardar") else None,
            request.FILES if accion.startswith("guardar") else None,
        )
        cerrar_f = FormularioCerrar(request.POST if accion in ("descartar", "no_recuperable") else None)
        usuario = request.user.pk
        try:
            if accion.startswith("guardar") and pegar_f.is_valid():
                texto = pegar_f.cleaned_data["texto"]
                resultado = casos.pegar(repo, pk, texto, usuario_id=usuario)
                palabras, reemplazos, revisar = resumen_texto(texto, configuracion())
                messages.success(
                    request,
                    f"Guardado: {palabras} palabras; {reemplazos} personas del público reemplazadas y "
                    f"{revisar} nombres por revisar en la captura. Entra al siguiente lote.",
                )
                if resultado.aviso:
                    messages.warning(request, resultado.aviso)
                async_task(FUNCION_PROCESAR, usuario, task_name="procesar_recoleccion")
                if accion == "guardar_siguiente":
                    return self._siguiente(request, pk)
                return HttpResponseRedirect(reverse("admin:entorno_lecturamanual_changelist"))
            if accion in ("descartar", "no_recuperable") and cerrar_f.is_valid():
                estado = casos.DESCARTADA if accion == "descartar" else casos.NO_RECUPERABLE
                casos.cerrar(
                    repo,
                    pk,
                    estado,
                    cerrar_f.cleaned_data["motivo_tipo"].pk,
                    cerrar_f.cleaned_data["motivo"],
                    usuario_id=usuario,
                )
                messages.success(request, "La nota salió de la cola y no vuelve")
                return self._siguiente(request, pk)
        except casos.LecturaInvalida as error:
            messages.error(request, str(error))
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Lectura manual",
            "lectura": lectura,
            "crudo": lectura.documento_crudo,
            "url": lectura.documento_crudo.url or lectura.documento_crudo.enlace_agregador,
            "pegar": pegar_f,
            "cerrar": cerrar_f,
            "pendiente": lectura.estado_id == casos.PENDIENTE,
        }
        return render(request, "admin/entorno/lecturamanual/atender.html", contexto)

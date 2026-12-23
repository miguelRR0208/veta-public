"""Panel de la bandeja de videos y de los archivos propios (E10, sesión 4; UI-11). Diseño aceptado el 9 nov.

**Bandeja de videos:** arriba se pega la URL de un video de YouTube con su tipo, prioridad y actor; el
encabezado muestra la ventana nocturna, lo que hay en cola (videos y audios propios), las horas de audio y las
noches estimadas. La lista trae título, canal (con la marca de medio propio), fecha de publicación, duración,
tipo, prioridad, estado y avance. La ficha permite abrir el video en YouTube (otra pestaña; VETA no lo carga),
transcribir ahora, cancelar, reintentar, descartar con motivo (D-75), cambiar prioridad y modelo y traer los
subtítulos (solo triaje; se ven plegados y nunca pasan a plata).

**Archivos propios:** «Subir archivo» con su ficha obligatoria (medio o canal del catálogo o uno nuevo por
clasificar, fecha, tipo, actor principal, URL de origen opcional y procedencia de D-76, sin nombres). Al
guardar se muestra un resumen. La lista trae la ficha, el formato, el estado y el alta.
"""

from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db.models import Case, IntegerField, QuerySet, Value, When
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import URLPattern, path, reverse
from django.utils import timezone

from veta.entorno.aplicacion import transcribir as casos
from veta.entorno.dominio import archivos as reglas_archivos
from veta.entorno.dominio import transcripcion as reglas
from veta.entorno.dominio.video import hms
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import catalogo_actores

from ..orm.discurso import Medio
from ..orm.recoleccion import ArchivoPropio, VideoCola
from ..orm.repositorio_captura import RepositorioCapturaOrm
from ..orm.repositorio_prensa import RepositorioPrensaOrm
from ..orm.repositorio_transcripcion import RepositorioTranscripcionOrm
from ..tareas import transcripcion as tareas
from ..tareas.recoleccion import configuracion
from ..texto_archivos import ExtractorArchivos

_AVISOS = {
    "transcribir_ahora": "En la cola del transcriptor; empieza al terminar lo que esté en curso",
    "cancelar": "Cancelado: si se estaba transcribiendo, se detiene entre segmentos",
    "reintentar": "Vuelve a la cola de la noche",
}

_ORDEN_ESTADO = Case(
    When(estado_id__in=("descargando", "transcribiendo"), then=Value(0)),
    When(estado_id="pendiente", then=Value(1)),
    When(estado_id__in=("error", "cancelado"), then=Value(2)),
    When(estado_id__in=("transcrito", "listo"), then=Value(3)),
    default=Value(4),
    output_field=IntegerField(),
)


def _dominio(modelo: str) -> list[tuple[str, str]]:
    from django.apps import apps

    m = apps.get_model("plataforma", modelo)
    return list(m.objects.filter(activo=True).order_by("orden", "clave").values_list("clave", "nombre"))


def _opciones(formulario: forms.Form, campo: str, opciones: list[tuple[str, str]]) -> None:
    elegido = formulario.fields[campo]
    if isinstance(elegido, forms.ChoiceField):
        elegido.choices = opciones


def _actores() -> list[tuple[str, str]]:
    return [(a.clave, a.nombre) for a in catalogo_actores.catalogo().values() if a.activo]


def _avance(reanudar: Any, duracion: int | None) -> str:
    hecho = float(reanudar or 0)
    if not hecho:
        return "—"
    if not duracion:
        return hms(hecho)
    return f"{hms(hecho)} de {hms(duracion)} ({min(100, round(hecho / duracion * 100))} %)"


# ------------------------------------------------------------------------------------------- bandeja


class FormularioAlta(forms.Form):
    url = forms.CharField(label="URL de YouTube", max_length=500)
    tipo = forms.ChoiceField(label="Tipo")
    prioridad = forms.ChoiceField(label="Prioridad", initial="media")
    actor = forms.ChoiceField(label="Actor principal", required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _opciones(self, "tipo", _dominio("DomTipoVideo"))
        _opciones(self, "prioridad", _dominio("DomPrioridad"))
        _opciones(self, "actor", [("", "—"), *_actores()])


class FormularioDescarte(forms.Form):
    motivo = forms.ChoiceField(label="Motivo")
    motivo_texto = forms.CharField(label="Detalle (opcional)", max_length=200, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _opciones(self, "motivo", _dominio("DomMotivoDescarteVideo"))


def _modelos_whisper() -> list[tuple[str, str]]:
    p = configuracion().parametros
    return [("", f"Por omisión ({p.modelo_whisper})")] + [(m, m) for m in p.modelos_whisper]


def _transcribir_cola_ahora(request: HttpRequest, regreso: str) -> HttpResponse:
    """C-59: vacía la cola (videos y audios propios) sin esperar la ventana nocturna."""
    if request.method == "POST":
        pedido = casos.pedir_cola_ahora(
            RepositorioTranscripcionOrm(),
            usuario_id=request.user.pk,
            encolar=tareas.encolar_cola_ahora,
            cadena_en_espera=tareas.cadena_en_espera,
        )
        if pedido.encolado:
            messages.success(
                request,
                f"Se empezó a transcribir la cola: {pedido.en_cola} en espera, uno tras otro. El avance se ve"
                " en «Avance» y en cada ficha; «Cancelar» en una ficha la salta y sigue con la siguiente.",
            )
        elif pedido.en_marcha:
            messages.info(
                request,
                f"Ya hay una transcripción en marcha; no hace falta volver a pedirlo ({pedido.en_cola} en"
                " espera). Si se pidió con este botón, sigue sola con lo que quede en la cola.",
            )
        else:
            messages.info(request, "No hay nada en la cola de transcripción.")
    return HttpResponseRedirect(regreso)


class FormularioCambio(forms.Form):
    prioridad = forms.ChoiceField(label="Prioridad")
    modelo = forms.ChoiceField(label="Modelo de transcripción", required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _opciones(self, "prioridad", _dominio("DomPrioridad"))
        _opciones(self, "modelo", _modelos_whisper())


@admin.register(VideoCola)
class VideoColaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    change_list_template = "admin/entorno/videocola/change_list.html"
    list_display = (
        "titulo_v",
        "canal_v",
        "fecha_publicacion",
        "duracion",
        "tipo",
        "prioridad",
        "estado",
        "avance",
    )
    list_filter = ("estado", "tipo", "prioridad", "medio")
    search_fields = ("titulo", "canal", "video_id")
    list_per_page = 50

    def get_queryset(self, request: HttpRequest) -> QuerySet[VideoCola]:
        # Se anota antes de ordenar: el orden usa la anotación `rango` (como la cola de lectura manual).
        return (
            VideoCola.objects.select_related("medio", "estado", "tipo", "prioridad")
            .annotate(rango=_ORDEN_ESTADO)
            .order_by(*self.get_ordering(request))
        )

    def get_ordering(self, request: HttpRequest) -> list[str]:
        return ["rango", "prioridad__orden", "creado_en"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False  # el alta es el formulario de arriba (una URL a la vez)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.display(description="Título")
    def titulo_v(self, obj: VideoCola) -> str:
        return obj.titulo or f"{obj.video_id} (trayendo datos…)"

    @admin.display(description="Canal")
    def canal_v(self, obj: VideoCola) -> str:
        nombre = obj.canal or (obj.medio.nombre if obj.medio else "—")
        return f"{nombre} ★ medio propio" if obj.medio and obj.medio.es_propio else nombre

    @admin.display(description="Duración")
    def duracion(self, obj: VideoCola) -> str:
        return hms(obj.duracion_seg) if obj.duracion_seg else "—"

    @admin.display(description="Avance")
    def avance(self, obj: VideoCola) -> str:
        return _avance(obj.reanudar_desde_seg, obj.duracion_seg)

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        p = configuracion().parametros
        ventana = reglas.Ventana.de(p)
        videos = VideoCola.objects.filter(estado_id__in=("pendiente", "descargando", "transcribiendo"))
        audios = ArchivoPropio.objects.filter(clase="audio", estado_id__in=("pendiente", "transcribiendo"))
        segundos = sum(max((v.duracion_seg or 0) - int(v.reanudar_desde_seg or 0), 0) for v in videos) + sum(
            max((a.duracion_seg or 0) - int(a.reanudar_desde_seg or 0), 0) for a in audios
        )
        minutos = reglas.minutos_estimados(segundos, p)
        contexto = {
            "alta": FormularioAlta(),
            "ventana": f"{p.ventana_inicio} a {p.ventana_fin}",
            "en_cola": videos.count(),
            "audios": audios.select_related("estado"),
            "horas_audio": round(segundos / 3600, 1),
            "noches": reglas.noches_estimadas(minutos, ventana),
            "sin_duracion": audios.filter(duracion_seg__isnull=True).count(),
            "recargar": RepositorioTranscripcionOrm().transcribiendo(),
        }
        return super().changelist_view(request, {**contexto, **(extra_context or {})})

    def change_view(self, request: HttpRequest, object_id: str, *args: Any, **kwargs: Any) -> HttpResponse:
        return HttpResponseRedirect(reverse("admin:entorno_videocola_ficha", args=[object_id]))

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path("agregar/", self.admin_site.admin_view(self.agregar), name="entorno_videocola_agregar"),
            path(
                "transcribir-cola/",
                self.admin_site.admin_view(self.transcribir_cola),
                name="entorno_videocola_transcribir_cola",
            ),
            path("<int:pk>/ficha/", self.admin_site.admin_view(self.ficha), name="entorno_videocola_ficha"),
        ]
        return propias + super().get_urls()

    def transcribir_cola(self, request: HttpRequest) -> HttpResponse:
        return _transcribir_cola_ahora(request, reverse("admin:entorno_videocola_changelist"))

    def agregar(self, request: HttpRequest) -> HttpResponse:
        lista = reverse("admin:entorno_videocola_changelist")
        if request.method != "POST":
            return HttpResponseRedirect(lista)
        f = FormularioAlta(request.POST)
        if not f.is_valid():
            messages.error(request, "Revisa la URL, el tipo y la prioridad")
            return HttpResponseRedirect(lista)
        d = f.cleaned_data
        try:
            casos.agregar_video(
                RepositorioTranscripcionOrm(),
                reglas.EntradaVideo(d["url"], d["tipo"], d["prioridad"], d["actor"] or ""),
                configuracion(),
                usuario_id=request.user.pk,
                encolar_metadatos=tareas.encolar_metadatos,
            )
        except reglas.VideoInvalido as error:
            for e in error.errores:
                messages.error(request, e)
            return HttpResponseRedirect(lista)
        messages.success(
            request, "Video agregado: en unos segundos aparecen su título, canal, fecha y duración"
        )
        return HttpResponseRedirect(lista)

    def ficha(self, request: HttpRequest, pk: int) -> HttpResponse:
        video = get_object_or_404(
            VideoCola.objects.select_related("medio", "estado", "tipo", "prioridad", "actor_principal"), pk=pk
        )
        accion = request.POST.get("accion", "")
        descarte = FormularioDescarte(request.POST if accion == "descartar" else None)
        cambio = FormularioCambio(
            request.POST if accion == "cambiar" else None,
            initial={"prioridad": video.prioridad_id, "modelo": video.modelo},
        )
        repo = RepositorioTranscripcionOrm()
        if request.method == "POST":
            try:
                if accion == "subtitulos":
                    tareas.encolar_subtitulos(pk)
                    messages.success(request, "Se piden los subtítulos (solo para el triaje)")
                elif accion == "descartar":
                    if descarte.is_valid():
                        casos.accion_video(
                            repo,
                            pk,
                            "descartar",
                            configuracion(),
                            usuario_id=request.user.pk,
                            motivo=descarte.cleaned_data["motivo"],
                            motivo_texto=descarte.cleaned_data["motivo_texto"],
                        )
                        messages.success(request, "Video descartado")
                elif accion == "cambiar":
                    if cambio.is_valid():
                        casos.accion_video(
                            repo,
                            pk,
                            "cambiar",
                            configuracion(),
                            usuario_id=request.user.pk,
                            prioridad=cambio.cleaned_data["prioridad"],
                            modelo=cambio.cleaned_data["modelo"],
                        )
                        messages.success(request, "Cambios guardados")
                elif accion in ("transcribir_ahora", "cancelar", "reintentar"):
                    casos.accion_video(
                        repo,
                        pk,
                        accion,
                        configuracion(),
                        usuario_id=request.user.pk,
                        encolar_transcripcion=tareas.encolar_transcripcion,
                    )
                    messages.success(request, _AVISOS[accion])
                return HttpResponseRedirect(reverse("admin:entorno_videocola_ficha", args=[pk]))
            except (reglas.VideoInvalido, reglas.TransicionInvalida) as error:
                messages.error(request, str(error))
        subtitulos = ""
        if video.subtitulos_ruta:
            subtitulos = red.leer_original(video.subtitulos_ruta).decode("utf-8", "replace")
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": video.titulo or video.video_id,
            "video": video,
            "duracion": hms(video.duracion_seg) if video.duracion_seg else "—",
            "avance": _avance(video.reanudar_desde_seg, video.duracion_seg),
            "descarte": descarte,
            "cambio": cambio,
            "subtitulos": subtitulos,
            "puede": {a: video.estado_id in reglas.TRANSICIONES[a][0] for a in reglas.TRANSICIONES},
        }
        return render(request, "admin/entorno/videocola/ficha.html", contexto)


# ------------------------------------------------------------------------------------------ archivos


class FormularioArchivo(forms.Form):
    archivo = forms.FileField(label="Archivo", help_text="mp3, m4a, wav, mp4, pdf, txt o docx")
    medio = forms.ModelChoiceField(
        label="Medio o canal", queryset=Medio.objects.order_by("nombre"), required=False
    )
    medio_nuevo = forms.CharField(
        label="…o uno nuevo", max_length=200, required=False, help_text="Entra «por clasificar»"
    )
    fecha = forms.DateField(label="Fecha", widget=forms.DateInput(attrs={"type": "date"}))
    tipo = forms.ChoiceField(label="Tipo")
    actor = forms.ChoiceField(label="Actor principal")
    url = forms.URLField(label="URL de origen (si existe)", required=False, assume_scheme="https")
    procedencia = forms.ChoiceField(label="De quién se recibió", help_text="Lista cerrada, sin nombres")
    modelo = forms.ChoiceField(
        label="Modelo de transcripción",
        required=False,
        help_text="Solo para audio o video. Uno más grande transcribe mejor (cifras, nombres) y tarda más",
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _opciones(self, "tipo", _dominio("DomTipoVideo"))
        _opciones(self, "modelo", _modelos_whisper())
        _opciones(self, "actor", [("", "—"), *_actores()])
        _opciones(self, "procedencia", [("", "—"), *_dominio("DomProcedenciaArchivo")])


@admin.register(ArchivoPropio)
class ArchivoPropioAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    change_list_template = "admin/entorno/archivopropio/change_list.html"
    list_display = ("titulo", "formato_a", "estado", "avance", "creado_en")
    list_filter = ("estado", "clase", "tipo", "medio")
    search_fields = ("titulo", "doc_id")

    def get_queryset(self, request: HttpRequest) -> QuerySet[ArchivoPropio]:
        return (
            ArchivoPropio.objects.select_related("estado", "medio")
            .annotate(rango=_ORDEN_ESTADO)
            .order_by(*self.get_ordering(request))
        )

    def get_ordering(self, request: HttpRequest) -> list[str]:
        return ["rango", "-creado_en"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False  # se sube con «Subir archivo» (con su ficha)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.display(description="Formato")
    def formato_a(self, obj: ArchivoPropio) -> str:
        propio = " · ★ medio propio" if obj.medio.es_propio else ""
        return f"{obj.formato} ({obj.clase}){propio}"

    @admin.display(description="Avance")
    def avance(self, obj: ArchivoPropio) -> str:
        return _avance(obj.reanudar_desde_seg, obj.duracion_seg) if obj.clase == "audio" else "—"

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        contexto = {"recargar": RepositorioTranscripcionOrm().transcribiendo()}
        return super().changelist_view(request, {**contexto, **(extra_context or {})})

    def change_view(self, request: HttpRequest, object_id: str, *args: Any, **kwargs: Any) -> HttpResponse:
        return HttpResponseRedirect(reverse("admin:entorno_archivopropio_ficha", args=[object_id]))

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path("subir/", self.admin_site.admin_view(self.subir), name="entorno_archivopropio_subir"),
            path(
                "transcribir-cola/",
                self.admin_site.admin_view(self.transcribir_cola),
                name="entorno_archivopropio_transcribir_cola",
            ),
            path(
                "<int:pk>/ficha/", self.admin_site.admin_view(self.ficha), name="entorno_archivopropio_ficha"
            ),
        ]
        return propias + super().get_urls()

    def transcribir_cola(self, request: HttpRequest) -> HttpResponse:
        return _transcribir_cola_ahora(request, reverse("admin:entorno_archivopropio_changelist"))

    def subir(self, request: HttpRequest) -> HttpResponse:
        f = FormularioArchivo(request.POST or None, request.FILES or None)
        if request.method == "POST" and f.is_valid():
            d = f.cleaned_data
            subido = d["archivo"]
            config = configuracion()
            ficha = reglas_archivos.EntradaFicha(
                medio_id=d["medio"].pk if d["medio"] else None,
                medio_nuevo=d["medio_nuevo"],
                fecha=d["fecha"],
                tipo=d["tipo"],
                actor=d["actor"],
                url=d["url"] or "",
                procedencia=d["procedencia"],
                modelo=d["modelo"],
            )
            try:
                r = casos.subir_archivo(
                    RepositorioTranscripcionOrm(),
                    RepositorioPrensaOrm(),
                    ExtractorArchivos(),
                    subido.name,
                    subido.read(),
                    ficha,
                    config,
                    hoy=timezone.localdate(),
                    usuario_id=request.user.pk,
                    armar_lotes=casos_lotes(config, request.user.pk),
                )
            except reglas_archivos.ArchivoInvalido as error:
                for e in error.errores:
                    messages.error(request, e)
            else:
                if r.clase == reglas_archivos.CLASE_AUDIO:
                    modelo = d["modelo"] or f"por omisión ({config.parametros.modelo_whisper})"
                    messages.success(
                        request, f"{r.doc_id}: audio en la cola de transcripción de la noche, modelo {modelo}"
                    )
                else:
                    lotes = f" Entró al lote {', '.join(r.lotes)}." if r.lotes else ""
                    resumen = f"{r.palabras} palabras y {r.nombres_por_revisar} nombres por revisar"
                    messages.success(request, f"{r.doc_id}: texto extraído, {resumen} en la captura.{lotes}")
                return HttpResponseRedirect(reverse("admin:entorno_archivopropio_changelist"))
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Subir archivo propio",
            "formulario": f,
        }
        return render(request, "admin/entorno/archivopropio/subir.html", contexto)

    def ficha(self, request: HttpRequest, pk: int) -> HttpResponse:
        archivo = get_object_or_404(
            ArchivoPropio.objects.select_related("medio", "estado", "tipo", "procedencia", "actor_principal"),
            pk=pk,
        )
        accion = request.POST.get("accion", "")
        if request.method == "POST" and accion == "cambiar_modelo":
            try:
                casos.cambiar_modelo_archivo(
                    RepositorioTranscripcionOrm(),
                    pk,
                    request.POST.get("modelo", ""),
                    configuracion(),
                    usuario_id=request.user.pk,
                )
                messages.success(request, "Modelo guardado")
            except reglas.TransicionInvalida as error:
                messages.error(request, str(error))
            return HttpResponseRedirect(reverse("admin:entorno_archivopropio_ficha", args=[pk]))
        if request.method == "POST" and accion in casos.ACCIONES_ARCHIVO:
            try:
                casos.accion_archivo(
                    RepositorioTranscripcionOrm(),
                    pk,
                    accion,
                    usuario_id=request.user.pk,
                    encolar_transcripcion=tareas.encolar_transcripcion,
                )
                messages.success(request, "Hecho")
            except reglas.TransicionInvalida as error:
                messages.error(request, str(error))
            return HttpResponseRedirect(reverse("admin:entorno_archivopropio_ficha", args=[pk]))
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": archivo.titulo,
            "archivo": archivo,
            "avance": _avance(archivo.reanudar_desde_seg, archivo.duracion_seg),
            "puede": {a: archivo.estado_id in casos.ACCIONES_ARCHIVO[a][0] for a in casos.ACCIONES_ARCHIVO},
            "es_audio": archivo.clase == "audio",
            "modelos": _modelos_whisper(),
            "puede_cambiar_modelo": archivo.clase == "audio" and archivo.estado_id == "pendiente",
        }
        return render(request, "admin/entorno/archivopropio/ficha.html", contexto)


def casos_lotes(config: Any, usuario_id: int | None) -> casos.ArmarLotes:
    from veta.entorno.aplicacion import recolectar

    return recolectar.armar_lotes_con(
        RepositorioCapturaOrm(), config.parametros, timezone.localdate(), usuario_id
    )

"""Panel del operador para bronce (UI-11, carga en el panel; M-08).

- Fuentes: consulta. Se corrigen en el CSV semilla del repositorio, no aquí.
- Conjuntos (E6): se dan de alta y se configura su revisión automática desde aquí (RF-G-11: agregar una
  fuente es configurarla). Lo que identifica al conjunto (fuente, nombre, mecanismo, formato, ritmo) solo se
  escribe al darlo de alta. La configuración se valida por mecanismo, contra los dominios bloqueados y, si se
  permite el conjunto, contra la licencia de su fuente. Cada alta y cada cambio quedan en la bitácora.
- Dominios bloqueados (E6, R1): los que nunca se consultan solos; con bitácora.
- Versiones: consulta. Son inmutables (solo cambia su estado, y lo cambia el sistema).
- «Registrar archivo de la entrada»: el operador elige un archivo de la carpeta de entrada que aún no tiene
  ficha y la llena. El formulario no copia nada: escribe la ficha junto al archivo y la tarea
  `revisar_entrada` lo registra en su siguiente vuelta. Así un paquete de varios GB no pasa por una
  petición web.
"""

import json
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse

from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.dominio.configuracion import validar_configuracion
from veta.ingesta.dominio.entrada import TipoEntrada, clasificar_entrada, nombre_ficha
from veta.ingesta.dominio.ficha import validar_ficha
from veta.ingesta.dominio.filtro import validar_campos_permitidos
from veta.ingesta.dominio.red import normalizar_dominio
from veta.ingesta.dominio.tabular import leer_esquema
from veta.plataforma.aplicacion import operacion as servicios

from ..archivos.almacen import AlmacenEnDisco
from ..archivos.encabezados import LectorEncabezadosArchivo
from ..archivos.metadatos import metadatos_de_paquete
from ..orm.bronce import Conjunto, DominioBloqueado, Fuente, Version
from ..orm.repositorio import RepositorioBronceOrm


class SoloConsulta(admin.ModelAdmin):  # type: ignore[type-arg]
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(Fuente)
class FuenteAdmin(SoloConsulta):
    list_display = ["clave", "siglas", "institucion", "nivel", "confiabilidad", "licencia"]
    list_filter = ["nivel", "confiabilidad"]
    search_fields = ["clave", "siglas", "institucion"]


LICENCIA_POR_VERIFICAR = "por_verificar"
IDENTIDAD = ["fuente", "nombre", "mecanismo", "formato", "ritmo", "nivel_territorial"]
SISTEMA = ["estado_fuente", "proxima_revision"]


def _bitacora(
    accion: str, objeto_tipo: str, objeto_id: int, usuario_id: int | None, campos: list[str]
) -> None:
    servicios.registrar_en_bitacora(
        accion,
        objeto_tipo=objeto_tipo,
        objeto_id=objeto_id,
        usuario_id=usuario_id,
        detalle={"campos": campos},
    )


class FormularioConjunto(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = Conjunto
        fields = [  # los de auditoría los llena save_model
            "fuente",
            "nombre",
            "mecanismo",
            "mecanismos_secundarios",
            "punto_acceso",
            "formato",
            "ritmo",
            "nivel_territorial",
            "nivel_mas_fino",
            "permitido",
            "campos_permitidos",
            "esquema_esperado",
            "requiere_token",
            "revision_activa",
            "configuracion",
            "secreto_token",
            "dias_entre_revisiones",
            "desfase_publicacion_dias",
            "tolerancia_retraso_dias",
            "umbral_cambio_brusco",
            "base_minima_cambio",
            "rupturas",
            "max_intentos",
        ]

    def clean_secreto_token(self) -> str | None:
        valor = (self.cleaned_data.get("secreto_token") or "").strip()
        return valor or None  # vacío = sin token (nulo), nunca texto vacío

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        instancia = self.instance
        mecanismo = getattr(datos.get("mecanismo"), "pk", None) or instancia.mecanismo_id
        fuente = datos.get("fuente") or (instancia.fuente if instancia.fuente_id else None)
        campos = tuple(datos.get("campos_permitidos") or ())
        try:
            validar_campos_permitidos(campos)
        except ValueError as error:
            self.add_error("campos_permitidos", str(error))
        errores = validar_configuracion(
            str(mecanismo),
            datos.get("configuracion"),
            campos_permitidos=campos,
            secreto_token=datos.get("secreto_token") or None,
            bloqueados=DominioBloqueado.objects.filter(activo=True).values_list("dominio", flat=True),
        )
        for mensaje in errores:
            self.add_error("configuracion", mensaje)
        esquema, errores_esquema = leer_esquema(datos.get("esquema_esperado"))
        for mensaje in errores_esquema:
            self.add_error("esquema_esperado", mensaje)
        if esquema is not None and campos:
            fuera = [c for c in esquema.columnas_leidas if c not in campos]
            if fuera:
                self.add_error(
                    "esquema_esperado",
                    "El esquema lee columnas que no están en los campos permitidos: "
                    f"{', '.join(fuera)} (RT-13)",
                )
        if datos.get("permitido") and fuente is not None and fuente.licencia == LICENCIA_POR_VERIFICAR:
            self.add_error(
                "permitido",
                f"La licencia de {fuente.clave} está por verificar: se corrige en fuentes.csv antes de "
                "permitir el conjunto (RT-02, L-16)",
            )
        return datos


@admin.register(Conjunto)
class ConjuntoAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioConjunto
    list_display = [
        "nombre",
        "fuente",
        "mecanismo",
        "ritmo",
        "permitido",
        "revision_activa",
        "estado_fuente",
        "proxima_revision",
    ]
    list_filter = ["permitido", "revision_activa", "mecanismo", "estado_fuente"]
    search_fields = ["nombre", "fuente__clave", "fuente__siglas"]
    actions = ["plantilla_captura"]
    change_list_template = "admin/ingesta/conjunto/lista.html"

    def get_urls(self) -> list[URLPattern]:
        from . import panel_centro

        vista = self.admin_site.admin_view
        propias = [
            path(
                "estado/", vista(lambda r: panel_centro.vista_estado(self, r)), name="ingesta_conjunto_estado"
            ),
            path(
                "estado/<int:conjunto_id>/reintentar/",
                vista(lambda r, conjunto_id: panel_centro.accion_reintentar(self, r, conjunto_id)),
                name="ingesta_conjunto_reintentar",
            ),
            path(
                "estado/<int:conjunto_id>/revisar/",
                vista(lambda r, conjunto_id: panel_centro.accion_revisar(self, r, conjunto_id)),
                name="ingesta_conjunto_revisar",
            ),
        ]
        return propias + super().get_urls()

    @admin.action(description="Descargar la plantilla de captura (M-06)")
    def plantilla_captura(self, request: HttpRequest, consulta: Any) -> HttpResponse | None:
        from .panel_asistidos import descargar_plantilla

        if consulta.count() != 1:
            messages.error(request, "Elige un solo conjunto para descargar su plantilla")
            return None
        return descargar_plantilla(request, consulta.get())

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> list[str]:
        return IDENTIDAD + SISTEMA if obj is not None else SISTEMA

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False  # sus versiones dependen de él; se desactiva o se retira la fuente (sesión 3)

    def save_model(self, request: HttpRequest, obj: Conjunto, form: Any, change: bool) -> None:
        if not change:
            obj.creado_por = request.user.pk
        obj.actualizado_por = request.user.pk
        super().save_model(request, obj, form, change)
        _bitacora(
            "cambio" if change else "alta", "bronce.conjunto", obj.pk, request.user.pk, form.changed_data
        )


class FormularioDominio(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = DominioBloqueado
        fields = ["dominio", "motivo", "activo"]

    def clean_dominio(self) -> str:
        return normalizar_dominio(str(self.cleaned_data["dominio"]))


@admin.register(DominioBloqueado)
class DominioBloqueadoAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioDominio
    list_display = ["dominio", "activo", "motivo"]

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False  # se desactiva, para que quede su historia

    def save_model(self, request: HttpRequest, obj: DominioBloqueado, form: Any, change: bool) -> None:
        super().save_model(request, obj, form, change)
        _bitacora(
            "cambio" if change else "alta",
            "bronce.dominio_bloqueado",
            obj.pk,
            request.user.pk,
            form.changed_data,
        )


def archivos_sin_ficha() -> list[str]:
    entrada = Path(settings.VETA_ENTRADA_DIR)
    if not entrada.is_dir():
        return []
    return sorted(
        p.name
        for p in entrada.iterdir()
        if p.is_file()
        and clasificar_entrada(p.name) is TipoEntrada.ARCHIVO
        and not (entrada / nombre_ficha(p.name)).exists()
    )


class FormularioFicha(forms.Form):
    archivo = forms.ChoiceField(label="Archivo de la carpeta de entrada")
    conjunto = forms.ModelChoiceField(queryset=Conjunto.objects.filter(permitido=True), label="Conjunto")
    version = forms.CharField(
        label="Versión publicada", help_text="Por ejemplo, 2025 o la fecha de modificación"
    )
    licencia = forms.CharField(
        label="Licencia",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        help_text="Si la dejas vacía se usa la licencia de la fuente en el catálogo",
    )
    fecha_obtencion = forms.DateField(label="Fecha de obtención (AAAA-MM-DD)")
    fecha_publicacion = forms.DateField(label="Fecha de publicación", required=False)
    fecha_corte = forms.DateField(label="Fecha de corte de los datos", required=False)
    url_origen = forms.URLField(label="URL de origen", required=False, assume_scheme="https")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        campo = self.fields["archivo"]
        if isinstance(campo, forms.ChoiceField):
            campo.choices = [(n, n) for n in archivos_sin_ficha()]

    def ficha(self, usuario_id: int | None) -> dict[str, str]:
        datos = self.cleaned_data
        conjunto: Conjunto = datos["conjunto"]

        def fecha(nombre: str) -> str:
            return datos[nombre].isoformat() if datos.get(nombre) else ""

        ficha = {
            "fuente": conjunto.fuente.clave,
            "conjunto": conjunto.nombre,
            "version": datos["version"],
            "licencia": datos["licencia"] or conjunto.fuente.licencia,
            "mecanismo": "M-08",
            "fecha_obtencion": fecha("fecha_obtencion"),
            "fecha_publicacion": fecha("fecha_publicacion"),
            "fecha_corte": fecha("fecha_corte"),
            "url_origen": datos.get("url_origen") or "",
        }
        validar_ficha(ficha)  # la misma regla que aplicará la tarea
        return {**ficha, "obtenido_por": f"usuario:{usuario_id}"}


class FormularioSubida(FormularioFicha):
    """Subir el archivo desde el navegador: la misma ficha, sin elegir de la carpeta de entrada."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # La elección de la carpeta de entrada no aplica: el archivo llega en la misma petición.
        self.fields = {
            "archivo": forms.FileField(label="Archivo (ZIP o XLSX)"),
            **{k: v for k, v in self.fields.items() if k != "archivo"},
        }
        conjunto = self.fields["conjunto"]
        if isinstance(conjunto, forms.ModelChoiceField):
            conjunto.queryset = Conjunto.objects.filter(permitido=True, mecanismo_id="M-08")
        self.fields["fecha_obtencion"].initial = date.today
        self.fields["version"].initial = lambda: f"paquete {date.today().isoformat()}"

    def clean_archivo(self) -> Any:
        archivo = self.cleaned_data["archivo"]
        maximo = int(settings.VETA_SUBIDA_MAX_BYTES)
        if archivo.size > maximo:
            raise forms.ValidationError(
                f"El archivo pesa {archivo.size // 1024} KB y supera el máximo de {maximo // 1024} KB; "
                "los archivos grandes se dejan en la carpeta de entrada."
            )
        return archivo


@admin.register(Version)
class VersionAdmin(SoloConsulta):
    list_display = ["conjunto", "nombre_original", "estado", "fecha_obtencion", "bytes", "obtenido_por"]
    list_filter = ["estado", "conjunto"]
    readonly_fields = [f.name for f in Version._meta.fields]
    change_list_template = "admin/ingesta/version/lista.html"
    change_form_template = "admin/ingesta/version/ficha.html"

    def change_view(
        self, request: HttpRequest, object_id: str, form_url: str = "", extra_context: Any = None
    ) -> HttpResponse:
        """UI-11: la ficha de la versión y lo que depende de ella (plata, otros módulos, linaje)."""
        from .panel_centro import contexto_ficha

        version = Version.objects.filter(pk=object_id).first()
        extra = {**(extra_context or {}), **(contexto_ficha(version) if version is not None else {})}
        return super().change_view(request, object_id, form_url, extra)

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path("registrar/", self.admin_site.admin_view(self.registrar), name="ingesta_version_registrar"),
            path("subir/", self.admin_site.admin_view(self.subir), name="ingesta_version_subir"),
        ]
        return propias + super().get_urls()

    def registrar(self, request: HttpRequest) -> HttpResponse:
        inicial: dict[str, str] = {}
        elegido = request.GET.get("archivo", "")
        if request.method != "POST" and elegido in archivos_sin_ficha():
            # E6: el paquete trae sus metadatos (INEGI): se prellena lo que se pudo leer; el operador revisa.
            inicial = {"archivo": elegido, **metadatos_de_paquete(Path(settings.VETA_ENTRADA_DIR) / elegido)}
        formulario = FormularioFicha(request.POST or None, initial=inicial)
        if request.method == "POST" and formulario.is_valid():
            try:
                ficha = formulario.ficha(request.user.pk)
            except ValueError as error:
                formulario.add_error(None, str(error))
            else:
                archivo = formulario.cleaned_data["archivo"]
                destino = Path(settings.VETA_ENTRADA_DIR) / nombre_ficha(archivo)
                destino.write_text(json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8")
                self.message_user(
                    request,
                    f"Ficha guardada para «{archivo}». Se registrará en la siguiente revisión de la entrada.",
                    level=messages.SUCCESS,
                )
                return HttpResponseRedirect(reverse("admin:ingesta_version_changelist"))
        contexto = {
            **self.admin_site.each_context(request),
            "title": "Registrar archivo de la carpeta de entrada",
            "formulario": formulario,
            "sin_archivos": not archivos_sin_ficha(),
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/ingesta/version/registrar.html", contexto)

    def subir(self, request: HttpRequest) -> HttpResponse:
        """Sube un archivo desde el navegador y lo registra al momento, a nombre de quien lo sube (M-08)."""
        formulario = FormularioSubida(request.POST or None, request.FILES or None)
        if request.method == "POST" and formulario.is_valid():
            try:
                ficha = formulario.ficha(request.user.pk)
            except ValueError as error:
                formulario.add_error(None, str(error))
            else:
                obtenido_por = str(ficha.pop("obtenido_por"))
                archivo = formulario.cleaned_data["archivo"]
                with tempfile.TemporaryDirectory() as carpeta:
                    ruta = Path(carpeta) / Path(archivo.name).name
                    with ruta.open("wb") as destino:
                        for trozo in archivo.chunks():
                            destino.write(trozo)
                    resultado = registrar_version(
                        ruta,
                        ficha,
                        obtenido_por=obtenido_por,
                        repo=RepositorioBronceOrm(),
                        almacen=AlmacenEnDisco(Path(settings.VETA_BRONCE_DIR)),
                        lector=LectorEncabezadosArchivo(),
                        transaccion=transaction.atomic,
                    )
                if resultado.estado == "rechazada":
                    motivo = "; ".join(f"{i.regla}: {i.detalle}" for i in resultado.incidencias)
                    self.message_user(
                        request, f"El archivo se rechazó y no se guardó. {motivo}", level=messages.ERROR
                    )
                    return HttpResponseRedirect(reverse("admin:ingesta_version_subir"))
                texto = (
                    "Archivo registrado. El sistema lo procesa solo y, si activaste la opción, sus hallazgos "
                    "entran a tu campaña en borrador."
                    if resultado.estado == "registrada"
                    else "Ese archivo ya estaba registrado: es la misma versión y no se duplicó."
                )
                self.message_user(request, texto, level=messages.SUCCESS)
                return HttpResponseRedirect(reverse("admin:ingesta_version_changelist"))
        contexto = {
            **self.admin_site.each_context(request),
            "title": "Subir paquete",
            "formulario": formulario,
            "maximo_kb": int(settings.VETA_SUBIDA_MAX_BYTES) // 1024,
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/ingesta/version/subir.html", contexto)

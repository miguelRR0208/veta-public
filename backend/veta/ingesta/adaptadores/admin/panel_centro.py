"""Centro de datos en el panel (UI-11, E6 sesión 4; decisiones del 6 nov).

- **Estado de las fuentes** (página propia): una fila por conjunto con su estado, último dato, última revisión
  y su resultado, próxima revisión y fallas; arriba la cola de errores. «Reintentar» saca un conjunto de la
  cola; «Revisar ahora» encola su revisión (solo los que se revisan solos: con permiso y revisión activa).
- **Cuarentena**: cada fila detenida se corrige a mano (se vuelve a validar y, si pasa, entra a plata con la
  marca `corregido_a_mano`), se descarta con un motivo o se reprocesa su versión desde bronce.
- **Ficha y linaje de una versión**: su ficha y lo que depende de ella (plata, datos de otros módulos y lo
  calculado según `operacion.linaje`).

Todo cambio queda en la bitácora. El panel lee y escribe por los casos de uso de ingesta.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django_q.tasks import async_task

from veta.ingesta.aplicacion import cuarentena as casos_cuarentena
from veta.ingesta.aplicacion import linaje, retiro
from veta.ingesta.aplicacion.cuarentena import CuarentenaInvalida
from veta.ingesta.aplicacion.procesar_version import procesadores
from veta.ingesta.aplicacion.revisar_conjuntos import PREFIJO_TAREA, nombre_tarea, reintentar, revisar_ahora
from veta.ingesta.dominio.planificacion import es_automatico
from veta.ingesta.puertos.plata import ProcesadorCorregible
from veta.plataforma.aplicacion import operacion as servicios
from veta.plataforma.aplicacion import tareas as servicio_tareas

from ..orm.bronce import Conjunto, Revision, Version
from ..orm.plata import Cuarentena
from ..orm.repositorio_cuarentena import RepositorioCuarentenaOrm
from ..orm.repositorio_plata import RepositorioPlataOrm
from ..orm.repositorio_retiro import RepositorioRetiroOrm
from ..orm.repositorio_revision import RepositorioRevisionOrm
from ..tareas.procesamiento import reprocesar_version
from ..tareas.revision import FUNCION_REVISAR

DIAS_FALLAS = 30
MAX_ERROR = 160


# ------------------------------------------------------------------------------ estado de las fuentes
@dataclass(frozen=True)
class FilaEstado:
    id: int
    fuente: str
    nombre: str
    mecanismo: str
    estado: str
    estado_nombre: str
    ultimo_dato: date | None
    ultima_revision: datetime | None
    resultado: str | None
    error: str | None
    proxima_revision: date | None
    fallas: int
    intentos: int
    se_revisa_solo: bool
    en_cola: bool


def _corto(texto: str | None) -> str | None:
    if not texto:
        return None
    return texto if len(texto) <= MAX_ERROR else texto[: MAX_ERROR - 1] + "…"


def filas_estado(ahora: datetime) -> list[FilaEstado]:
    tareas = {t.referencia_id: t for t in servicio_tareas.tareas_con_prefijo(PREFIJO_TAREA)}
    ultimas = {
        r.conjunto_id: r for r in Revision.objects.order_by("conjunto_id", "-momento").distinct("conjunto_id")
    }
    datos = {
        v["conjunto_id"]: v["fecha_corte"] or v["fecha_obtencion"].date()
        for v in Version.objects.exclude(estado_id__in=["rechazada_filtro", "retirada"])
        .order_by("conjunto_id", "-fecha_obtencion")
        .distinct("conjunto_id")
        .values("conjunto_id", "fecha_corte", "fecha_obtencion")
    }
    desde = ahora - timedelta(days=DIAS_FALLAS)
    conjuntos = (
        Conjunto.objects.select_related("fuente", "estado_fuente", "mecanismo")
        .annotate(
            fallas=Count(
                "revisiones", filter=Q(revisiones__resultado_id="fallo", revisiones__momento__gte=desde)
            )
        )
        .order_by("fuente__clave", "nombre")
    )
    filas: list[FilaEstado] = []
    for c in conjuntos:
        tarea = tareas.get(c.pk)
        ultima = ultimas.get(c.pk)
        filas.append(
            FilaEstado(
                id=c.pk,
                fuente=c.fuente.clave,
                nombre=c.nombre,
                mecanismo=c.mecanismo_id,
                estado=str(c.estado_fuente_id),
                estado_nombre=str(c.estado_fuente),
                ultimo_dato=datos.get(c.pk),
                ultima_revision=ultima.momento if ultima else None,
                resultado=ultima.resultado_id if ultima else None,
                error=_corto(
                    (tarea.error if tarea and tarea.error else None) or (ultima.error if ultima else None)
                ),
                proxima_revision=c.proxima_revision,
                fallas=c.fallas,
                intentos=tarea.intentos if tarea else 0,
                se_revisa_solo=bool(c.revision_activa and c.permitido and es_automatico(c.mecanismo_id)),
                en_cola=bool(tarea and tarea.en_cola_de_errores),
            )
        )
    return filas


def vista_estado(modelo_admin: admin.ModelAdmin, request: HttpRequest) -> HttpResponse:  # type: ignore[type-arg]
    filas = filas_estado(timezone.now())
    contexto = {
        **modelo_admin.admin_site.each_context(request),
        "title": "Estado de las fuentes",
        "cola": [f for f in filas if f.en_cola],
        "filas": filas,
        "dias_fallas": DIAS_FALLAS,
        "opts": modelo_admin.model._meta,
    }
    return TemplateResponse(request, "admin/ingesta/conjunto/estado.html", contexto)


def _volver_al_estado() -> HttpResponseRedirect:
    return HttpResponseRedirect(reverse("admin:ingesta_conjunto_estado"))


def accion_reintentar(modelo_admin: admin.ModelAdmin, request: HttpRequest, conjunto_id: int) -> HttpResponse:  # type: ignore[type-arg]
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    with transaction.atomic():
        hecho = reintentar(conjunto_id)
        if hecho:
            servicios.registrar_en_bitacora(
                "cambio",
                objeto_tipo="bronce.conjunto",
                objeto_id=conjunto_id,
                usuario_id=request.user.pk,
                detalle={"accion": "reintentar"},
            )
    if hecho:
        modelo_admin.message_user(
            request,
            "Fuera de la cola de errores: el planificador lo revisa en su siguiente vuelta.",
            messages.SUCCESS,
        )
    else:
        modelo_admin.message_user(
            request, "Ese conjunto no tiene una revisión que reintentar.", messages.WARNING
        )
    return _volver_al_estado()


def accion_revisar(modelo_admin: admin.ModelAdmin, request: HttpRequest, conjunto_id: int) -> HttpResponse:  # type: ignore[type-arg]
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    with transaction.atomic():
        encolar = revisar_ahora(conjunto_id, timezone.now(), repo=RepositorioRevisionOrm())
        if encolar:
            servicios.registrar_en_bitacora(
                "revision",
                objeto_tipo="bronce.conjunto",
                objeto_id=conjunto_id,
                usuario_id=request.user.pk,
                detalle={"accion": "revisar_ahora"},
            )
    if not encolar:
        modelo_admin.message_user(
            request,
            "Ese conjunto no se revisa solo (sin permiso, con la revisión apagada o de captura manual).",
            messages.WARNING,
        )
        return _volver_al_estado()
    async_task(FUNCION_REVISAR, conjunto_id, task_name=nombre_tarea(conjunto_id))
    modelo_admin.message_user(
        request, "Revisión encolada; su resultado aparece en esta página.", messages.SUCCESS
    )
    return _volver_al_estado()


# ------------------------------------------------------------------------------------ ficha y linaje
def contexto_ficha(version: Version) -> dict[str, Any]:
    """Ficha de la versión y lo que depende de ella (UI-11)."""
    ids = [version.pk]
    plata = RepositorioRetiroOrm().contar_plata(ids)
    modulos = retiro.contadores.contar(ids)
    calculado = {t: len(v) for t, v in linaje.destinos_de_versiones(ids).items()}
    cargas = list(
        version.cargas.order_by("-inicio").values(
            "pk",
            "estado_id",
            "vigente",
            "filas_leidas",
            "filas_cargadas",
            "filas_detenidas",
            "regla_version",
            "procesador_version",
        )
    )
    return {
        "ficha": sorted((str(k), v) for k, v in (version.ficha or {}).items()),
        "dependientes": [
            ("Plata", sorted((t, n) for t, n in plata.items() if n)),
            ("Otros módulos", sorted(modulos.items())),
            ("Calculado (linaje)", sorted(calculado.items())),
        ],
        "cargas": cargas,
    }


# ---------------------------------------------------------------------------------------- cuarentena
class FormularioDescarte(forms.Form):
    motivo = forms.CharField(label="Motivo", max_length=500, widget=forms.Textarea(attrs={"rows": 2}))


def _corregible(c: Cuarentena) -> bool:
    version = c.validacion.carga.version
    procesador = procesadores.obtener((version.conjunto.fuente.clave, version.conjunto.nombre))
    return isinstance(procesador, ProcesadorCorregible) and c.validacion.fila_origen is not None


@admin.register(Cuarentena)
class CuarentenaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ["pk", "conjunto", "version", "fila", "regla", "detalle", "estado", "creado_en"]
    list_filter = ["estado", "validacion__regla"]
    list_select_related = ["validacion__carga__version__conjunto__fuente", "estado"]
    change_form_template = "admin/ingesta/cuarentena/resolver.html"
    actions = ["reprocesar_versiones"]

    @admin.display(description="conjunto")
    def conjunto(self, obj: Cuarentena) -> str:
        c = obj.validacion.carga.version.conjunto
        return f"{c.fuente.clave} · {c.nombre}"

    @admin.display(description="versión")
    def version(self, obj: Cuarentena) -> int:
        return int(obj.validacion.carga.version_id)

    @admin.display(description="fila")
    def fila(self, obj: Cuarentena) -> int | None:
        return obj.validacion.fila_origen

    @admin.display(description="regla")
    def regla(self, obj: Cuarentena) -> str:
        return str(obj.validacion.regla_id)

    @admin.display(description="detalle")
    def detalle(self, obj: Cuarentena) -> str:
        return obj.validacion.detalle

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.action(description="Reprocesar sus versiones desde bronce")
    def reprocesar_versiones(self, request: HttpRequest, consulta: Any) -> None:
        versiones = sorted(set(consulta.values_list("validacion__carga__version_id", flat=True)))
        resultados = {v: reprocesar_version(v) for v in versiones}
        al_dia = [v for v, e in resultados.items() if e == "al_dia"]
        hechas = {v: e for v, e in resultados.items() if e != "al_dia"}
        if hechas:
            texto = ", ".join(f"{v}: {e}" for v, e in hechas.items())
            self.message_user(request, f"Versiones reprocesadas: {texto}.", messages.SUCCESS)
        if al_dia:
            self.message_user(
                request,
                f"Sin cambios en {', '.join(map(str, al_dia))}: su carga ya es de las reglas y el procesador "
                "vigentes. Corrige el esquema del conjunto o registra una versión nueva, o corrige a mano.",
                messages.WARNING,
            )

    def change_view(
        self, request: HttpRequest, object_id: str, form_url: str = "", extra_context: Any = None
    ) -> HttpResponse:
        c = (
            Cuarentena.objects.select_related("validacion__carga__version__conjunto__fuente", "estado")
            .filter(pk=object_id)
            .first()
        )
        if c is None:
            return HttpResponseRedirect(reverse("admin:ingesta_cuarentena_changelist"))
        registro = {str(k): "" if v is None else str(v) for k, v in (c.registro_original or {}).items()}
        descarte = FormularioDescarte(request.POST if request.POST.get("accion") == "descartar" else None)
        incidencias: list[Any] = []
        if request.method == "POST" and c.estado_id == "pendiente":
            respuesta = self._resolver(request, c, registro, descarte, incidencias)
            if respuesta is not None:
                return respuesta
        contexto = {
            **self.admin_site.each_context(request),
            "title": f"Fila en cuarentena {c.pk}",
            "c": c,
            "registro": [
                (k, request.POST.get(f"campo:{k}", v) if request.method == "POST" else v)
                for k, v in registro.items()
            ],
            "corregible": _corregible(c),
            "pendiente": c.estado_id == "pendiente",
            "descarte": descarte,
            "incidencias": incidencias,
            "opts": self.model._meta,
            "original": c,
        }
        return TemplateResponse(request, self.change_form_template, contexto)

    def _resolver(
        self,
        request: HttpRequest,
        c: Cuarentena,
        registro: dict[str, str],
        descarte: FormularioDescarte,
        incidencias: list[Any],
    ) -> HttpResponse | None:
        accion = request.POST.get("accion")
        try:
            if accion == "descartar":
                if not descarte.is_valid():
                    return None
                casos_cuarentena.descartar(
                    c.pk,
                    descarte.cleaned_data["motivo"],
                    usuario_id=request.user.pk,
                    ahora=timezone.now(),
                    repo=RepositorioCuarentenaOrm(),
                    transaccion=transaction.atomic,
                )
                self.message_user(request, "Fila descartada.", messages.SUCCESS)
                return HttpResponseRedirect(reverse("admin:ingesta_cuarentena_changelist"))
            if accion == "corregir":
                correccion = {k: request.POST.get(f"campo:{k}", v) for k, v in registro.items()}
                incidencias += casos_cuarentena.corregir(
                    c.pk,
                    correccion,
                    usuario_id=request.user.pk,
                    ahora=timezone.now(),
                    repo=RepositorioCuarentenaOrm(),
                    plata=RepositorioPlataOrm(),
                    procesadores=procesadores,
                    transaccion=transaction.atomic,
                )
                if not incidencias:
                    self.message_user(
                        request,
                        "Corregida: la fila pasó a plata con la marca «corregido a mano».",
                        messages.SUCCESS,
                    )
                    return HttpResponseRedirect(reverse("admin:ingesta_cuarentena_changelist"))
                self.message_user(
                    request,
                    "La corrección no pasó las reglas; la fila sigue en la cuarentena.",
                    messages.ERROR,
                )
                return None
            if accion == "reprocesar":
                estado = reprocesar_version(int(c.validacion.carga.version_id))
                nivel = messages.WARNING if estado == "al_dia" else messages.SUCCESS
                texto = (
                    "Sin cambios: la carga ya es de las reglas y el procesador vigentes."
                    if estado == "al_dia"
                    else f"Versión reprocesada: {estado}."
                )
                self.message_user(request, texto, nivel)
                return HttpResponseRedirect(reverse("admin:ingesta_cuarentena_changelist"))
        except CuarentenaInvalida as error:
            self.message_user(request, str(error), messages.ERROR)
        return None

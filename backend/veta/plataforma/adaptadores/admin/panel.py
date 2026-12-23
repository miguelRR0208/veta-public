"""Panel del operador (UI-02 mínima y UI-13): alta de campaña y miembros, bitácora de solo lectura.

El alta de campaña pasa por el caso de uso crear_campana (valida el dominio, reserva el id, fija el
contexto de seguridad, agrega al operador como miembro y deja la bitácora). Los cambios posteriores solo
son posibles en la campaña activa (acción «Usar como campaña activa»); las demás se ven en solo lectura,
porque la seguridad por fila impide escribir en ellas.
"""

from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect

from veta.plataforma.adaptadores.orm.actor import Actor as ActorOrm
from veta.plataforma.adaptadores.orm.actores_repo import RepositorioActoresOrm
from veta.plataforma.adaptadores.orm.campana import Campana, CampanaActor, Miembro
from veta.plataforma.adaptadores.orm.campanas_repo import RepositorioCampanasOrm
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.adaptadores.orm.seguridad import fijar_contexto
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.plataforma.adaptadores.web.usuario import id_de_usuario
from veta.plataforma.aplicacion.actores import asignar_papel
from veta.plataforma.aplicacion.campanas import crear_campana, elegir_campana_activa
from veta.plataforma.dominio.actor import PapelInvalido
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.dominio.campana import Campana as CampanaDominio
from veta.plataforma.dominio.campana import CampanaInvalida, CampanaNoExclusiva, Eleccion, SinAccesoACampana

from .comun import campo_modelo, es_la_activa
from .panel_actores import CampanaActorEnLinea, guardar_papeles


def datos_de_formulario(datos: dict[str, Any]) -> dict[str, Any]:
    """Traduce el formulario del panel a los datos del caso de uso (y valida el dominio)."""
    eleccion = Eleccion(
        cargo=datos["cargo"].pk,
        cve_ent=datos["cve_ent"],
        anio=datos["anio_eleccion"],
        demarcacion=datos.get("demarcacion_clave") or None,
    )
    return {
        "nombre": datos["nombre"],
        "eleccion": eleccion,
        "etapa": datos["etapa"].pk,
        "estado": datos["estado"].pk,
        "candidato_actor_id": datos["candidato_actor"].pk if datos.get("candidato_actor") else None,
        "partido_actor_id": datos["partido_actor"].pk if datos.get("partido_actor") else None,
        "inicio_contrato": datos.get("inicio_contrato"),
        "fin_contrato": datos.get("fin_contrato"),
        "plazo_retencion_dias": datos.get("plazo_retencion_dias"),
    }


class FormularioCampana(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = Campana
        fields = [
            "nombre",
            "cargo",
            "cve_ent",
            "demarcacion_clave",
            "anio_eleccion",
            "etapa",
            "estado",
            "inicio_contrato",
            "fin_contrato",
            "plazo_retencion_dias",
            "candidato_actor",
            "partido_actor",
            "recibe_hallazgos_del_paquete",
        ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # La opción solo se cambia en una campaña que ya existe: al crearla se usa el valor por defecto.
        if not self.instance.pk:
            self.fields.pop("recibe_hallazgos_del_paquete", None)
        elif (
            "recibe_hallazgos_del_paquete" in self.fields
        ):  # una campaña que no es la activa va en solo lectura
            opcion = self.fields["recibe_hallazgos_del_paquete"]
            opcion.label = "Recibir los hallazgos del paquete de discurso"
            opcion.help_text = (
                "Al llegar un paquete que subas, sus hallazgos entran solos a esta campaña, en borrador."
            )
        if (
            "candidato_actor" not in self.fields
        ):  # campaña que no es la activa: el panel la muestra en solo lectura
            return
        candidato = campo_modelo(self, "candidato_actor")
        partido = campo_modelo(self, "partido_actor")
        candidato.required = partido.required = True
        candidato.label = "Candidato"
        partido.label = "Partido o coalición"
        partido.help_text = (
            "Se puede cambiar cuando cambie la alianza; las coaliciones se crean en «Actores»."
        )
        candidato.queryset = ActorOrm.objects.filter(tipo_id="contendiente", activo=True)
        partido.queryset = ActorOrm.objects.filter(tipo_id="partido_coalicion", activo=True)
        if self.instance.pk and self.instance.candidato_actor_id:
            # El candidato se fija al crear la campaña; cambiarlo es crear otra campaña.
            candidato.queryset = ActorOrm.objects.filter(pk=self.instance.candidato_actor_id)
            candidato.disabled = True
        if self.instance.pk and self.instance.partido_actor_id:  # el retirado sigue visible en su campaña
            partido.queryset = partido.queryset | ActorOrm.objects.filter(pk=self.instance.partido_actor_id)

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        if not self.errors:
            try:
                CampanaDominio(id=None, **datos_de_formulario(datos))
            except CampanaInvalida as error:
                raise forms.ValidationError(str(error)) from error
        return datos


class MiembroEnLinea(admin.TabularInline):  # type: ignore[type-arg]
    model = Miembro
    extra = 0
    fields = ["usuario", "rol", "activo"]

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return (obj is None or es_la_activa(request, obj)) and super().has_add_permission(request, obj)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return (obj is None or es_la_activa(request, obj)) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return (obj is None or es_la_activa(request, obj)) and super().has_delete_permission(request, obj)


class _ExclusividadViolada(Exception):
    def __init__(self, error: CampanaNoExclusiva) -> None:
        super().__init__(str(error))


@admin.register(Campana)
class CampanaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioCampana
    inlines = [MiembroEnLinea, CampanaActorEnLinea]
    list_display = ["nombre", "cargo", "cve_ent", "anio_eleccion", "etapa", "estado"]
    list_filter = ["estado", "etapa", "cargo"]
    actions = ["usar_como_activa"]

    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        campos = list(super().get_fields(request, obj))
        # La opción de recibir los hallazgos del paquete solo se cambia en una campaña que ya existe.
        return campos if obj is not None else [c for c in campos if c != "recibe_hallazgos_del_paquete"]

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return (obj is None or es_la_activa(request, obj)) and super().has_change_permission(request, obj)

    @admin.action(description="Usar como campaña activa")
    def usar_como_activa(self, request: HttpRequest, queryset: Any) -> None:
        if queryset.count() != 1:
            self.message_user(request, "Elige una sola campaña para activarla.", level=messages.ERROR)
            return
        campana = queryset.get()
        try:
            elegir_campana_activa(
                id_de_usuario(request),
                campana.pk,
                repo=RepositorioCampanasOrm(),
                bitacora=BitacoraRepo(),
                fijar_contexto=fijar_contexto,
            )
        except SinAccesoACampana:
            self.message_user(request, "No tienes acceso a esa campaña.", level=messages.ERROR)
            return
        request.session[CLAVE_SESION_CAMPANA] = campana.pk
        self.message_user(request, f"«{campana.nombre}» ahora es la campaña activa.", level=messages.SUCCESS)

    def save_model(self, request: HttpRequest, obj: Campana, form: Any, change: bool) -> None:
        if change:
            super().save_model(request, obj, form, change)
            self._despues_de_editar(request, obj, form)
            return
        try:
            nuevo = crear_campana(
                datos_de_formulario(form.cleaned_data),
                operador_id=id_de_usuario(request),
                repo=RepositorioCampanasOrm(),
                actores=RepositorioActoresOrm(),
                bitacora=BitacoraRepo(),
                fijar_contexto=fijar_contexto,
                transaccion=transaction.atomic,
            )
        except CampanaNoExclusiva as error:
            raise _ExclusividadViolada(error) from error
        obj.pk = nuevo
        obj._state.adding = False
        obj._state.db = "default"

    def _despues_de_editar(self, request: HttpRequest, obj: Campana, form: Any) -> None:
        """Bitácora del cambio de partido o coalición; completa el candidato de una campaña anterior a E2."""
        usuario = id_de_usuario(request)
        if "partido_actor" in form.changed_data:
            antes = (
                ActorOrm.objects.filter(pk=form.initial.get("partido_actor"))
                .values_list("clave", flat=True)
                .first()
            )
            BitacoraRepo().registrar(
                EntradaBitacora(
                    accion="configuracion",
                    objeto_tipo="campana",
                    objeto_id=obj.pk,
                    campana_id=obj.pk,
                    usuario_id=usuario,
                    detalle={
                        "partido": {
                            "antes": antes,
                            "despues": obj.partido_actor.clave if obj.partido_actor else None,
                        }
                    },
                )
            )
        if "candidato_actor" in form.changed_data and obj.candidato_actor_id:  # campaña anterior a E2
            try:
                asignar_papel(
                    obj.pk,
                    obj.candidato_actor_id,
                    "candidato",
                    usuario_id=usuario,
                    repo=RepositorioActoresOrm(),
                    bitacora=BitacoraRepo(),
                    transaccion=transaction.atomic,
                )
            except PapelInvalido as error:
                self.message_user(request, str(error), level=messages.ERROR)

    def save_formset(self, request: HttpRequest, form: Any, formset: Any, change: bool) -> None:
        if formset.model is CampanaActor:
            guardar_papeles(request, form.instance.pk, formset)
            return
        super().save_formset(request, form, formset, change)

    def add_view(self, request: HttpRequest, form_url: str = "", extra_context: Any = None) -> HttpResponse:
        try:
            return super().add_view(request, form_url, extra_context)
        except _ExclusividadViolada as error:
            self.message_user(request, str(error), level=messages.ERROR)
            return HttpResponseRedirect(request.path)


@admin.register(BitacoraOrm)
class BitacoraAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Consulta de la bitácora (UI-13). Nadie la modifica: ni desde aquí ni con el rol de la aplicación."""

    list_display = ["momento", "accion", "objeto_tipo", "objeto_id", "campana_id", "usuario_id"]
    list_filter = ["accion", "objeto_tipo"]
    date_hierarchy = "momento"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

"""Panel de actores (RF-G-05): dar de alta, editar y retirar actores y armar alianzas, sin programar.

Decisión del 3 nov 2026: quién contiende y qué alianzas existen cambia casi a diario, así que se edita aquí.
- Retirar un actor es quitar la marca «activo»: nunca se borra (sus afirmaciones y encuestas quedan).
- La clave no cambia una vez creado el actor.
- Una alianza es un actor de tipo «partido o coalición» al que otros partidos se integran con fecha de
  inicio y de fin (vínculos). Cerrar un vínculo no borra el historial.
- Todo pasa por los casos de uso de aplicación/actores.py, que dejan la bitácora (RT-07).
"""

from collections.abc import Mapping
from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpRequest

from veta.plataforma.adaptadores.orm.actor import Actor as ActorOrm
from veta.plataforma.adaptadores.orm.actor import ActorVinculo
from veta.plataforma.adaptadores.orm.actores_repo import RepositorioActoresOrm
from veta.plataforma.adaptadores.orm.campana import CampanaActor
from veta.plataforma.adaptadores.orm.catalogos import DomRolActor, DomTipoActor
from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.adaptadores.web.usuario import id_de_usuario
from veta.plataforma.aplicacion import configuracion
from veta.plataforma.aplicacion.actores import (
    agregar_vinculo,
    asignar_papel,
    cerrar_vinculo,
    crear_actor,
    editar_actor,
    retirar_papel,
)
from veta.plataforma.dominio.actor import (
    Actor,
    ActorEnUso,
    ActorInvalido,
    ActorNoEncontrado,
    PapelInvalido,
    Vinculo,
    VinculoInvalido,
    VinculoTraslapado,
    se_traslapan,
    validar_papel,
    validar_vinculo,
)

from .comun import campo_modelo, es_la_activa


def _sin_guardado_del_orm(formset: Any) -> None:
    """El panel arma el mensaje de cambios con atributos que llena `formset.save()`; aquí se guarda por
    los casos de uso (que ya dejan su propia bitácora), así que se declaran vacíos."""
    formset.new_objects = []
    formset.changed_objects = []
    formset.deleted_objects = []


def _casos(request: HttpRequest) -> dict[str, Any]:
    return {
        "usuario_id": id_de_usuario(request),
        "repo": RepositorioActoresOrm(),
        "bitacora": BitacoraRepo(),
        "transaccion": transaction.atomic,
    }


def _casos_de_papel(request: HttpRequest) -> dict[str, Any]:
    """Como `_casos`, más el aviso de C-21: dar o retirar un papel crea una versión nueva de la configuración,
    que publica `campana.configuracion_cambiada` y rehace la cobertura sin pasos manuales."""
    usuario = id_de_usuario(request)

    def al_cambiar(campana_id: int, detalle: Mapping[str, Any]) -> None:
        configuracion.nueva_version(campana_id, motivo="actores", usuario_id=usuario, detalle=dict(detalle))

    return {**_casos(request), "al_cambiar": al_cambiar}


class CampoLineas(forms.CharField):
    """Un valor por línea (los patrones de búsqueda de un actor)."""

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("widget", forms.Textarea(attrs={"rows": 4}))
        super().__init__(**kwargs)

    def prepare_value(self, value: Any) -> Any:
        return "\n".join(value) if isinstance(value, (list, tuple)) else value

    def to_python(self, value: Any) -> Any:
        texto = super().to_python(value)
        return [linea.strip() for linea in (texto or "").splitlines() if linea.strip()]

    def validate(self, value: Any) -> None:
        pass  # una lista vacía es válida


class FormularioActor(forms.ModelForm):  # type: ignore[type-arg]
    patrones_busqueda = CampoLineas(
        required=False,
        label="Patrones de búsqueda",
        help_text="Uno por línea; son expresiones regulares para detectar menciones (se usan desde E9).",
    )

    class Meta:
        model = ActorOrm
        fields = ["clave", "nombre", "tipo", "patrones_busqueda", "activo", "notas"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        tipo = campo_modelo(self, "tipo")
        tipo.queryset = DomTipoActor.objects.filter(activo=True)
        if self.instance.pk:
            self.fields["clave"].disabled = True  # la clave no cambia

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        if self.errors:
            return datos
        try:
            actor = Actor(
                clave=datos["clave"],
                nombre=datos["nombre"],
                tipo=datos["tipo"].pk,
                patrones=tuple(datos.get("patrones_busqueda") or ()),
                activo=datos.get("activo", False),
                notas=datos.get("notas") or "",
            )
        except ActorInvalido as error:
            raise forms.ValidationError(str(error)) from error
        repo = RepositorioActoresOrm()
        se_retira = bool(self.instance.pk and self.instance.activo and not actor.activo)
        if se_retira and repo.campanas_activas_con_candidato(self.instance.pk):
            raise forms.ValidationError(
                f"{actor.clave} es el candidato de una campaña activa: "
                "cámbiala o ciérrala antes de retirarlo."
            )
        cambia_tipo = bool(self.instance.pk and actor.tipo != self.instance.tipo_id)
        if cambia_tipo and repo.tiene_relaciones(self.instance.pk):
            raise forms.ValidationError(
                "El tipo no cambia mientras el actor tenga vínculos o papeles en campañas."
            )
        self.cleaned_data["_actor"] = actor
        return datos


class FormularioVinculo(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = ActorVinculo
        fields = ["tipo", "vinculado", "desde", "hasta"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        vinculado = campo_modelo(self, "vinculado")
        vinculado.queryset = ActorOrm.objects.filter(activo=True)
        if self.instance.pk:  # de un vínculo ya registrado solo se puede cerrar la fecha de fin
            for campo in ("tipo", "vinculado", "desde"):
                self.fields[campo].disabled = True

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        if self.errors or not datos.get("vinculado") or not datos.get("tipo"):
            return datos
        if self.instance.pk:
            if datos.get("hasta") and self.instance.desde and datos["hasta"] < self.instance.desde:
                raise forms.ValidationError("La fecha de fin no puede ser anterior a la de inicio.")
            return datos
        if not self.instance.actor_id:
            return datos  # actor nuevo: el vínculo se valida al guardarlo
        repo = RepositorioActoresOrm()
        actor = repo.por_id(self.instance.actor_id)
        try:
            vinculo = Vinculo(
                self.instance.actor_id,
                datos["vinculado"].pk,
                datos["tipo"].pk,
                datos.get("desde"),
                datos.get("hasta"),
            )
            if actor is not None:
                validar_vinculo(vinculo, actor.actor.tipo, datos["vinculado"].tipo_id)
        except VinculoInvalido as error:
            raise forms.ValidationError(str(error)) from error
        if any(se_traslapan(e.vinculo, vinculo) for e in repo.vinculos_de(self.instance.actor_id)):
            raise forms.ValidationError(
                "Ya hay un vínculo igual en fechas que se cruzan; cierra el anterior con su fecha de fin."
            )
        return datos


class VinculoEnLinea(admin.TabularInline):  # type: ignore[type-arg]
    model = ActorVinculo
    fk_name = "actor"
    form = FormularioVinculo
    extra = 0
    fields = ["tipo", "vinculado", "desde", "hasta"]
    verbose_name = "alianza o pertenencia"
    verbose_name_plural = "Alianzas y pertenencia a partidos (con fecha de inicio y de fin)"

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False  # los vínculos no se borran: se cierran con fecha de fin


@admin.register(ActorOrm)
class ActorAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    form = FormularioActor
    inlines = [VinculoEnLinea]
    list_display = ["clave", "nombre", "tipo", "activo"]
    list_filter = ["tipo", "activo"]
    search_fields = ["clave", "nombre"]
    ordering = ["clave"]

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False  # retirar = quitar la marca «activo»; los hechos pasados siguen apuntando al actor

    def save_model(self, request: HttpRequest, obj: ActorOrm, form: Any, change: bool) -> None:
        actor: Actor = form.cleaned_data["_actor"]
        if change:
            try:
                editar_actor(obj.pk, actor, **_casos(request))
            except (ActorEnUso, ActorInvalido) as error:  # carrera con otra edición
                self.message_user(request, str(error), level=messages.ERROR)
            obj.refresh_from_db()
            return
        obj.pk = crear_actor(actor, **_casos(request))
        obj._state.adding = False
        obj._state.db = "default"
        obj.refresh_from_db()

    def save_formset(self, request: HttpRequest, form: Any, formset: Any, change: bool) -> None:
        if formset.model is not ActorVinculo:
            super().save_formset(request, form, formset, change)
            return
        _sin_guardado_del_orm(formset)
        for f in formset.forms:
            if not f.has_changed() or not f.cleaned_data:
                continue
            try:
                if f.instance.pk:
                    if f.cleaned_data.get("hasta") and f.cleaned_data["hasta"] != f.initial.get("hasta"):
                        cerrar_vinculo(f.instance.pk, f.cleaned_data["hasta"], **_casos(request))
                else:
                    agregar_vinculo(
                        Vinculo(
                            actor_id=form.instance.pk,
                            vinculado_id=f.cleaned_data["vinculado"].pk,
                            tipo=f.cleaned_data["tipo"].pk,
                            desde=f.cleaned_data.get("desde"),
                            hasta=f.cleaned_data.get("hasta"),
                        ),
                        **_casos(request),
                    )
            except (VinculoInvalido, VinculoTraslapado, ActorNoEncontrado) as error:
                self.message_user(request, f"No se guardó el vínculo: {error}", level=messages.ERROR)


# --- Papel de los actores en la campaña (inline de la campaña)


class FormularioCampanaActor(forms.ModelForm):  # type: ignore[type-arg]
    class Meta:
        model = CampanaActor
        fields = ["actor", "rol", "activo"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        actor, rol = campo_modelo(self, "actor"), campo_modelo(self, "rol")
        actor.queryset = ActorOrm.objects.filter(activo=True)
        rol.queryset = DomRolActor.objects.exclude(pk="candidato")
        if self.instance.pk:
            self.fields["actor"].disabled = True
            if self.instance.rol_id == "candidato":  # el candidato se fija al crear la campaña
                for campo in self.fields.values():
                    campo.disabled = True

    def clean(self) -> dict[str, Any]:
        datos = super().clean() or {}
        if self.errors or not datos.get("actor") or not datos.get("rol"):
            return datos
        try:
            validar_papel(datos["rol"].pk, datos["actor"].tipo_id)
        except PapelInvalido as error:
            raise forms.ValidationError(str(error)) from error
        return datos


class CampanaActorEnLinea(admin.TabularInline):  # type: ignore[type-arg]
    model = CampanaActor
    form = FormularioCampanaActor
    extra = 0
    fields = ["actor", "rol", "activo"]
    verbose_name = "actor de la campaña"
    verbose_name_plural = "Rivales y referentes de esta campaña (quitar la marca «activo» es retirarlo)"

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return (obj is None or es_la_activa(request, obj)) and super().has_add_permission(request, obj)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return (obj is None or es_la_activa(request, obj)) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False  # retirar = quitar la marca «activo»


def guardar_papeles(request: HttpRequest, campana_id: int, formset: Any) -> None:
    """Aplica el formset de papeles por los casos de uso (bitácora incluida)."""
    _sin_guardado_del_orm(formset)
    for f in formset.forms:
        if not f.has_changed() or not f.cleaned_data or not f.cleaned_data.get("actor"):
            continue
        actor_id = f.cleaned_data["actor"].pk
        try:
            if f.cleaned_data.get("activo", True):
                asignar_papel(campana_id, actor_id, f.cleaned_data["rol"].pk, **_casos_de_papel(request))
            else:
                retirar_papel(campana_id, actor_id, **_casos_de_papel(request))
        except PapelInvalido as error:
            messages.error(request, str(error))

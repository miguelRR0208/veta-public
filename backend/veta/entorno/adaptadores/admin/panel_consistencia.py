"""Panel de la trayectoria capturada a mano (IC-06), sus pistas y la consistencia marcada (E8, sesión
5).

- «Registrar trayectoria»: un registro con su fuente oficial o una pista ligada a la afirmación de la que
  sale.
- «Poner la fuente oficial»: completa una pista capturada en VETA.
- En afirmaciones: «Posturas que se contradicen» (elige dos del mismo actor) y «Contrastar con el registro
  oficial» (elige una y luego sus registros). Las dos crean un hallazgo `inconsistencia` en borrador en las
  campañas activas del operador (R7): se revisa en la bandeja.
"""

from typing import Any

from django import forms
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from veta.entorno.aplicacion import trayectoria_manual as casos
from veta.entorno.aplicacion.captura import EstadoNoPermitido, NoEncontrado
from veta.entorno.dominio.trayectoria_manual import CapturaInvalida, EntradaTrayectoria

from ..orm.discurso import Trayectoria
from ..orm.repositorio_trayectoria_manual import RepositorioTrayectoriaManualOrm

MAX_REGISTROS = 200  # filas por página al contrastar (la LXII trae 647 votaciones: se busca por texto)


def _opciones(modelo: str, vacia: bool = False) -> list[tuple[str, str]]:
    from django.apps import apps

    filas = list(apps.get_model("plataforma", modelo).objects.values_list("clave", "nombre"))
    return ([("", "—")] if vacia else []) + filas


class FormularioTrayectoria(forms.Form):
    actor = forms.ChoiceField()
    fecha = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    tipo = forms.ChoiceField()
    descripcion = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))
    fuente_oficial_url = forms.CharField(required=False, label="Fuente oficial (URL)")
    pista_de = forms.CharField(required=False, label="Pista: afirmación de la que sale (si no hay fuente)")
    autoria = forms.ChoiceField(required=False)
    sentido_voto = forms.ChoiceField(required=False)
    resultado = forms.CharField(required=False)
    notas = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        from django.apps import apps

        actor = apps.get_model("plataforma", "Actor")
        self.fields["actor"].choices = list(actor.objects.order_by("nombre").values_list("clave", "nombre"))  # type: ignore[attr-defined]
        self.fields["tipo"].choices = _opciones("DomTipoTrayectoria")  # type: ignore[attr-defined]
        self.fields["autoria"].choices = _opciones("DomAutoria", vacia=True)  # type: ignore[attr-defined]
        self.fields["sentido_voto"].choices = _opciones("DomSentidoVoto", vacia=True)  # type: ignore[attr-defined]

    def entrada(self) -> EntradaTrayectoria:
        d = self.cleaned_data
        return EntradaTrayectoria(
            actor=d["actor"],
            fecha=d["fecha"],
            tipo=d["tipo"],
            descripcion=d["descripcion"],
            fuente_oficial_url=d["fuente_oficial_url"] or "",
            autoria=d["autoria"] or None,
            resultado=d["resultado"] or "",
            sentido_voto=d["sentido_voto"] or None,
            pista_de=(d["pista_de"] or "").strip() or None,
            notas=d["notas"] or "",
        )


class FormularioFuente(forms.Form):
    fuente_oficial_url = forms.CharField(label="Fuente oficial (URL)")


def _obtenido_por(request: HttpRequest) -> str:
    return f"usuario:{request.user.pk}"


def _contexto(admin: Any, request: HttpRequest, titulo: str, **otros: Any) -> dict[str, Any]:
    return {**admin.admin_site.each_context(request), "opts": admin.model._meta, "title": titulo, **otros}


def vista_registrar(admin: Any, request: HttpRequest) -> HttpResponse:
    formulario = FormularioTrayectoria(
        request.POST or None, initial={"pista_de": request.GET.get("pista_de", "")}
    )
    if request.method == "POST" and formulario.is_valid():
        try:
            with transaction.atomic():
                registro_id = casos.registrar(
                    RepositorioTrayectoriaManualOrm(),
                    formulario.entrada(),
                    usuario_id=request.user.pk,
                    obtenido_por=_obtenido_por(request),
                    hoy=timezone.localdate(),
                )
        except CapturaInvalida as e:
            for error in e.errores:
                formulario.add_error(None, error)
        else:
            messages.success(request, f"Se registró {registro_id}.")
            return HttpResponseRedirect(reverse("admin:entorno_trayectoria_changelist"))
    contexto = _contexto(
        admin, request, "Registrar trayectoria (IC-06)", formulario=formulario,
        ayuda=(
            "Con la URL de una fuente oficial (Senado, Congreso local, cabildo, Periódico Oficial) el "
            "registro entra verificado. Sin fuente es una pista: di de qué afirmación sale; no cuenta como "
            "trayectoria oficial hasta que se le ponga su fuente."
        ),
    )  # fmt: skip
    return render(request, "admin/entorno/trayectoria/formulario.html", contexto)


def vista_fuente(admin: Any, request: HttpRequest, registro_id: str) -> HttpResponse:
    formulario = FormularioFuente(request.POST or None)
    if request.method == "POST" and formulario.is_valid():
        try:
            with transaction.atomic():
                casos.poner_fuente(
                    RepositorioTrayectoriaManualOrm(),
                    registro_id,
                    formulario.cleaned_data["fuente_oficial_url"],
                    usuario_id=request.user.pk,
                    obtenido_por=_obtenido_por(request),
                )
        except (CapturaInvalida, EstadoNoPermitido, NoEncontrado) as e:
            for error in getattr(e, "errores", [str(e)]):
                formulario.add_error(None, error)
        else:
            messages.success(request, f"{registro_id} ya tiene su fuente oficial: cuenta como verificado.")
            return HttpResponseRedirect(reverse("admin:entorno_trayectoria_changelist"))
    contexto = _contexto(admin, request, f"Fuente oficial de {registro_id}", formulario=formulario, ayuda="")
    return render(request, "admin/entorno/trayectoria/formulario.html", contexto)


AVISO_MARCA = (
    "Marca registrada: el hallazgo de inconsistencia aparece en borrador en la bandeja de tus campañas "
    "activas (si ya estaba marcado, no se duplica)."
)


def marcar_posturas(admin: Any, request: HttpRequest, ids: list[str]) -> None:
    try:
        with transaction.atomic():
            casos.posturas(RepositorioTrayectoriaManualOrm(), ids, usuario_id=request.user.pk)
    except (CapturaInvalida, NoEncontrado) as e:
        admin.message_user(request, "; ".join(getattr(e, "errores", [str(e)])), messages.ERROR)
        return
    admin.message_user(request, AVISO_MARCA, messages.SUCCESS)


def vista_contrastar(admin: Any, request: HttpRequest, afirmacion_id: str) -> HttpResponse:
    repo = RepositorioTrayectoriaManualOrm()
    dichos = repo.dichos([afirmacion_id])
    if not dichos:
        messages.error(request, f"La afirmación «{afirmacion_id}» no existe o no está vigente.")
        return HttpResponseRedirect(reverse("admin:entorno_afirmacion_changelist"))
    dicho = dichos[0]
    if request.method == "POST":
        elegidos = request.POST.getlist("registro")
        try:
            with transaction.atomic():
                casos.contrastar(repo, afirmacion_id, elegidos, usuario_id=request.user.pk)
        except (CapturaInvalida, NoEncontrado) as e:
            messages.error(request, "; ".join(getattr(e, "errores", [str(e)])))
        else:
            messages.success(request, AVISO_MARCA)
            return HttpResponseRedirect(reverse("admin:entorno_afirmacion_changelist"))
    buscar = request.GET.get("q", "").strip()
    filas = Trayectoria.objects.filter(actor_id=dicho.actor_id, vigente=True).select_related(
        "tipo", "sentido_voto"
    )
    if buscar:
        filas = filas.filter(Q(descripcion__icontains=buscar) | Q(registro_id__icontains=buscar))
    total = filas.count()
    registros = list(filas.order_by("fecha", "registro_id")[:MAX_REGISTROS])
    contexto = _contexto(
        admin, request, f"Contrastar {afirmacion_id} con el registro oficial", dicho=dicho, buscar=buscar,
        registros=registros, total=total, maximo=MAX_REGISTROS,
    )  # fmt: skip
    return render(request, "admin/entorno/afirmacion/contrastar.html", contexto)

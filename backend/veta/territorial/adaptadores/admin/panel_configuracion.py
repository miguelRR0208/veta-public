"""UI-02 en el panel (E4, decisión M): configuración de cálculo de la campaña activa.

Una sola página con los parámetros (margen de disputa, pesos de la prioridad, valores por segmento y por
cobertura, regla de reparto, ventana de atención, afinidad, destacados, umbrales del motor de hallazgos,
color de marca, veda de encuestas de los entregables y, desde E9, la conversación del Módulo 3: alertas
(ADR-019), ataque nuevo, actividad coordinada, encuadres y temas excluidos de «tema vacío»; desde E11, el peso
de las quejas publicadas, los prioritarios de gira y el periodo y el mínimo de la demanda), las elecciones de
referencia con su peso y los indicadores que cuentan como necesidad. Cada parte que cambia crea una versión
nueva de la configuración, con su entrada en la bitácora y el evento `campana.configuracion_cambiada`; lo que
no cambia no crea nada. Todo se guarda junto o nada (una transacción en el contexto de la campaña).
"""

from datetime import date
from decimal import Decimal
from typing import Any

from django import forms
from django.contrib import admin, messages
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse
from django.utils.html import format_html

from veta.plataforma.aplicacion import alianzas, configuracion, seguridad
from veta.territorial.aplicacion.configuracion_electoral import (
    ConfiguracionInvalida,
    guardar_indicadores_necesidad,
    guardar_referencias,
)
from veta.territorial.aplicacion.ligar_partidos import ligas_pendientes
from veta.territorial.dominio.bloques import partidos_de_campana

from ..orm.campana import EleccionReferencia
from ..orm.electoral import Eleccion
from ..orm.indicadores import Indicador
from ..orm.repositorio_configuracion import RepositorioConfiguracionOrm
from ..orm.repositorio_recalculo import RepositorioRecalculoOrm

SEGMENTOS = ("disputa", "recuperable", "base", "perdida")
SIN_PARTIDOS = (
    "{} así que no habrá segmentos ni índice de prioridad. Liga cada partido con su actor en "
    '<a href="{}">Partidos</a>.'
)
COBERTURAS = ("ignorado", "solo_de_paso", "solo_de_palabra", "atendido")


def aviso_partidos(campana_id: int, usuario: int | None) -> str | None:
    """Avisa si la campaña se quedaría sin partidos propios en el recálculo (7 dic 2026).

    Cuenta lo que el recálculo ligará solo por clave; si aun así no hay partidos de los cómputos ligados al
    partido de la campaña (o a su coalición), no habrá segmentos ni índice de prioridad.
    """
    with seguridad.con_contexto(usuario, [campana_id]):
        campana = configuracion.campana(campana_id)
        if campana is None:
            return None
        coaliciones = alianzas.coaliciones_vigentes(date.today())
    enlace = reverse("admin:territorial_partido_changelist")
    if campana.partido_actor_id is None:
        return format_html(SIN_PARTIDOS, "La campaña no tiene partido,", enlace)
    repo = RepositorioRecalculoOrm()
    por_actor = {actor: set(claves) for actor, claves in repo.partidos_por_actor().items()}
    for clave, actor in ligas_pendientes(repo).items():
        por_actor.setdefault(actor, set()).add(clave)
    ligados = {actor: frozenset(claves) for actor, claves in por_actor.items()}
    if partidos_de_campana(campana.partido_actor_id, coaliciones, ligados):
        return None
    return format_html(
        SIN_PARTIDOS, "El partido de la campaña no está ligado a ningún partido de los cómputos,", enlace
    )


def _decimal(etiqueta: str, *, requerido: bool = True) -> forms.DecimalField:
    return forms.DecimalField(label=etiqueta, required=requerido, max_digits=6, decimal_places=3)


class FormularioConfiguracion(forms.Form):
    margen_disputa = _decimal("Margen de disputa (puntos)")
    peso_oportunidad = _decimal("Peso: oportunidad electoral")
    peso_electoral = _decimal("Peso: peso electoral")
    peso_necesidad = _decimal("Peso: necesidad")
    peso_atencion = _decimal("Peso: déficit de atención")
    peso_quejas = _decimal("Peso: quejas publicadas (0 = no suma al índice)")
    reparto_combinaciones = forms.ChoiceField(
        label="Reparto de combinaciones (ADR-017)",
        choices=[("proporcional", "Proporcional al voto propio"), ("iguales", "Partes iguales")],
    )
    ventana_atencion_dias = forms.IntegerField(label="Ventana de atención (días)", min_value=1)
    minimo_documentos_cobertura = forms.IntegerField(
        label="Avisar si la cobertura se calcula con menos documentos que", min_value=0
    )
    temas_afinidad = forms.IntegerField(label="Temas para la afinidad", min_value=1)
    umbral_debilidad = forms.IntegerField(label="Debilidad si los temas cubiertos son a lo más", min_value=0)
    lugares_extremos = forms.IntegerField(label="Destacados: lugares extremos", min_value=1)
    percentil_cambio = _decimal("Destacados: percentil de cambio fuerte")
    ventana_discurso_dias = forms.IntegerField(label="Hallazgos: ventana del discurso (días)", min_value=1)
    minimo_afirmaciones_tema = forms.IntegerField(
        label="Hallazgos: afirmaciones mínimas para un tema exclusivo", min_value=1
    )
    minimo_documentos_comparable = forms.IntegerField(
        label="Hallazgos: documentos por actor para comparar bases", min_value=0
    )
    dias_caducidad_datos = forms.IntegerField(label="Hallazgos de datos: días hasta revisarlos", min_value=1)
    dias_caducidad_discurso = forms.IntegerField(
        label="Hallazgos del discurso: días hasta revisarlos", min_value=1
    )
    color_marca = forms.CharField(label="Color de marca (#RRGGBB; vacío = el de VETA)", required=False)
    fecha_jornada = forms.DateField(
        label="Entregables: fecha de la jornada electoral (AAAA-MM-DD; vacío = sin veda)", required=False
    )
    dias_veda = forms.IntegerField(
        label="Entregables: días de veda de encuestas antes de la jornada (L-05)", min_value=0
    )
    # E9, sesión 1: conversación del Módulo 3 (ADR-019; decisiones del 11 nov).
    umbral_alerta = _decimal("Alertas: veces el promedio de las semanas anteriores (ADR-019)")
    ventana_alerta_semanas = forms.IntegerField(
        label="Alertas: semanas anteriores para el promedio", min_value=1
    )
    minimo_alerta = forms.IntegerField(label="Alertas: menciones mínimas para alertar", min_value=0)
    semanas_alerta_municipio = forms.IntegerField(
        label="Alertas por municipio: semanas de cada bloque", min_value=1
    )
    dias_ataque_nuevo = forms.IntegerField(
        label="Ataque nuevo: días sin ataques previos al mismo blanco", min_value=1
    )
    minimo_medios_coordinados = forms.IntegerField(
        label="Posible actividad coordinada: medios independientes con el mismo texto", min_value=2
    )
    dias_coordinacion = forms.IntegerField(
        label="Posible actividad coordinada: días entre la primera y la última nota", min_value=0
    )
    minimo_encuadre = forms.IntegerField(label="Narrativas: veces que se repite un encuadre", min_value=2)
    temas_excluidos_vacio = forms.CharField(
        label="Temas que nunca son «tema vacío» (claves separadas por coma)", required=False
    )
    # E11: gira y demanda (decisiones del 12 nov).
    prioritarios_n = forms.IntegerField(
        label="Gira: municipios prioritarios (los N primeros del índice)", min_value=1
    )
    meses_demanda = forms.TypedChoiceField(
        label="Demanda: periodo por omisión",
        coerce=int,
        choices=[(3, "3 meses"), (6, "6 meses"), (12, "12 meses"), (0, "Todo el historial")],
    )
    minimo_documentos_dolor = forms.IntegerField(
        label="Demanda: documentos (de todos los medios) para una coincidencia con un indicador", min_value=1
    )

    def __init__(
        self, *args: Any, elecciones: list[Eleccion], indicadores: list[Indicador], **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        for s in SEGMENTOS:
            self.fields[f"segmento_{s}"] = _decimal(f"Oportunidad si es {s}")
        for c in COBERTURAS:
            self.fields[f"atencion_{c}"] = _decimal(f"Déficit si está {c.replace('_', ' ')}")
        for e in elecciones:
            self.fields[f"referencia_{e.pk}"] = _decimal(f"Peso de {e}", requerido=False)
        self.fields["necesidad"] = forms.MultipleChoiceField(
            label="Indicadores de necesidad",
            required=False,
            widget=forms.CheckboxSelectMultiple,
            choices=[(str(i.pk), f"{i.clave} · {i.nombre}") for i in indicadores],
        )

    def parametros(self) -> dict[str, Any]:
        d = self.cleaned_data
        nombres = [n for n in self.declared_fields if n not in {"necesidad"}]
        valores = {n: d[n] for n in nombres}
        valores["valor_segmento"] = {s: d[f"segmento_{s}"] for s in SEGMENTOS}
        valores["valor_atencion"] = {c: d[f"atencion_{c}"] for c in COBERTURAS}
        valores["temas_excluidos_vacio"] = [x for x in d["temas_excluidos_vacio"].split(",") if x.strip()]
        return valores

    def referencias(self) -> dict[int, Decimal]:
        return {
            int(n.removeprefix("referencia_")): v
            for n, v in self.cleaned_data.items()
            if n.startswith("referencia_") and v
        }

    def indicadores(self) -> list[int]:
        return [int(i) for i in self.cleaned_data["necesidad"]]


def _iniciales(campana_id: int, repo: RepositorioConfiguracionOrm) -> dict[str, Any]:
    p = configuracion.vigentes(campana_id).parametros
    iniciales: dict[str, Any] = {
        k: v for k, v in p.como_dict().items() if k not in {"valor_segmento", "valor_atencion"}
    }
    iniciales["temas_excluidos_vacio"] = ", ".join(p.temas_excluidos_vacio)
    iniciales.update({f"segmento_{s}": p.valor_segmento[s] for s in SEGMENTOS})
    iniciales.update({f"atencion_{c}": p.valor_atencion[c] for c in COBERTURAS})
    iniciales.update({f"referencia_{e}": peso for e, peso in repo.referencias(campana_id).items()})
    iniciales["necesidad"] = [str(i) for i in repo.indicadores_necesidad(campana_id)]
    return iniciales


@admin.register(EleccionReferencia)
class ConfiguracionElectoralAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """La lista de elecciones de referencia abre la página de configuración de la campaña activa."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def get_urls(self) -> list[URLPattern]:
        propias = [
            path(
                "configuracion/",
                self.admin_site.admin_view(self.configurar),
                name="territorial_eleccionreferencia_configuracion",
            )
        ]
        return propias + super().get_urls()

    def changelist_view(self, request: HttpRequest, extra_context: Any = None) -> HttpResponse:
        return HttpResponseRedirect(reverse("admin:territorial_eleccionreferencia_configuracion"))

    def configurar(self, request: HttpRequest) -> HttpResponse:
        activas: list[int] = getattr(request, "campanas_contexto", [])
        if not activas:
            self.message_user(request, "Elige primero una campaña activa.", level=messages.ERROR)
            return HttpResponseRedirect(reverse("admin:index"))
        campana_id = activas[0]
        usuario = int(request.user.pk) if request.user.pk is not None else None
        repo = RepositorioConfiguracionOrm()
        elecciones = list(Eleccion.objects.order_by("anio", "cargo_id"))
        indicadores = list(Indicador.objects.exclude(sentido_id="neutro").order_by("clave"))
        with seguridad.con_contexto(usuario, [campana_id]):
            iniciales = _iniciales(campana_id, repo)
            version = configuracion.vigentes(campana_id).id
        formulario = FormularioConfiguracion(
            request.POST or None, initial=iniciales, elecciones=elecciones, indicadores=indicadores
        )
        if request.method == "POST" and formulario.is_valid():
            try:
                with seguridad.con_contexto(usuario, [campana_id]):
                    versiones = [
                        configuracion.cambiar_parametros(
                            campana_id, formulario.parametros(), usuario_id=usuario
                        )
                    ]
                    # Vacío y sin nada guardado = todavía sin configurar: no es un cambio (ni un error).
                    if formulario.referencias() or repo.referencias(campana_id):
                        versiones.append(
                            guardar_referencias(
                                campana_id, formulario.referencias(), usuario_id=usuario, repo=repo
                            )
                        )
                    if formulario.indicadores() or repo.indicadores_necesidad(campana_id):
                        versiones.append(
                            guardar_indicadores_necesidad(
                                campana_id, formulario.indicadores(), usuario_id=usuario, repo=repo
                            )
                        )
            except (configuracion.ParametrosInvalidos, ConfiguracionInvalida) as error:
                formulario.add_error(None, str(error))
            else:
                nuevas = [v for v in versiones if v is not None]
                texto = f"Configuración guardada (versión {nuevas[-1]})." if nuevas else "Sin cambios."
                self.message_user(request, texto, level=messages.SUCCESS)
                return HttpResponseRedirect(request.path)
        aviso = aviso_partidos(campana_id, usuario)
        if aviso is not None:
            self.message_user(request, aviso, level=messages.WARNING)
        contexto = {
            **self.admin_site.each_context(request),
            "title": "Configuración electoral de la campaña",
            "formulario": formulario,
            "version": version,
        }
        return TemplateResponse(request, "admin/territorial/configuracion.html", contexto)

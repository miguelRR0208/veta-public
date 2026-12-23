"""Panel de la configuración del verificador de cifras y de las series de encuestas (E8, sesión 2).

Todo se edita aquí (nada fijo en el código): qué indicador oficial corresponde a cada dato citado (o por qué
no hay), la tolerancia, los periodos con nombre, los nombres de los escenarios y el grupo de cada métrica
en la tendencia. Los vínculos candidato–partido se editan en el panel de actores. Al guardar una liga o un
periodo, las cifras se vuelven a cotejar con la acción «Cotejar ahora» o con el comando `cotejar_cifras`.
"""

from typing import Any

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from ..orm.encuestas import CasaEncuestadora
from ..orm.verificacion import (
    CifraIndicador,
    EscenarioEncuesta,
    MetricaSerie,
    PeriodoNombrado,
    PostulacionEncuesta,
)
from ..tareas.verificacion import cotejar


@admin.action(description="Cotejar ahora todas las cifras citadas")
def cotejar_ahora(modeladmin: Any, request: HttpRequest, queryset: QuerySet[Any]) -> None:
    r = cotejar()
    estados = ", ".join(f"{k}: {v}" for k, v in sorted(r.por_estado.items()))
    modeladmin.message_user(
        request,
        f"Cifras revisadas: {r.revisadas}; cambiadas: {r.cambiadas}; juicio del paquete conservado: "
        f"{r.conservadas_del_paquete}. {estados}",
        messages.SUCCESS,
    )


@admin.register(CifraIndicador)
class CifraIndicadorAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "indicador_texto",
        "indicador",
        "motivo",
        "territorio",
        "agregacion",
        "tolerancia_relativa",
        "tolerancia_absoluta",
    )
    list_filter = ("motivo", "agregacion")
    search_fields = ("indicador_texto", "nota")
    list_select_related = ("indicador", "motivo", "agregacion")
    actions = [cotejar_ahora]


@admin.register(PeriodoNombrado)
class PeriodoNombradoAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("nombre", "inicio", "fin", "nota")
    search_fields = ("nombre",)
    actions = [cotejar_ahora]


@admin.register(EscenarioEncuesta)
class EscenarioEncuestaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("clave", "nombre", "nota")
    search_fields = ("clave", "nombre")


@admin.register(CasaEncuestadora)
class CasaEncuestadoraAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """E8, sesión 4: la clave corta da la clave de la encuesta; nombre y alias los usa el detector de posibles
    encuestas (la lista de alias va como JSON: ["Otro nombre", "SIGLAS"])."""

    list_display = ("clave", "nombre", "alias")
    search_fields = ("clave", "nombre")


@admin.register(PostulacionEncuesta)
class PostulacionEncuestaAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """E8, sesión 9: con qué partido o coalición plantea la encuesta a un candidato en un escenario. Sin fila,
    la encuesta no lo dice y el candidato se compara contra su partido. Se llena solo con lo que dice la
    encuesta; las reglas de hallazgos lo toman en su siguiente corrida."""

    list_display = ("encuesta", "escenario", "actor", "postulado_por", "nota")
    list_filter = ("postulado_por",)
    search_fields = ("encuesta__encuesta_id", "escenario", "actor__clave", "postulado_por__clave")
    list_select_related = ("encuesta", "actor", "postulado_por")


@admin.register(MetricaSerie)
class MetricaSerieAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("metrica", "grupo")
    list_filter = ("grupo",)

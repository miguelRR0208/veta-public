"""Integración (PostGIS real): E4, commit 2. Cobertura inicial (gira), recálculo por campaña (territorial) con
una configuración y luego con otra, aislamiento entre campañas (RT-05) y contrato de las rutas nuevas.

Usa las elecciones sintéticas de `test_electoral_oro` (ayuntamientos 2021 y 2024). Los valores esperados se
calculan con el dominio sobre los mismos datos que guarda la base, nunca a mano.
"""

import json
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from django.apps import apps
from django.test import Client

from veta.gira.adaptadores.orm.cobertura import CoberturaMunicipio, RepositorioCoberturaOrm
from veta.gira.aplicacion.cobertura import EVENTO_COBERTURA, actualizar_cobertura
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.plataforma.aplicacion import configuracion
from veta.plataforma.aplicacion.seguridad import con_contexto
from veta.territorial.adaptadores.orm.electoral import Eleccion, Partido
from veta.territorial.adaptadores.orm.lectura_campana import (
    EscenarioResultado,
    PrioridadMunicipio,
    SegmentoTerritorio,
)
from veta.territorial.adaptadores.orm.repositorio_configuracion import RepositorioConfiguracionOrm
from veta.territorial.adaptadores.orm.repositorio_electoral import RepositorioElectoralOrm
from veta.territorial.adaptadores.orm.repositorio_recalculo import RepositorioRecalculoOrm, decimal
from veta.territorial.aplicacion.actualizar_resultados import actualizar_resultados
from veta.territorial.aplicacion.configuracion_electoral import guardar_referencias
from veta.territorial.aplicacion.recalcular_campana import recalcular
from veta.territorial.dominio.bloques import contendientes
from veta.territorial.dominio.segmentacion import Referencia, ResultadoReferencia, combinar, segmentar
from veta.territorial.tests.integracion.test_electoral_oro import _actas, _consolidar, base  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)

HOY = date(2026, 11, 4)
Actor = apps.get_model("plataforma", "Actor")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")


@pytest.fixture
def datos(base: dict[str, int], crear_campana: Any, operador: Any) -> tuple[Any, list[int]]:  # noqa: F811
    _consolidar(base["ieez"], _actas())
    actualizar_resultados(repo=RepositorioElectoralOrm())
    partido = Actor.objects.create(clave="partido_e4", nombre="Partido E4", tipo_id="partido_coalicion")
    candidata = Actor.objects.create(clave="candidata_e4", nombre="Candidata E4", tipo_id="contendiente")
    Partido.objects.filter(clave="pan").update(actor=partido)
    campana = crear_campana(
        "Campaña E4", miembros=(operador[0],), partido_actor_id=partido.pk, candidato_actor_id=candidata.pk
    )
    elecciones = list(Eleccion.objects.order_by("anio").values_list("pk", flat=True))
    with con_contexto(None, [campana.pk]):
        guardar_referencias(
            campana.pk,
            {elecciones[0]: Decimal(60), elecciones[1]: Decimal(40)},
            usuario_id=None,
            repo=RepositorioConfiguracionOrm(),
        )
    return campana, elecciones


def _segmentos_esperados(campana_id: int, margen: Decimal) -> dict[tuple[str, str], str]:
    repo = RepositorioRecalculoOrm()
    partidos = repo.claves_de_partidos()
    referencias = repo.referencias(campana_id)
    por_eleccion = {
        e: {(r.nivel, r.clave): r.resultado for r in repo.resultados_publicados(e)} for e, _ in referencias
    }
    llaves = {k for filas in por_eleccion.values() for k in filas if k[0] in ("municipio", "seccion")}
    esperados = {}
    for llave in llaves:
        combinado = combinar(
            [
                Referencia(
                    peso,
                    ResultadoReferencia(
                        contendientes(por_eleccion[e][llave].votos, partidos),
                        por_eleccion[e][llave].votacion_total,
                        por_eleccion[e][llave].participacion,
                        por_eleccion[e][llave].estimado,
                    )
                    if llave in por_eleccion[e]
                    else None,
                )
                for e, peso in referencias
            ],
            frozenset({"pan"}),
            [],
        )
        assert combinado is not None
        esperados[llave] = segmentar(combinado, Fraction(str(margen)), None).segmento
    return esperados


def _guardados(campana_id: int) -> dict[tuple[str, str], str]:
    return {(s.nivel, s.clave): s.segmento for s in SegmentoTerritorio.objects.filter(campana_id=campana_id)}


def test_cobertura_y_recalculo_con_dos_configuraciones(
    datos: tuple[Any, list[int]], crear_campana: Any
) -> None:
    campana, _ = datos
    with con_contexto(None, [campana.pk]):
        cobertura = actualizar_cobertura(campana.pk, repo=RepositorioCoberturaOrm(), hoy=HOY)
        assert cobertura is not None and cobertura.publicado
        assert cobertura.cobertura.candidato is not None
        filas = cobertura.cobertura.candidato.filas
        assert [f.cvegeo for f in filas] == ["32010", "32017", "32034", "32056"]
        assert {f.clasificacion for f in filas} == {"ignorado"}  # sin eventos ni afirmaciones cargadas
        assert not cobertura.cobertura.base_suficiente(campana.candidato_actor_id)
        assert CoberturaMunicipio.objects.filter(campana=campana).count() == 4
        repetida = actualizar_cobertura(campana.pk, repo=RepositorioCoberturaOrm(), hoy=HOY)
        assert repetida is not None and not repetida.publicado
    assert OutboxOrm.objects.filter(evento=EVENTO_COBERTURA).count() == 1

    with con_contexto(None, [campana.pk]):
        primera = recalcular(campana.pk, repo=RepositorioRecalculoOrm(), hoy=HOY)
        assert primera is not None and primera.recalculado
        version = configuracion.vigentes(campana.pk)
        assert _guardados(campana.pk) == _segmentos_esperados(campana.pk, version.parametros.margen_disputa)
        assert set(SegmentoTerritorio.objects.values_list("parametros_id", flat=True)) == {version.id}
        ignorado = Decimal(version.parametros.valor_atencion["ignorado"])
        prioridad = {p.cvegeo: p for p in PrioridadMunicipio.objects.all()}
        assert sorted(prioridad) == ["32010", "32017", "32034", "32056"]
        fresnillo = prioridad["32010"]
        # Sin lista nominal ni indicadores de necesidad en la prueba: no hay índice y se dice qué falta.
        assert (fresnillo.indice, fresnillo.faltantes) == (None, ["peso_electoral", "necesidad"])
        assert fresnillo.deficit_atencion == ignorado and fresnillo.cobertura_base_suficiente is False
        assert recalcular(campana.pk, repo=RepositorioRecalculoOrm(), hoy=HOY).recalculado is False  # type: ignore[union-attr]

        nueva = configuracion.cambiar_parametros(campana.pk, {"margen_disputa": "100"}, usuario_id=None)
        assert nueva is not None
        segunda = recalcular(campana.pk, repo=RepositorioRecalculoOrm(), parametros_id_evento=nueva, hoy=HOY)
        assert segunda is not None and segunda.recalculado
        assert _guardados(campana.pk) == _segmentos_esperados(campana.pk, Decimal(100))
        assert set(SegmentoTerritorio.objects.values_list("parametros_id", flat=True)) == {nueva}
        assert recalcular(campana.pk, repo=RepositorioRecalculoOrm(), parametros_id_evento=nueva - 1) is None

    otra = crear_campana("Otra campaña", anio=2030)
    with con_contexto(None, [otra.pk]):
        assert SegmentoTerritorio.objects.count() == 0
        assert PrioridadMunicipio.objects.count() == 0
        assert CoberturaMunicipio.objects.count() == 0


# ------------------------------------------------------------------------------------------------------ API


@pytest.fixture
def api(datos: tuple[Any, list[int]], cliente_verificado: Client) -> tuple[Client, Any, list[int]]:
    campana, elecciones = datos
    with con_contexto(None, [campana.pk]):
        actualizar_cobertura(campana.pk, repo=RepositorioCoberturaOrm(), hoy=HOY)
        recalcular(campana.pk, repo=RepositorioRecalculoOrm(), hoy=HOY)
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    return cliente_verificado, campana, elecciones


def _post(cliente: Client, datos: dict[str, Any]) -> Any:
    return cliente.post("/api/escenarios", data=json.dumps(datos), content_type="application/json")


@pytest.mark.parametrize(
    "ruta", ["/api/electoral/segmentos", "/api/prioridad", "/api/escenarios", "/api/escenarios/1/resultado"]
)
def test_sin_segundo_factor_no_hay_datos(client: Client, catalogos: None, ruta: str) -> None:
    assert client.get(ruta).status_code == 401


def test_sin_campana_activa_no_hay_calculos(datos: tuple[Any, list[int]], cliente_verificado: Client) -> None:
    assert cliente_verificado.get("/api/prioridad").status_code == 403


def test_segmentos_y_prioridad(api: tuple[Client, Any, list[int]]) -> None:
    cliente, campana, _ = api
    segmentos = cliente.get("/api/electoral/segmentos?nivel=municipio").json()
    with con_contexto(None, [campana.pk]):
        guardados = list(SegmentoTerritorio.objects.filter(nivel="municipio").order_by("clave"))
        version = configuracion.vigentes(campana.pk).id
    assert segmentos["parametros_id"] == version
    assert [(f["clave"], f["segmento"], f["porcentaje_actual"]) for f in segmentos["filas"]] == [
        (s.clave, s.segmento, format(s.porcentaje_actual.normalize(), "f")) for s in guardados
    ]
    assert "lista nominal" in segmentos["base_votos"] and "no es pronóstico" in segmentos["leyenda"]
    secciones = cliente.get("/api/electoral/segmentos?nivel=seccion&municipio=32010").json()["filas"]
    assert {f["municipio"] for f in secciones} == {"32010"}

    prioridad = cliente.get("/api/prioridad").json()
    assert len(prioridad["filas"]) == 4
    assert prioridad["cobertura"]["suficiente"] is False and prioridad["cobertura"]["aviso"]
    assert prioridad["pesos"] == {
        "oportunidad": "40",
        "peso_electoral": "25",
        "necesidad": "20",
        "deficit_atencion": "15",
        "quejas": "0",
    }


def test_escenarios_guardar_validar_y_resultado(api: tuple[Client, Any, list[int]]) -> None:
    cliente, campana, elecciones = api
    datos = {"nombre": "PAN con PRI", "eleccion_id": elecciones[1], "partidos": ["pan", "pri"]}
    respuesta = _post(cliente, {**datos, "transferencias": {"pri": "50"}})
    assert respuesta.status_code == 201, respuesta.content[:300]
    escenario = respuesta.json()
    assert (escenario["partidos"], escenario["transferencias"], escenario["reparto"]) == (
        ["pan", "pri"],
        {"pri": "50"},
        "proporcional",
    )
    assert "no es pronóstico ni encuesta" in escenario["supuestos"]

    assert _post(cliente, {**datos, "nombre": "otro", "transferencias": {"pri": "150"}}).status_code == 422
    assert _post(cliente, {**datos, "nombre": "otro", "partidos": ["zzz"]}).status_code == 422
    assert _post(cliente, datos).status_code == 422  # mismo nombre
    assert [e["id"] for e in cliente.get("/api/escenarios").json()] == [escenario["id"]]

    resultado = cliente.get(f"/api/escenarios/{escenario['id']}/resultado?nivel=municipio").json()
    with con_contexto(None, [campana.pk]):
        guardados = list(
            EscenarioResultado.objects.filter(escenario_id=escenario["id"], nivel="municipio").order_by(
                "clave"
            )
        )
    assert [(f["clave"], f["gana"]) for f in resultado["filas"]] == [(g.clave, g.gana) for g in guardados]
    assert resultado["marcador"] == {
        "gana": sum(g.gana for g in guardados),
        "no_gana": sum(not g.gana for g in guardados),
    }
    assert resultado["leyenda"] == "Escenario: no es pronóstico ni encuesta."
    assert cliente.get("/api/escenarios/999999/resultado").status_code == 404


def test_decimal_redondea_a_seis_lugares() -> None:
    assert decimal(Fraction(1, 3)) == Decimal("0.333333")
    assert decimal(None) is None


# ------------------------------------------------------------------------------------- recálculo nocturno


def test_recalculo_nocturno_de_las_campanas_activas(datos: tuple[Any, list[int]], crear_campana: Any) -> None:
    """Decisión del 5 nov: cada noche se rehacen la cobertura y el cálculo de todas las campañas activas,
    cada una en el contexto de uno de sus miembros (ADR-025). Una campaña sin miembros activos no tiene
    quién la vea."""
    from veta.gira.adaptadores.tareas.cobertura import rehacer_coberturas
    from veta.territorial.adaptadores.tareas.recalculo import recalcular_todas

    campana, _ = datos
    sin_miembros = crear_campana("Sin miembros", anio=2031)
    assert rehacer_coberturas(hoy=HOY) == [campana.pk]
    assert recalcular_todas(hoy=HOY) == [campana.pk]
    with con_contexto(None, [campana.pk]):
        assert CoberturaMunicipio.objects.count() == 4
        assert SegmentoTerritorio.objects.exists() and PrioridadMunicipio.objects.exists()
        # La segunda corrida no escribe: la clave de idempotencia no cambió.
        assert recalcular(campana.pk, repo=RepositorioRecalculoOrm(), hoy=HOY).recalculado is False  # type: ignore[union-attr]
    with con_contexto(None, [sin_miembros.pk]):
        assert not SegmentoTerritorio.objects.exists()

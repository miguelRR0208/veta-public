"""Integración (PostGIS real): API electoral (UI-06; RF-M1-06, RF-M1-14; E3, commit 10). Datos
sintéticos de `test_electoral_oro`: dos municipios con secciones, ayuntamientos 2021 y 2024, y una
candidatura de un actor."""

from typing import Any

import pytest
from django.apps import apps
from django.test import Client

from veta.territorial.adaptadores.orm.electoral import Candidatura, Eleccion
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.repositorio_electoral import RepositorioElectoralOrm
from veta.territorial.aplicacion.actualizar_resultados import actualizar_resultados
from veta.territorial.tests.integracion.test_electoral_oro import _actas, _consolidar, base  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def api(base: dict[str, int], cliente_verificado: Client) -> Client:  # noqa: F811
    _consolidar(base["ieez"], _actas())
    actualizar_resultados(repo=RepositorioElectoralOrm())
    refrescar_lectura()
    actor = apps.get_model("plataforma", "Actor").objects.create(
        clave="lalo", nombre="Lalo", tipo_id="contendiente"
    )
    Candidatura.objects.create(
        eleccion=Eleccion.objects.get(anio=2024),
        demarcacion_nivel="municipio",
        demarcacion_clave="32010",
        partidos=["pan"],
        nombre_candidatura="Candidatura",
        actor=actor,
    )
    return cliente_verificado


def _json(cliente: Client, ruta: str, estado: int = 200) -> Any:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == estado, (ruta, respuesta.content[:300])
    return respuesta.json()


@pytest.mark.parametrize(
    "ruta",
    [
        "/api/electoral/elecciones",
        "/api/electoral/actores",
        "/api/mapa/secciones?eleccion=1&partido=pan",
        "/api/mapa/distritos",
        "/api/electoral/resultado/municipio/32010",
        "/api/electoral/fuerza?partido=pan",
    ],
)
def test_sin_segundo_factor_no_hay_datos(client: Client, catalogos: None, ruta: str) -> None:
    assert client.get(ruta).status_code == 401


def test_elecciones_con_su_boleta(api: Client) -> None:
    elecciones = _json(api, "/api/electoral/elecciones")
    assert [(e["cargo"], e["anio"], e["estimado_por_seccion"]) for e in elecciones] == [
        ("ayuntamiento", 2021, True),
        ("ayuntamiento", 2024, False),
    ]
    assert {p["clave"] for p in elecciones[1]["partidos"]} == {"pan", "pri"}
    assert elecciones[0]["independientes"] == ["CAND_IND_2"]


def test_mapa_del_estado_y_de_un_municipio(api: Client) -> None:
    eleccion = Eleccion.objects.get(anio=2024).pk
    mapa = _json(api, f"/api/mapa/secciones?eleccion={eleccion}&partido=pan")
    zonas = {f["id"]: f["properties"] for f in mapa["features"]}
    assert zonas["32010"]["valor"] == "0.5"
    assert zonas["32010"]["resumen"]["primero"] == "pan"
    assert zonas["32017"]["valor"] is None  # sin casillas de esta elección
    assert mapa["metadatos"]["nivel"] == "municipio"
    assert mapa["features"][0]["geometry"]["type"] == "MultiPolygon"

    secciones = _json(api, f"/api/mapa/secciones?eleccion={eleccion}&partido=pan,pri&municipio=32010")
    (seccion,) = secciones["features"]
    # PAN 3 + PRI 2 de 6 votos en la básica; la contigua anulada no cuenta.
    assert (seccion["id"], seccion["properties"]["valor"]) == ("100", "0.833333")
    assert secciones["metadatos"]["estimado"] is False

    de_2021 = Eleccion.objects.get(anio=2021).pk
    estimado = _json(api, f"/api/mapa/secciones?eleccion={de_2021}&partido=pan&municipio=32010")
    assert estimado["metadatos"]["estimado"] is True
    assert "ADR-027" in estimado["metadatos"]["nota"]
    _json(api, "/api/mapa/secciones?eleccion=999&partido=pan", 404)


def test_distritos(api: Client) -> None:
    distritos = _json(api, "/api/mapa/distritos")
    assert [f["id"] for f in distritos["features"]] == ["1", "6"]


def test_resultado_de_un_territorio_en_cada_eleccion(api: Client) -> None:
    resultado = _json(api, "/api/electoral/resultado/municipio/32010")
    assert resultado["nombre"] == "Fresnillo"
    por_anio = {e["eleccion"]["anio"]: e["resumen"] for e in resultado["elecciones"]}
    assert por_anio[2024]["porcentajes"]["pan"] == "0.5"
    assert por_anio[2024]["anuladas"] == 1
    assert por_anio[2021] is not None
    _json(api, "/api/electoral/resultado/municipio/32999", 404)
    _json(api, "/api/electoral/resultado/pais/1", 404)


def test_fuerza_por_partido_y_por_actor(api: Client) -> None:
    fuerza = _json(api, "/api/electoral/fuerza?partido=pan")
    fresnillo = next(m for m in fuerza["municipios"] if m["cvegeo"] == "32010")
    assert fresnillo["nombre"] == "Fresnillo"
    assert fresnillo["valores"][str(Eleccion.objects.get(anio=2024).pk)] == "0.5"
    assert fresnillo["promedio"] is not None

    assert _json(api, "/api/electoral/actores") == [{"clave": "lalo", "nombre": "Lalo"}]
    por_actor = _json(api, "/api/electoral/fuerza?actor=lalo")
    (candidatura,) = por_actor["candidaturas"]
    assert (candidatura["demarcacion_nombre"], candidatura["porcentaje"], candidatura["primero"]) == (
        "Fresnillo",
        "0.5",
        True,
    )
    _json(api, "/api/electoral/fuerza", 400)
    _json(api, "/api/electoral/fuerza?partido=pan&actor=lalo", 400)

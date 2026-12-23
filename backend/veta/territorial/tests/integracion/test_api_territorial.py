"""Integración (PostGIS real): API de territorial (UI-03, UI-04; RF-M1-01, RF-M1-03). Datos sintéticos.

Sin campaña activa: el orden de los ámbitos es el del catálogo (la configuración por campaña se prueba en
tests/test_api_campana.py). Las cifras salen como texto decimal exacto.
"""

import json
import time
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from hypothesis import HealthCheck, given
from hypothesis import settings as hsettings
from hypothesis import strategies as st

from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.tests.integracion.datos_sinteticos import CIFRAS, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def api(catalogos: None, cliente_verificado: Client) -> Client:
    sembrar_lectura()
    return cliente_verificado


def _json(cliente: Client, ruta: str, estado: int = 200) -> Any:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == estado, (ruta, respuesta.content[:300])
    return respuesta.json()


@pytest.mark.parametrize(
    "ruta",
    [
        "/api/territorios?q=mun",
        "/api/indicadores",
        "/api/mapa/municipios?indicador=I-090.PCN_VPH_INTER",
        "/api/mapa/contorno",
        "/api/ficha/32001",
        "/api/dato/1",
        "/api/tablero/municipios",
        "/api/tablero/indicadores",
        "/api/tablero/indicador/I-090.PCN_VPH_INTER",
        "/api/tablero/series/32001?indicadores=I-090.PCN_VPH_INTER",
    ],
)
def test_sin_segundo_factor_no_hay_datos(client: Client, catalogos: None, ruta: str) -> None:
    assert client.get(ruta).status_code == 401


def test_buscar_territorios_sin_acentos_y_por_clave(api: Client) -> None:
    nombres = [t["cvegeo"] for t in _json(api, "/api/territorios?q=municipio")]
    assert nombres == ["32001", "32002", "32003"]
    assert _json(api, "/api/territorios?q=zacatecas")[0] == {
        "cvegeo": "32",
        "nombre": "Zacatecas",
        "nivel": "entidad",
        "padre": None,
    }
    assert [t["cvegeo"] for t in _json(api, "/api/territorios?q=32002")] == ["32002"]


def test_indicadores_por_ambito_y_tema_en_el_orden_del_catalogo(api: Client) -> None:
    ambitos = _json(api, "/api/indicadores")
    claves = [a["clave"] for a in ambitos]
    assert claves[0] == "poblacion" and "empleo" in claves
    internet = next(
        i
        for a in ambitos
        for t in a["temas"]
        for i in t["indicadores"]
        if i["clave"] == "I-090.PCN_VPH_INTER"
    )
    assert (internet["unidad"], internet["sentido"], internet["con_datos"]) == (
        "porcentaje",
        "mas_es_mejor",
        True,
    )
    assert internet["denominador"]


def test_mapa_en_geojson_con_valores_leyenda_fuente_y_fecha(api: Client) -> None:
    mapa = _json(api, "/api/mapa/municipios?indicador=I-090.PCN_VPH_INTER")
    assert mapa["type"] == "FeatureCollection"
    propiedades = {f["properties"]["cvegeo"]: f["properties"] for f in mapa["features"]}
    assert set(propiedades) == {"32001", "32002", "32003"}
    assert Decimal(propiedades["32002"]["valor"]) == Decimal(CIFRAS["32002"])
    assert propiedades["32002"]["marcas"] == ["precision_baja"]
    assert propiedades["32001"]["lugar_estatal"] == 1
    geometria = mapa["features"][0]["geometry"]
    assert geometria["type"] == "MultiPolygon"
    lon, lat = geometria["coordinates"][0][0][0]
    assert -118 < lon < -86 and 14 < lat < 33  # EPSG:4326, dentro de México
    meta = mapa["metadatos"]
    assert (meta["fuente"], meta["fecha_corte"], meta["periodo"]) == ("INEGI", "2025-10-15", "2025")
    assert Decimal(meta["valor_estatal"]) == Decimal(CIFRAS["32"])
    assert Decimal(meta["leyenda"]["minimo"]) == Decimal(CIFRAS["32002"])
    assert meta["indicador"]["clave"] == "I-090.PCN_VPH_INTER"


def test_contorno_del_estado_y_sus_municipios_sin_indicador(api: Client) -> None:
    contorno = _json(api, "/api/mapa/contorno")
    assert [f["properties"] for f in contorno["entidades"]["features"]] == [
        {"cvegeo": "32", "nombre": "Zacatecas"}
    ]
    municipios = contorno["municipios"]["features"]
    assert [f["id"] for f in municipios] == ["32001", "32002", "32003"]
    assert set(municipios[0]["properties"]) == {"cvegeo", "nombre"}  # sin valores: solo la forma
    lon, lat = contorno["entidades"]["features"][0]["geometry"]["coordinates"][0][0][0]
    assert -118 < lon < -86 and 14 < lat < 33
    assert _json(api, "/api/mapa/contorno?detalle=2")["municipios"]["features"][0]["id"] == "32001"
    _json(api, "/api/mapa/contorno?detalle=3", 422)


def test_mapa_con_indicador_inexistente_o_sin_datos(api: Client) -> None:
    _json(api, "/api/mapa/municipios?indicador=I-999.NADA", 404)
    sin_datos = _json(api, "/api/mapa/municipios?indicador=I-050.PCN_VPH_AGUADV")
    assert all(f["properties"]["valor"] is None for f in sin_datos["features"])
    assert sin_datos["metadatos"]["leyenda"]["cortes"] == []


def test_ficha_por_ambitos_con_contexto_estatal_lugar_y_marcas(api: Client) -> None:
    ficha = _json(api, "/api/ficha/32002")
    assert ficha["territorio"]["nombre"] == "Municipio 2"
    assert Decimal(ficha["territorio"]["area_km2"]) > 0
    cifras = {c["indicador"]["clave"]: c for a in ficha["ambitos"] for t in a["temas"] for c in t["cifras"]}
    internet = cifras["I-090.PCN_VPH_INTER"]
    assert Decimal(internet["valor"]) == Decimal(CIFRAS["32002"])
    assert Decimal(internet["valor_estatal"]) == Decimal(CIFRAS["32"])
    assert Decimal(internet["diferencia_estatal"]) == Decimal(CIFRAS["32002"]) - Decimal(CIFRAS["32"])
    assert (internet["lugar_estatal"], internet["total_lugares"]) == (3, 3)
    assert [m["clave"] for m in internet["marcas"]] == ["precision_baja"]
    assert internet["marcas"][0]["nombre"]
    assert internet["periodo_anterior"] is None and "2020" in internet["nota_metodologia"]
    assert internet["fuente"] == "INEGI" and internet["dato_id"] > 0
    # Ámbitos con cifras (conectividad, seguridad) y ámbitos que solo traen huecos de la semilla
    # sin_dato_municipal.csv (E7: un indicador sin dato municipal aparece con su motivo, no se
    # esconde); el desplazamiento (más es peor) queda primero en el 32002 (el valor más bajo).
    assert {a["clave"] for a in ficha["ambitos"]} == {
        "conectividad",
        "seguridad",
        "economico",
        "mineria_energia",
        "campo",
        "agua",
        "migracion",
    }
    # Los cinco ámbitos nuevos no traen cifras, solo huecos con su motivo.
    assert {a["clave"] for a in ficha["ambitos"] if not a["temas"]} == {
        "economico",
        "mineria_energia",
        "campo",
        "agua",
        "migracion",
    }
    assert {s["indicador"] for a in ficha["ambitos"] for s in a["sin_dato"]} == {
        "I-012",
        "I-013",
        "I-014",
        "I-017",
        "I-018",
        "I-019",
        "I-025",
        "I-042",
        "I-043",
        "I-046",
        "I-048",
        "I-054",
        "I-062",
        "I-064",
        "I-065",
        "I-073",
        "I-080",
        "I-081",
        "I-095",
    }
    assert cifras["I-047.PCN_DESP_INSEG"]["lugar_estatal"] == 1
    # Franja de UI-04: los valores municipales del mismo indicador, periodo y metodología, de menor a mayor.
    assert [Decimal(v) for v in internet["distribucion"]] == sorted(
        Decimal(CIFRAS[c]) for c in ("32001", "32002", "32003")
    )
    # Sin ITER cargado no hay localidades: vacío, nunca cero.
    assert ficha["territorio"]["localidades"] is None


def test_la_ficha_cuenta_las_localidades_del_iter(api: Client) -> None:
    from django.apps import apps

    from veta.territorial.adaptadores.orm.territorio import Localidad, Municipio, Territorio

    version = apps.get_model("ingesta", "Version").objects.first()
    municipio = Municipio.objects.get(territorio__cvegeo="32001")
    for n in (1, 2):
        territorio = Territorio.objects.create(
            nivel_id="localidad",
            cvegeo=f"32001000{n}",
            nombre=f"Localidad {n}",
            nombre_normalizado=f"localidad {n}",
            padre=municipio.territorio,
        )
        Localidad.objects.create(
            territorio=territorio, municipio=municipio, poblacion_2020=10, version=version
        )
    assert _json(api, "/api/ficha/32001")["territorio"]["localidades"] == 2
    assert _json(api, "/api/ficha/32")["territorio"]["localidades"] == 2


def test_ficha_inexistente(api: Client) -> None:
    _json(api, "/api/ficha/32999", 404)


def test_de_donde_sale_un_dato(api: Client) -> None:
    valor = IndicadorValor.objects.select_related("territorio").filter(territorio__cvegeo="32001").first()
    assert valor is not None
    dato = _json(api, f"/api/dato/{valor.pk}")
    assert dato["territorio"]["cvegeo"] == "32001"
    assert (dato["fuente"]["siglas"], dato["fuente"]["licencia"]) != ("", "")
    assert dato["archivo"]["sha256"] == "f" * 64
    assert (dato["archivo"]["fecha_corte"], dato["archivo"]["nombre_original"]) == ("2025-10-15", "eic.zip")
    assert dato["metodologia"]["version"] == "EIC-2025"
    _json(api, "/api/dato/999999999", 404)


def test_la_ficha_responde_rapido(api: Client) -> None:
    api.get("/api/ficha/32001")  # calienta
    inicio = time.perf_counter()
    assert api.get("/api/ficha/32001").status_code == 200
    # Meta del plan en el equipo del operador: menos de 300 ms. Aquí, con margen para la máquina de pruebas.
    assert time.perf_counter() - inicio < 1.0


def test_tablero_un_indicador_en_todos_los_municipios_sin_geometria(api: Client) -> None:
    r = _json(api, "/api/tablero/indicador/I-090.PCN_VPH_INTER?series=true")
    assert r["indicador"]["clave"] == "I-090.PCN_VPH_INTER"
    assert (r["fuente"], r["fecha_corte"], r["periodo"]) == ("INEGI", "2025-10-15", "2025")
    assert Decimal(r["valor_estatal"]) == Decimal(CIFRAS["32"])
    por_clave = {m["cvegeo"]: m for m in r["municipios"]}
    assert set(por_clave) == {"32001", "32002", "32003"}
    assert Decimal(por_clave["32002"]["valor"]) == Decimal(CIFRAS["32002"])
    assert por_clave["32002"]["marcas"] == ["precision_baja"]
    assert por_clave["32001"]["nombre"]
    assert [p["periodo"] for p in por_clave["32001"]["serie"]["puntos"]] == ["2025"]
    assert [p["periodo"] for p in r["serie_estatal"]["puntos"]] == ["2025"]
    assert "geometry" not in json.dumps(r)
    _json(api, "/api/tablero/indicador/I-999.X", 404)


def test_tablero_lista_los_municipios(api: Client) -> None:
    assert [m["cvegeo"] for m in _json(api, "/api/tablero/municipios")] == ["32001", "32002", "32003"]


def test_tablero_ofrece_solo_indicadores_con_cifra_municipal(api: Client) -> None:
    assert "I-090.PCN_VPH_INTER" in _json(api, "/api/tablero/indicadores")


def test_tablero_evolucion_de_un_territorio(api: Client) -> None:
    series = _json(api, "/api/tablero/series/32001?indicadores=I-090.PCN_VPH_INTER")
    assert len(series) == 1
    punto = series[0]["serie"]["puntos"][0]
    assert (punto["periodo"], Decimal(punto["valor"]), Decimal(punto["valor_estatal"])) == (
        "2025",
        Decimal(CIFRAS["32001"]),
        Decimal(CIFRAS["32"]),
    )
    muchas = ",".join(["I-090.PCN_VPH_INTER"] * 13)
    _json(api, f"/api/tablero/series/32001?indicadores={muchas}", 400)
    _json(api, "/api/tablero/series/99999?indicadores=I-090.PCN_VPH_INTER", 404)


@hsettings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(texto=st.text(max_size=20))
def test_ningun_parametro_provoca_error_500(api: Client, texto: str) -> None:
    for ruta in ("/api/territorios", "/api/mapa/municipios"):
        clave = "q" if ruta.endswith("territorios") else "indicador"
        assert api.get(ruta, {clave: texto}).status_code < 500
    assert api.get(f"/api/ficha/{json.dumps(texto)[1:-1][:10] or 'x'}").status_code < 500

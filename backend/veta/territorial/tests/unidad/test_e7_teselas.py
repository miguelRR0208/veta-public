"""Unidad: teselas PMTiles de E7 (E7, Sesión 3, ADR-004, RT-16).

El dominio es puro: qué capas hay, con qué zooms y con qué órdenes de Tippecanoe se generan.
Las órdenes son listas de argumentos, nunca una línea de shell (igual que el mapa base). Las
propiedades de cada capa son solo agregados públicos: nunca un nombre, un domicilio ni un
contacto (R4). La red carretera no tiene fuente cargada todavía (P-20): su capa existe como
definición, pero generar sin fuente se detiene (lo prueba la aplicación).
"""

import pytest

from veta.territorial.dominio.teselas import (
    CAPAS,
    MANIFIESTO_CAPAS,
    PROPIEDADES_PERMITIDAS,
    ZOOM_MAXIMO_PERMITIDO,
    capa,
    filtrar_propiedades,
    manifiesto_capa,
    orden_tippecanoe,
)


def test_las_tres_capas_del_plan_existen() -> None:
    assert set(CAPAS) == {"localidades", "cobertura_movil", "red_carretera"}
    assert CAPAS["localidades"].archivo == "localidades.pmtiles"
    assert CAPAS["cobertura_movil"].archivo == "cobertura_movil.pmtiles"
    assert CAPAS["red_carretera"].archivo == "red_carretera.pmtiles"


def test_zooms_dentro_del_maximo_del_mapa_base() -> None:
    for especificacion in CAPAS.values():
        assert 0 <= especificacion.zoom_minimo <= especificacion.zoom_maximo <= ZOOM_MAXIMO_PERMITIDO
    assert CAPAS["localidades"].zoom_maximo == 12  # puntos: hace falta acercar para verlos
    assert CAPAS["cobertura_movil"].zoom_maximo == 10  # polígonos grandes: basta menos zoom


def test_orden_tippecanoe_es_lista_de_argumentos() -> None:
    orden = orden_tippecanoe(
        "/trabajo/localidades.geojson", "/tiles/localidades.pmtiles", capa("localidades")
    )
    assert orden == [
        "tippecanoe",
        "-o",
        "/tiles/localidades.pmtiles",
        "--force",
        "-l",
        "localidades",
        "--minimum-zoom=5",
        "--maximum-zoom=12",
        "--drop-densest-as-needed",
        "/trabajo/localidades.geojson",
    ]


def test_orden_de_cobertura_usa_su_zoom() -> None:
    orden = orden_tippecanoe(
        "/trabajo/cobertura.geojson", "/tiles/cobertura_movil.pmtiles", capa("cobertura_movil")
    )
    assert "--maximum-zoom=10" in orden
    assert "-l" in orden and orden[orden.index("-l") + 1] == "cobertura_movil"


def test_capa_desconocida_se_detiene() -> None:
    with pytest.raises(ValueError, match="capa"):
        capa("satelite")
    with pytest.raises(ValueError, match="capa"):
        orden_tippecanoe("/trabajo/x.geojson", "/tiles/x.pmtiles", capa("satelite"))


def test_propiedades_filtran_lo_personal() -> None:
    propiedades = {
        "cvegeo": "320010001",
        "nombre": "Zacatecas",
        "municipio": "32056",
        "ambito": "urbana",
        "poblacion_2020": 138,
        "Nombre": "TIENDA DE EJEMPLO",
        "Telefono": "4920000000",
        "Correo_e": "ejemplo@ejemplo.mx",
    }
    filtradas = filtrar_propiedades("localidades", propiedades)
    assert filtradas == {
        "cvegeo": "320010001",
        "nombre": "Zacatecas",
        "municipio": "32056",
        "ambito": "urbana",
        "poblacion_2020": 138,
    }


def test_propiedades_de_cobertura_solo_operador_y_tecnologia() -> None:
    filtradas = filtrar_propiedades(
        "cobertura_movil",
        {"clave_origen": "COB-1", "operador": "Telcel", "tecnologia": "4G", "clientes": 123},
    )
    assert filtradas == {"clave_origen": "COB-1", "operador": "Telcel", "tecnologia": "4G"}
    assert set(PROPIEDADES_PERMITIDAS["cobertura_movil"]) == {"clave_origen", "operador", "tecnologia"}


def test_manifiesto_de_capa_lleva_huella_y_origen() -> None:
    entrada = manifiesto_capa(
        capa("localidades"), sha256="a" * 64, tamano=123456, origen="ITER 2020 (versión 5)", version_id=5
    )
    assert entrada == {
        "archivo": "localidades.pmtiles",
        "sha256": "a" * 64,
        "bytes": 123456,
        "origen": "ITER 2020 (versión 5)",
        "fuente": CAPAS["localidades"].fuente,
        "licencia": CAPAS["localidades"].licencia,
        "version_id": 5,
    }
    assert MANIFIESTO_CAPAS == "manifiesto_capas.json"

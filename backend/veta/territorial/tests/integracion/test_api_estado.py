"""Integración (PostGIS real): API de «Mi estado» (UI-15; RF-M1-15; ADR-043). Datos sintéticos.

La estructura es la semilla real de `backend/catalogos/estado`; las cifras, las sintéticas de
`datos_sinteticos` más unas cuantas de la pirámide y la población. Cada cifra de la respuesta se compara
contra una consulta SQL independiente (R11).
"""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.test import Client

from veta.territorial.adaptadores.orm.estado import EstadoSerie, EstadoTarjeta, EstadoTema
from veta.territorial.adaptadores.orm.indicadores import Indicador, Metodologia
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.adaptadores.orm.territorio import Territorio
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.tests.integracion.datos_sinteticos import CIFRAS, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)

POBLACION = "1681468"
PIRAMIDE = {"I-001.PCN_P_0A4_M": "4.100000", "I-001.PCN_P_0A4_F": "3.900000", "I-001.PCN_P_5A9_M": "4.400000"}


def _valor(clave: str, cifra: str, version: int, **campos: Any) -> None:
    indicador = Indicador.objects.get(clave=clave)
    IndicadorValor.objects.create(
        indicador=indicador,
        territorio=Territorio.objects.get(cvegeo="32"),
        periodo_inicio=date(2025, 10, 15),
        periodo_fin=date(2025, 10, 15),
        periodo_etiqueta="2025",
        metodologia=Metodologia.objects.get(indicador=indicador),
        valor=Decimal(cifra),
        origen_id="publicado",
        version_id=version,
        **campos,
    )


@pytest.fixture
def api(catalogos: None, cliente_verificado: Client) -> Client:
    version = sembrar_lectura()
    _valor("I-001.POBTOT", POBLACION, version)
    for clave, cifra in PIRAMIDE.items():
        _valor(clave, cifra, version, marcas=["precision_baja"] if clave.endswith("5A9_M") else None)
    refrescar_lectura()
    cargar_estado()
    return cliente_verificado


def _json(cliente: Client, ruta: str, estado: int = 200) -> Any:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == estado, (ruta, respuesta.content[:300])
    return respuesta.json()


def _sql(indicador: str) -> Decimal:
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT v.valor FROM oro.indicador_valor v
               JOIN oro.indicador i ON i.id = v.indicador_id
               JOIN oro.territorio t ON t.id = v.territorio_id
               WHERE i.clave = %s AND t.cvegeo = '32'""",
            [indicador],
        )
        return Decimal(cursor.fetchone()[0])


@pytest.mark.parametrize("ruta", ["/api/estado/indice", "/api/estado/secciones/poblacion"])
def test_sin_segundo_factor_no_hay_datos(client: Client, catalogos: None, ruta: str) -> None:
    assert client.get(ruta).status_code == 401


def test_la_semilla_es_idempotente(api: Client) -> None:
    assert (
        EstadoTema.objects.filter(padre=None).count(),
        EstadoTema.objects.exclude(padre=None).count(),
    ) == (
        8,
        14,
    )
    # 95 series de las encuestas (sesión 5), 32 de la pirámide, 38 de la sesión 4 y 36 de CLUES y la SEP
    assert (EstadoTarjeta.objects.count(), EstadoSerie.objects.count()) == (27, 203)
    r = cargar_estado()
    assert (r.creados, r.actualizados) == (0, 0)


def test_indice_con_la_estructura_completa_y_sin_series(api: Client) -> None:
    indice = _json(api, "/api/estado/indice")
    assert indice["entidad"] == {"cvegeo": "32", "nombre": "Zacatecas", "municipios": 3}
    assert [t["clave"] for t in indice["temas"]] == [
        "anticorrupcion",
        "empleo",
        "seguridad",
        "educacion",
        "salud",
        "bienestar",
        "finanzas",
        "poblacion",
    ]
    subtemas = [st for t in indice["temas"] for st in t["subtemas"]]
    tarjetas = [tj for st in subtemas for tj in st["tarjetas"]]
    assert (len(subtemas), len(tarjetas)) == (14, 27)
    assert "variantes" not in tarjetas[0]
    assert indice["temas"][0]["ambito"] == "Finanzas públicas y gobierno"
    piramide = next(t for t in tarjetas if t["clave"] == "piramide")
    assert (piramide["con_datos"], piramide["alto_px"], piramide["ancho"], piramide["nivel"]) == (
        True,
        400,
        7,
        "municipio",
    )
    # Las demás esperan su fuente: se listan (no se ocultan) y dicen que no tienen dato.
    assert [t["clave"] for t in tarjetas if t["con_datos"]] == ["piramide"]
    assert piramide["motivo_sin_dato"] is None
    assert "Censo 2020" in next(t for t in tarjetas if t["clave"] == "urbana")["nota"]
    assert all(t["motivo_sin_dato"] for t in tarjetas if not t["con_datos"])
    # E13, sesión 5 (decisión del usuario): la confianza son barras en % con alto fijo, ya no un medidor.
    confianza = next(t for t in tarjetas if t["clave"] == "confianza")
    assert (confianza["tipo"], confianza["alto_px"]) == ("barras_h", 460)


def test_la_poblacion_de_la_portada_coincide_con_oro(api: Client) -> None:
    indice = _json(api, "/api/estado/indice")
    assert indice["indicador_poblacion"] == "I-001.POBTOT"
    poblacion = indice["poblacion"]
    assert Decimal(poblacion["valor"]) == _sql("I-001.POBTOT") == Decimal(POBLACION)
    assert (poblacion["unidad"], poblacion["periodo"], poblacion["fuente"], poblacion["fecha_corte"]) == (
        "personas",
        "2025",
        "INEGI",
        "2025-10-15",
    )
    assert _json(api, f"/api/dato/{poblacion['dato_id']}")


def test_el_titular_del_tema_usa_la_reserva_mientras_falta_su_fuente(api: Client) -> None:
    temas = {t["clave"]: t for t in _json(api, "/api/estado/indice")["temas"]}
    seguridad = temas["seguridad"]["titular"]
    assert seguridad["es_reserva"] is True and seguridad["indicador"] == "I-047.PCN_DESP_INSEG"
    assert Decimal(seguridad["valor"]) == _sql("I-047.PCN_DESP_INSEG") == Decimal(CIFRAS["32"])
    # Sin titular ni reserva con dato, la casilla no existe: no se inventa una cifra.
    assert temas["salud"]["titular"] is None
    assert temas["bienestar"]["titular"] is None  # su reserva (agua entubada) no tiene valor cargado


def test_seccion_con_las_series_de_la_piramide_y_los_huecos_en_nulo(api: Client) -> None:
    seccion = _json(api, "/api/estado/secciones/poblacion")
    assert (seccion["clave"], seccion["titulo"]) == ("poblacion", "Población")
    assert [t["clave"] for t in seccion["tarjetas"]] == ["piramide", "urbana", "pobreza", "pea"]
    piramide = seccion["tarjetas"][0]
    assert piramide["categorias"][:2] == ["0-4", "5-9"] and piramide["categorias"][-1] == "75 y más"
    assert len(piramide["categorias"]) == 16
    assert [v["periodo"] for v in piramide["variantes"]] == ["2025"]
    hombres, mujeres = piramide["variantes"][0]["series"]
    assert (hombres["nombre"], mujeres["nombre"]) == ("Hombres", "Mujeres")
    assert Decimal(hombres["datos"][0]) == _sql("I-001.PCN_P_0A4_M")
    assert Decimal(hombres["datos"][1]) == _sql("I-001.PCN_P_5A9_M")
    assert Decimal(mujeres["datos"][0]) == _sql("I-001.PCN_P_0A4_F")
    assert mujeres["datos"][1] is None and mujeres["dato_ids"][1] is None  # sin dato: nulo, nunca cero
    assert hombres["datos"][0] == "4.1"  # texto decimal exacto, sin ceros de relleno
    assert _json(api, f"/api/dato/{hombres['dato_ids'][0]}")
    assert piramide["marcas"] == ["precision_baja"]
    assert (piramide["fuentes"], piramide["fecha_corte"], piramide["motivo_sin_dato"]) == (
        ["INEGI"],
        "2025-10-15",
        None,
    )


def test_una_tarjeta_sin_datos_viaja_vacia_y_con_su_motivo(api: Client) -> None:
    tarjetas = {t["clave"]: t for t in _json(api, "/api/estado/secciones/poblacion")["tarjetas"]}
    pobreza = tarjetas["pobreza"]
    assert (pobreza["variantes"], pobreza["categorias"], pobreza["fuentes"]) == ([], [], [])
    assert "indicadores de pobreza" in pobreza["motivo_sin_dato"]  # con series, pero sin archivo cargado
    assert tarjetas["urbana"]["centro"] == "mayor"
    # Un tema sin ninguna tarjeta con datos se sirve igual, con sus tarjetas en espera.
    bienestar = _json(api, "/api/estado/secciones/bienestar")
    assert [t["motivo_sin_dato"] is not None for t in bienestar["tarjetas"]] == [True]
    confianza = _json(api, "/api/estado/secciones/anticorrupcion")["tarjetas"][2]
    assert (confianza["clave"], confianza["maximo"], confianza["alto_px"]) == ("confianza", "100", 460)


def test_un_tema_que_no_existe_o_un_subtema_dan_404(api: Client) -> None:
    _json(api, "/api/estado/secciones/no-existe", 404)
    _json(api, "/api/estado/secciones/poblacion-st0", 404)


def test_etag_y_cache_privada(api: Client) -> None:
    primera = api.get("/api/estado/secciones/poblacion")
    etag = primera["ETag"]
    assert etag.startswith('"') and primera["Cache-Control"] == "private, max-age=300"
    segunda = api.get("/api/estado/secciones/poblacion", HTTP_IF_NONE_MATCH=etag)
    assert (segunda.status_code, segunda.content, segunda["ETag"]) == (304, b"", etag)
    # Al cambiar un dato cambia la huella: el navegador vuelve a recibir el contenido.
    IndicadorValor.objects.filter(indicador__clave="I-001.PCN_P_0A4_M").update(valor=Decimal("4.2"))
    refrescar_lectura()
    tercera = api.get("/api/estado/secciones/poblacion", HTTP_IF_NONE_MATCH=etag)
    assert tercera.status_code == 200 and tercera["ETag"] != etag
    assert api.get("/api/estado/indice")["ETag"]


def test_el_operador_oculta_una_tarjeta_o_un_tema_sin_tocar_la_semilla(api: Client) -> None:
    EstadoTarjeta.objects.filter(clave="pea").update(visible=False)
    EstadoTema.objects.filter(clave="bienestar").update(visible=False)
    indice = _json(api, "/api/estado/indice")
    assert "bienestar" not in [t["clave"] for t in indice["temas"]]
    claves = [tj["clave"] for t in indice["temas"] for st in t["subtemas"] for tj in st["tarjetas"]]
    assert "pea" not in claves and "programas" not in claves and len(claves) == 25
    _json(api, "/api/estado/secciones/bienestar", 404)
    cargar_estado()  # volver a sembrar no deshace lo que ocultó el operador
    assert not EstadoTarjeta.objects.get(clave="pea").visible

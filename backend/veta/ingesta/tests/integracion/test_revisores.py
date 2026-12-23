"""Integración (PostGIS real), E6 sesión 2: revisores de M-01, M-02 y M-04 contra un servidor local.

De punta a punta con la tarea `revisar_conjunto_tarea`: la red (local), el registrador (ficha, filtro RT-13,
huella, ETag) y bronce. Nada sale a la red. Los cuerpos son sintéticos con la forma que documenta cada
fuente; las respuestas reales grabadas se prueban en `test_respuestas_grabadas.py`.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.conf import settings

from veta.ingesta.adaptadores.orm.bronce import Conjunto, DominioBloqueado, Fuente, Revision, Version
from veta.ingesta.adaptadores.tareas.revision import revisar_conjunto_tarea
from veta.ingesta.tests.servidor_local import Peticion, Ruta, ServidorLocal, servidor_local
from veta.plataforma.aplicacion.tareas import leer_tarea

pytestmark = pytest.mark.django_db(transaction=True)
AvisoOrm = apps.get_model("plataforma", "AvisoOrm")
UUID = "57fbd692-3e5c-4b1b-8621-694cb3a33035"


@pytest.fixture
def bronce(tmp_path: Path, settings: Any) -> Path:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    return settings.VETA_BRONCE_DIR  # type: ignore[no-any-return]


@pytest.fixture
def servidor() -> Iterator[ServidorLocal]:
    with servidor_local() as s:
        yield s


@pytest.fixture
def fuente(catalogos: None) -> Fuente:
    return Fuente.objects.create(
        clave="F-99", institucion="Fuente de prueba", nivel_id="federal", licencia="Libre uso de prueba"
    )


def _conjunto(fuente: Fuente, mecanismo: str, configuracion: dict[str, Any], **campos: Any) -> Conjunto:
    datos: dict[str, Any] = {
        "nombre": f"Conjunto {mecanismo}",
        "mecanismo_id": mecanismo,
        "punto_acceso": "servidor local de prueba",
        "formato_id": "csv",
        "ritmo_id": "mensual",
        "nivel_territorial_id": "municipio",
        "permitido": True,
        "revision_activa": True,
        "configuracion": configuracion,
    }
    datos.update(campos)
    return Conjunto.objects.create(fuente=fuente, **datos)


def _ultima_revision(c: Conjunto) -> Revision:
    return Revision.objects.filter(conjunto=c).order_by("-momento", "-pk").first()  # type: ignore[return-value]


# ------------------------------------------------------------------------------------------------- M-01
CSV = b"cve_mun,valor\n32001,10\n32002,20\n"


def test_m01_baja_registra_con_etag_y_la_segunda_vez_no_baja_nada(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path
) -> None:
    encabezados = {"ETag": '"v1"', "Last-Modified": "Wed, 21 Oct 2026 07:28:00 GMT"}
    servidor.agregar({"/datos/sequia.csv": Ruta(CSV, 200, encabezados)})
    c = _conjunto(fuente, "M-01", {"url": servidor.url("/datos/sequia.csv")})

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    version = Version.objects.get(conjunto=c)
    assert (version.etag, version.mecanismo_usado_id, version.obtenido_por) == (
        '"v1"',
        "M-01",
        "sistema:revision",
    )
    assert version.last_modified is not None and str(version.fecha_publicacion) == "2026-10-21"
    assert version.ficha["url_origen"] == servidor.url("/datos/sequia.csv")
    assert version.ficha["licencia"] == "Libre uso de prueba"
    assert (bronce / version.ruta).read_bytes() == CSV

    assert revisar_conjunto_tarea(c.pk) == "sin_cambios"
    revision = _ultima_revision(c)
    assert (revision.codigo_http, revision.criterio) == (304, "etag")
    pedidas = servidor.pedidas("/datos/")
    assert pedidas[-1].encabezados.get("if-none-match") == '"v1"'
    assert Version.objects.filter(conjunto=c).count() == 1
    assert pedidas[0].encabezados["user-agent"] == settings.VETA_RED_AGENTE


def test_m01_con_datos_personales_se_rechaza_sin_reintentar(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path
) -> None:
    servidor.agregar({"/p.csv": Ruta(b"cve_mun,CURP\n32001,XXXX\n", 200, {"ETag": '"p"'})})
    c = _conjunto(fuente, "M-01", {"url": servidor.url("/p.csv")})
    assert revisar_conjunto_tarea(c.pk) == "fallo"
    assert not Version.objects.filter(conjunto=c).exists()
    assert AvisoOrm.objects.filter(tipo_id="archivo_rechazado").exists()
    assert not list(Path(bronce).rglob("*.csv")) if Path(bronce).exists() else True


def test_servidor_que_no_responde_agota_reintentos_y_avisa(fuente: Fuente, servidor: ServidorLocal) -> None:
    servidor.agregar({"/caido.csv": Ruta(b"error", 503)})
    c = _conjunto(fuente, "M-01", {"url": servidor.url("/caido.csv")}, max_intentos=2)
    assert revisar_conjunto_tarea(c.pk) == "reintento"
    tarea = leer_tarea(f"revisar_conjunto:{c.pk}")
    assert tarea is not None and tarea.proximo_intento is not None
    assert revisar_conjunto_tarea(c.pk) == "fallo"
    c.refresh_from_db()
    assert c.estado_fuente_id == "fallando"
    assert AvisoOrm.objects.filter(tipo_id="tarea_fallida").count() == 1
    assert _ultima_revision(c).codigo_http == 503


# -------------------------------------------------------------------------------- bloqueos y pausas
def test_ieez_bloqueado_queda_en_pausa_sin_ninguna_peticion(fuente: Fuente, servidor: ServidorLocal) -> None:
    DominioBloqueado.objects.create(dominio="127.0.0.1", motivo="prueba de R1")
    c = _conjunto(fuente, "M-01", {"url": servidor.url("/computos.xlsx")})
    assert revisar_conjunto_tarea(c.pk) == "pausada"
    assert servidor.peticiones == []
    c.refresh_from_db()
    assert c.estado_fuente_id == "pausada"
    assert AvisoOrm.objects.filter(tipo_id="acceso_no_permitido").count() == 1
    assert revisar_conjunto_tarea(c.pk) == "pausada"
    assert AvisoOrm.objects.filter(tipo_id="acceso_no_permitido").count() == 1  # un solo aviso


def test_robots_que_prohibe_solo_deja_una_nota(fuente: Fuente, bronce: Path) -> None:
    with servidor_local("User-agent: *\nDisallow: /\n") as s:
        s.agregar({"/a.csv": Ruta(CSV, 200, {"ETag": '"r"'})})
        c = _conjunto(fuente, "M-01", {"url": s.url("/a.csv")})
        assert revisar_conjunto_tarea(c.pk) == "descargada"
    assert "robots.txt" in (_ultima_revision(c).error or "")
    assert not AvisoOrm.objects.filter(tipo_id="acceso_no_permitido").exists()


def test_403_es_un_bloqueo_que_no_se_evade(fuente: Fuente, servidor: ServidorLocal) -> None:
    servidor.agregar({"/a.csv": Ruta(b"prohibido", 403)})
    c = _conjunto(fuente, "M-01", {"url": servidor.url("/a.csv")})
    assert revisar_conjunto_tarea(c.pk) == "pausada"
    assert len(servidor.pedidas("/a.csv")) == 1
    assert AvisoOrm.objects.filter(tipo_id="acceso_no_permitido").exists()


def test_configuracion_incompleta_queda_en_pausa(fuente: Fuente, servidor: ServidorLocal) -> None:
    c = _conjunto(fuente, "M-04", {"pagina": servidor.url("/p.html")})
    assert revisar_conjunto_tarea(c.pk) == "pausada"
    assert servidor.peticiones == []
    assert "patron_enlace" in (_ultima_revision(c).error or "")
    assert AvisoOrm.objects.filter(tipo_id="configuracion_incompleta").count() == 1


# ------------------------------------------------------------------------------------------- Banxico
def _banxico(fecha: str, *ids: str) -> bytes:
    series = [
        {"idSerie": i, "titulo": f"Remesas {i}", "datos": [{"fecha": fecha, "dato": "1.5"}]} for i in ids
    ]
    return json.dumps({"bmx": {"series": series}}).encode()


@pytest.fixture
def token_banxico(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("VETA_TOKEN_BANXICO", "token-banxico-de-prueba")
    return "token-banxico-de-prueba"


def test_banxico_por_lotes_con_token_en_encabezado_y_sin_cambio_no_baja(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path, token_banxico: str
) -> None:
    base = "/SieAPIRest/service/v1/"
    servidor.agregar(
        {
            f"{base}series/SE1,SE2/datos/oportuno": Ruta(_banxico("01/04/2026", "SE1", "SE2")),
            f"{base}series/SE3/datos/oportuno": Ruta(_banxico("01/01/2026", "SE3")),
            f"{base}series/SE1,SE2/datos": Ruta(_banxico("01/04/2026", "SE1", "SE2")),
            f"{base}series/SE3/datos": Ruta(_banxico("01/01/2026", "SE3")),
        }
    )
    config = {
        "api": "banxico",
        "series": ["SE1", "SE2", "SE3"],
        "series_por_peticion": 2,
        "base": servidor.url(base),
    }
    c = _conjunto(fuente, "M-02", config, secreto_token="VETA_TOKEN_BANXICO", formato_id="json")

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    version = Version.objects.get(conjunto=c)
    assert str(version.fecha_corte) == "2026-04-01"
    contenido = json.loads((bronce / version.ruta).read_text(encoding="utf-8"))
    assert contenido["formato"] == "veta-api-1" and len(contenido["consultas"]) == 2
    assert all(p.encabezados.get("bmx-token") == token_banxico for p in servidor.pedidas(base))
    assert all(token_banxico not in p.ruta for p in servidor.peticiones)
    assert token_banxico not in (bronce / version.ruta).read_text(encoding="utf-8")

    assert revisar_conjunto_tarea(c.pk) == "sin_cambios"
    assert _ultima_revision(c).criterio == "ultimo_dato"
    assert len([p for p in servidor.pedidas(base) if not p.ruta.endswith("oportuno")]) == 2


def test_banxico_limite_de_consultas_espera_sin_gastar_intentos(
    fuente: Fuente, servidor: ServidorLocal, token_banxico: str
) -> None:
    cuerpo = {"error": {"mensaje": "Límite de consultas superado.", "timeReset": 1, "secondsToReset": 54}}
    servidor.agregar(
        {"/b/series/SE1/datos/oportuno": Ruta(json.dumps(cuerpo).encode(), 400, {"Bmx-secondsToReset": "54"})}
    )
    config = {"api": "banxico", "series": ["SE1"], "base": servidor.url("/b/")}
    c = _conjunto(fuente, "M-02", config, secreto_token="VETA_TOKEN_BANXICO", max_intentos=1)
    assert revisar_conjunto_tarea(c.pk) == "reintento"
    tarea = leer_tarea(f"revisar_conjunto:{c.pk}")
    assert tarea is not None and tarea.proximo_intento is not None and tarea.intentos == 0
    assert not AvisoOrm.objects.filter(tipo_id="tarea_fallida").exists()


def test_token_rechazado_deja_en_pausa(fuente: Fuente, servidor: ServidorLocal, token_banxico: str) -> None:
    servidor.agregar({"/b/series/SE1/datos/oportuno": Ruta(b'{"error": "token"}', 401)})
    config = {"api": "banxico", "series": ["SE1"], "base": servidor.url("/b/")}
    c = _conjunto(fuente, "M-02", config, secreto_token="VETA_TOKEN_BANXICO")
    assert revisar_conjunto_tarea(c.pk) == "pausada"
    assert AvisoOrm.objects.filter(tipo_id="configuracion_incompleta").count() == 1


# --------------------------------------------------------------------------------------------- INEGI
def _inegi(actualizacion: str, *periodos: str) -> bytes:
    observaciones = [
        {"TIME_PERIOD": p, "OBS_VALUE": "10.0000", "OBS_STATUS": "3", "COBER_GEO": "00"} for p in periodos
    ]
    serie = {
        "INDICADOR": "1002000001",
        "FREQ": "7",
        "LASTUPDATE": actualizacion,
        "OBSERVATIONS": observaciones,
    }
    return json.dumps({"Header": {"Name": "Datos"}, "Series": [serie]}).encode()


def test_inegi_con_token_oculto_y_lastupdate(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = "00000000-1111-2222-3333-444444444444"
    monkeypatch.setenv("VETA_TOKEN_INEGI", token)
    base = "/jsonxml/INDICATOR/1002000001/es/00"
    servidor.agregar(
        {
            f"{base}/true/BISE/2.0/{token}?type=json": Ruta(_inegi("24/09/2026 12:00:00 a. m.", "2025")),
            f"{base}/false/BISE/2.0/{token}?type=json": Ruta(
                _inegi("24/09/2026 12:00:00 a. m.", "2020", "2025")
            ),
        }
    )
    config = {
        "api": "inegi",
        "indicadores": ["1002000001"],
        "area": "00",
        "fuente": "BISE",
        "base": servidor.url("/jsonxml/"),
    }
    c = _conjunto(fuente, "M-02", config, secreto_token="VETA_TOKEN_INEGI", ritmo_id="anual")

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    version = Version.objects.get(conjunto=c)
    assert str(version.fecha_corte) == "2025-12-31"
    texto = (bronce / version.ruta).read_text(encoding="utf-8")
    assert token not in texto and token not in json.dumps(version.ficha)
    assert _ultima_revision(c).metadata_modified is not None

    assert revisar_conjunto_tarea(c.pk) == "sin_cambios"
    assert _ultima_revision(c).criterio == "metadata_modified"


# ------------------------------------------------------------------------------------------ DataStore
def _registros(peticion: Peticion) -> Ruta:
    desplazamiento = int(peticion.ruta.split("offset=")[1].split("&")[0])
    filas = [{"Clave_Ent": "32", "Total": n} for n in range(5)][desplazamiento : desplazamiento + 2]
    return Ruta(json.dumps({"success": True, "result": {"records": filas, "total": 5}}).encode())


def test_datastore_pide_solo_los_campos_permitidos_por_paginas(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path
) -> None:
    meta = {
        "success": True,
        "result": {"last_modified": "2026-01-15T10:20:30.123456", "metadata_modified": None},
    }
    servidor.agregar({f"/api/resource_show?id={UUID}": Ruta(json.dumps(meta).encode())})
    for desplazamiento in (0, 2, 4):
        ruta = (
            f"/api/datastore_search?resource_id={UUID}&fields=Clave_Ent%2CTotal&limit=2"
            f"&filters=%7B%22Clave_Ent%22%3A%2232%22%7D&offset={desplazamiento}"
        )
        servidor.agregar({ruta: _registros})
    config = {
        "api": "datastore",
        "resource_id": UUID,
        "filtros": {"Clave_Ent": "32"},
        "limite": 2,
        "base": servidor.url("/api/"),
    }
    c = _conjunto(fuente, "M-02", config, campos_permitidos=["Clave_Ent", "Total"])

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    pedidas = [p.ruta for p in servidor.pedidas("/api/datastore_search")]
    assert len(pedidas) == 3 and all("fields=Clave_Ent%2CTotal" in p for p in pedidas)
    contenido = json.loads((bronce / Version.objects.get(conjunto=c).ruta).read_text(encoding="utf-8"))
    total = sum(len(q["respuesta"]["result"]["records"]) for q in contenido["consultas"])
    assert total == 5

    assert revisar_conjunto_tarea(c.pk) == "sin_cambios"
    assert _ultima_revision(c).criterio == "metadata_modified"


def test_datastore_sin_campos_permitidos_no_consulta(fuente: Fuente, servidor: ServidorLocal) -> None:
    config = {"api": "datastore", "resource_id": UUID, "base": servidor.url("/api/")}
    c = _conjunto(fuente, "M-02", config)
    assert revisar_conjunto_tarea(c.pk) == "pausada"
    assert servidor.peticiones == []


# ----------------------------------------------------------------------------------------------- M-04
def test_m04_elige_el_adjunto_mas_reciente(fuente: Fuente, servidor: ServidorLocal, bronce: Path) -> None:
    html = (
        b'<a href="/docs/Base_202512.csv">dic</a> <a href="/docs/Base_202603.csv">mar</a>'
        b'<a href="/docs/otro.pdf">pdf</a>'
    )
    servidor.agregar(
        {
            "/pagina.aspx": Ruta(html, 200, {"Content-Type": "text/html; charset=utf-8"}),
            "/docs/Base_202603.csv": Ruta(CSV, 200, {"ETag": '"m"'}),
        }
    )
    config = {"pagina": servidor.url("/pagina.aspx"), "patron_enlace": r"Base_(\d{6})\.csv$"}
    c = _conjunto(fuente, "M-04", config)
    assert revisar_conjunto_tarea(c.pk) == "descargada"
    version = Version.objects.get(conjunto=c)
    assert version.nombre_original == "Base_202603.csv"
    assert [p.ruta for p in servidor.pedidas("/docs/")] == ["/docs/Base_202603.csv"]


def test_m04_sin_enlace_que_cumpla_el_patron_falla(fuente: Fuente, servidor: ServidorLocal) -> None:
    servidor.agregar({"/pagina.aspx": Ruta(b"<a href='/x.pdf'>x</a>")})
    config = {"pagina": servidor.url("/pagina.aspx"), "patron_enlace": r"\.xlsx$"}
    c = _conjunto(fuente, "M-04", config, max_intentos=1)
    assert revisar_conjunto_tarea(c.pk) == "fallo"
    assert "patrón" in (_ultima_revision(c).error or "")

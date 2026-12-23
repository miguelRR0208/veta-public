"""Transversal (PostGIS real): API del discurso y las visitas de un municipio, y el visor de evidencia.

Rutas (UI-04, RF-M1-02, RF-M2-01): `/api/ficha/{cvegeo}/discurso`, `/api/ficha/{cvegeo}/visitas` y
`/api/evidencia/{tipo}/{clave}`. Se corre la cadena real para dejar los hechos y las vistas de lectura en la
base. Datos sintéticos: ningún nombre, medio ni cifra sale de la campaña real.
"""

from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import transaction
from django.test import Client

from veta.compartido.eventos import EventoDominio
from veta.entorno.tests.integracion.test_importacion_discurso import _af, _csv, _doc, _miembros, _version
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.plataforma.aplicacion import operacion

Conjunto = apps.get_model("ingesta", "Conjunto")

pytestmark = pytest.mark.django_db(transaction=True)

COLUMNAS_EVENTO = [
    "evento_id",
    "actor_id",
    "fecha",
    "fecha_es_publicacion",
    "municipio_clave",
    "localidad",
    "tipo",
    "con_quien",
    "doc_id",
    "notas",
]


def _evento(n: int, **cambios: str) -> dict[str, str]:
    return {
        "evento_id": f"ev-000{n}",
        "actor_id": "actor_a",
        "fecha": f"2026-10-1{n}",
        "fecha_es_publicacion": "no",
        "municipio_clave": "32010",
        "localidad": "",
        "tipo": "reunion",
        "con_quien": "",
        "doc_id": "d-1",
        "notas": "",
        **cambios,
    }


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Any) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _despachar_todo() -> None:
    for _ in range(6):
        if despachar_outbox().entregados == 0:
            return


@pytest.fixture
def api(conjunto: Any, settings: Any, cliente_verificado: Client) -> Client:
    """El paquete mínimo con un medio propio (d-2) y tres eventos, ya recorrida la cadena."""
    miembros = _miembros(
        documentos=[_doc(1), _doc(2, medio="Medio P", medio_propio="si")],
        afirmaciones=[
            _af(1),
            _af(2, "d-2", localizador="00:00:10", municipios_clave="32010;32056"),
            _af(3, "d-1", localizador="§2", tema="campo", municipios_clave="14025"),
        ],
    )
    miembros["catalogos/medios.csv"] = _csv(
        [
            {"medio": "Medio A", "dominio": "a.mx", "medio_propio": "no", "metodo": "wp_api", "notas": ""},
            {"medio": "Medio P", "dominio": "p.mx", "medio_propio": "si", "metodo": "wp_api", "notas": ""},
        ]
    )
    miembros["tablas/eventos.csv"] = _csv(
        [
            _evento(1, con_quien="Actor B"),
            _evento(2, fecha_es_publicacion="si", localidad="Una localidad", doc_id="d-2"),
            _evento(3, municipio_clave="32056"),
            _evento(4, municipio_clave=""),
        ],
        COLUMNAS_EVENTO,
    )
    v = _version(conjunto, settings, miembros)
    with transaction.atomic():
        operacion.publicar(
            EventoDominio(
                "fuente.version_cargada", {"version_id": v, "conjunto_id": conjunto.pk}, f"version:{v}"
            )
        )
    _despachar_todo()
    return cliente_verificado


def _json(cliente: Client, ruta: str, estado: int = 200) -> Any:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == estado, (ruta, respuesta.content[:300])
    return respuesta.json()


@pytest.mark.parametrize(
    "ruta",
    [
        "/api/ficha/32010/discurso",
        "/api/ficha/32010/visitas",
        "/api/evidencia/afirmacion/lote_001-001",
    ],
)
def test_sin_segundo_factor_no_hay_datos(client: Client, catalogos: None, ruta: str) -> None:
    assert client.get(ruta).status_code == 401


# --- lo que se dice


def test_el_discurso_de_un_municipio_cuenta_lo_que_hay_con_el_medio_propio_aparte(api: Client) -> None:
    d = _json(api, "/api/ficha/32010/discurso")
    assert d["cvegeo"] == "32010"
    assert (d["afirmaciones"], d["documentos"], d["actores"], d["en_medio_propio"]) == (2, 2, 1, 1)
    assert (d["primera_fecha"], d["ultima_fecha"]) == ("2026-10-01", "2026-10-02")
    (tema,) = d["temas"]
    assert (tema["clave"], tema["afirmaciones"]) == ("agua", 2)
    (conteo,) = tema["actores"]
    assert conteo["actor"] == {"clave": "actor_a", "nombre": "Actor A", "tipo": "contendiente"}
    assert (conteo["afirmaciones"], conteo["en_medio_propio"], conteo["documentos"]) == (2, 1, 2)


def test_las_afirmaciones_recientes_llevan_su_documento_y_su_localizador(api: Client) -> None:
    d = _json(api, "/api/ficha/32010/discurso")
    ids = [a["afirmacion_id"] for a in d["recientes"]]
    assert ids == ["lote_001-002", "lote_001-001"]  # la más reciente primero
    primera = d["recientes"][0]
    assert primera["localizador"] == "00:00:10"
    assert primera["documento"]["medio"] == "Medio P" and primera["documento"]["medio_propio"] is True
    assert primera["documento"]["doc_id"] == "d-2" and primera["documento"]["texto_disponible"] is True
    assert d["recientes"][1]["documento"]["medio_propio"] is False


def test_un_municipio_de_otro_estado_o_sin_datos_responde_en_ceros(api: Client) -> None:
    sin = _json(api, "/api/ficha/32001/discurso")
    assert (sin["afirmaciones"], sin["documentos"], sin["actores"], sin["temas"], sin["recientes"]) == (
        0,
        0,
        0,
        [],
        [],
    )
    assert sin["primera_fecha"] is None
    jalisco = _json(api, "/api/ficha/14025/discurso")
    assert jalisco["afirmaciones"] == 1 and jalisco["temas"][0]["clave"] == "campo"


def test_una_clave_que_no_es_de_municipio_se_rechaza(api: Client) -> None:
    for ruta in ("/api/ficha/32/discurso", "/api/ficha/abcde/discurso", "/api/ficha/320101/discurso"):
        assert api.get(ruta).status_code == 422, ruta


# --- visitas


def test_las_visitas_de_un_municipio_distinguen_la_fecha_del_evento_de_la_de_publicacion(api: Client) -> None:
    v = _json(api, "/api/ficha/32010/visitas")
    assert v["cvegeo"] == "32010"
    assert (v["total"], v["con_fecha_del_evento"], v["con_fecha_de_publicacion"]) == (2, 1, 1)
    assert (v["primera_fecha"], v["ultima_fecha"]) == ("2026-10-11", "2026-10-12")
    assert v["por_actor"] == [
        {"actor": {"clave": "actor_a", "nombre": "Actor A", "tipo": "contendiente"}, "visitas": 2}
    ]
    assert [x["evento_id"] for x in v["visitas"]] == ["ev-0002", "ev-0001"]  # la más reciente primero
    publicada, confirmada = v["visitas"]
    assert publicada["fecha_es_publicacion"] is True and publicada["localidad"] == "Una localidad"
    assert publicada["medio"] == "Medio P" and publicada["medio_propio"] is True
    assert confirmada["fecha_es_publicacion"] is False and confirmada["medio_propio"] is False
    assert confirmada["con_quien"] == ["Actor B"]
    assert confirmada["documento_titulo"] == "Titular uno" and confirmada["tipo"] == "reunion"


def test_un_evento_sin_municipio_no_sale_en_ninguna_ficha(api: Client) -> None:
    todas = [
        e["evento_id"]
        for c in ("32010", "32056", "32001")
        for e in _json(api, f"/api/ficha/{c}/visitas")["visitas"]
    ]
    assert sorted(todas) == ["ev-0001", "ev-0002", "ev-0003"]


def test_un_municipio_sin_visitas_responde_en_ceros(api: Client) -> None:
    v = _json(api, "/api/ficha/32001/visitas")
    assert (v["total"], v["visitas"], v["por_actor"], v["primera_fecha"]) == (0, [], [], None)
    assert api.get("/api/ficha/zzzzz/visitas").status_code == 422


# --- visor de evidencia


def test_una_afirmacion_abre_su_documento_en_el_parrafo_con_su_contexto(api: Client) -> None:
    e = _json(api, "/api/evidencia/afirmacion/lote_001-001")
    assert (e["tipo"], e["clave"], e["localizador"]) == ("afirmacion", "lote_001-001", "§1")
    assert e["documento"]["doc_id"] == "d-1" and e["documento"]["medio_propio"] is False
    assert e["actor"]["clave"] == "actor_a"
    assert e["estado_verificacion"] == "por_verificar_fuente"
    destacados = [f["localizador"] for f in e["contexto"] if f["destacado"]]
    assert destacados == ["§1"]
    assert [f["localizador"] for f in e["contexto"]] == ["titular", "§1", "§2"]  # con un vecino a cada lado
    assert "El agua es un derecho" in next(f["texto"] for f in e["contexto"] if f["destacado"])


def test_una_afirmacion_de_video_abre_en_el_minuto_y_marca_el_medio_propio(api: Client) -> None:
    e = _json(api, "/api/evidencia/afirmacion/lote_001-002")
    assert e["localizador"] == "00:00:10"
    assert e["documento"]["medio_propio"] is True and e["documento"]["medio"] == "Medio P"
    assert [f["localizador"] for f in e["contexto"] if f["destacado"]] == ["00:00:10"]


def test_cada_tipo_de_evidencia_se_abre_con_lo_suyo(api: Client) -> None:
    resultado = _json(api, "/api/evidencia/encuesta_resultado/res_001")
    assert resultado["relacionadas"] == [{"tipo": "encuesta", "clave": "enc_a_oct26"}]
    assert resultado["documento"]["doc_id"] == "d-1"
    assert {"clave": "valor", "valor": "33.1"} in resultado["datos"]

    encuesta = _json(api, "/api/evidencia/encuesta/enc_a_oct26")
    assert {"clave": "casa", "valor": "Casa A"} in encuesta["datos"]

    cifra = _json(api, "/api/evidencia/cifra_citada/cif-001")
    assert cifra["relacionadas"] == [{"tipo": "afirmacion", "clave": "lote_001-001"}]
    assert cifra["localizador"] == "§1" and {"clave": "valor_maximo", "valor": "12"} in cifra["datos"]

    propuesta = _json(api, "/api/evidencia/propuesta/prop-a-01")
    assert propuesta["relacionadas"] == [{"tipo": "afirmacion", "clave": "lote_001-001"}]

    trayectoria = _json(api, "/api/evidencia/trayectoria/t-1")
    assert trayectoria["fuente_url"] == "https://gaceta.example/1" and trayectoria["documento"] is None


def test_un_evento_abre_el_documento_que_lo_respalda_sin_inventar_un_parrafo(api: Client) -> None:
    e = _json(api, "/api/evidencia/evento/ev-0002")
    assert e["documento"]["doc_id"] == "d-2" and e["documento"]["medio_propio"] is True
    assert e["localizador"] is None and e["contexto"] == []
    assert {"clave": "fecha_es_publicacion", "valor": "si"} in e["datos"]


@pytest.mark.parametrize(
    "ruta",
    [
        "/api/evidencia/afirmacion/no-existe",
        "/api/evidencia/evento/no-existe",
        "/api/evidencia/tipo_raro/lote_001-001",
        "/api/evidencia/resultado_electoral/1",
        "/api/evidencia/indicador_valor/1",
    ],
)
def test_lo_que_no_existe_o_no_se_abre_todavia_es_404(api: Client, ruta: str) -> None:
    assert api.get(ruta).status_code == 404

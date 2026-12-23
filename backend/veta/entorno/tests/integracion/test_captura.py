"""Captura por fragmento y demanda ciudadana contra PostGIS (E10, sesión 2).

Datos sintéticos: actores, medios, municipios y textos inventados. Los valores esperados salen de los datos
de prueba (palabras, coincidencia calculada con `cobertura_de_cita`), nunca escritos a mano.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import transaction
from django.test import Client

from veta.entorno.adaptadores.orm.discurso import (
    Afirmacion,
    AfirmacionMunicipio,
    Blanco,
    CifraCitada,
    Documento,
    DocumentoTexto,
    Fragmento,
    Medio,
    TemaDiscurso,
)
from veta.entorno.adaptadores.orm.lectura import refrescar_lectura
from veta.entorno.adaptadores.orm.recoleccion import (
    DemandaCiudadana,
    DocumentoCrudo,
    LoteCaptura,
    LoteDocumento,
    Percepcion,
    ValorPropuesto,
)
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.semillas import parametros
from veta.entorno.aplicacion import captura as casos
from veta.entorno.dominio.anonimizacion import MARCA
from veta.entorno.dominio.captura import EntradaAfirmacion
from veta.entorno.dominio.fragmentos import cobertura_de_cita
from veta.entorno.tests.integracion.test_importacion_discurso import _version
from veta.plataforma.aplicacion.eventos import suscriptores
from veta.territorial.aplicacion import municipios

Conjunto = apps.get_model("ingesta", "Conjunto")
Outbox = apps.get_model("plataforma", "OutboxOrm")

pytestmark = pytest.mark.django_db(transaction=True)

MUNICIPIOS = {"32010": "Municipio Uno", "32056": "Municipio Dos"}
NOMBRE_PUBLICO = "Ana Pérez Luna"  # sintético: lo que el detector marcaría


class _Municipios:
    def nombres_municipios(self) -> dict[str, str]:
        return {**MUNICIPIOS, "14025": "Fuera"}


@pytest.fixture(autouse=True)
def _catalogo_municipal() -> Iterator[None]:
    anterior = municipios._lector
    municipios.configurar(_Municipios())
    yield
    municipios.configurar(anterior)


@pytest.fixture(autouse=True)
def _vistas_vacias(transactional_db: None) -> Iterator[None]:
    """Al terminar, las vistas de lectura quedan vacías. Vaciar las tablas entre pruebas no toca las vistas
    materializadas, y una vista llena con tablas vacías no se restaura igual (prueba de respaldos de E6)."""
    yield
    AfirmacionMunicipio.objects.all().delete()
    DemandaCiudadana.objects.all().delete()
    refrescar_lectura()


@pytest.fixture
def base(catalogos: None, actores_base: dict[str, int], settings: Any, tmp_path: Path) -> dict[str, Any]:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    # Una corrida de recolección (sesión 3) es una versión de otro conjunto que el paquete (F-40).
    otro = Conjunto.objects.exclude(fuente__clave="F-40").order_by("pk").first()
    version = _version(otro, settings, {"corrida.txt": "x"})
    medios = {
        "uno": Medio.objects.create(
            clave="diario_uno", nombre="Diario Uno", dominio="uno.example", metodo_id="web"
        ),
        "propio": Medio.objects.create(
            clave="medio_p", nombre="Medio P", dominio="p.example", metodo_id="web", es_propio=True
        ),
    }
    for clave, descripcion in (("agua", "Agua"), ("seguridad", "Seguridad")):
        TemaDiscurso.objects.create(clave=clave, descripcion=descripcion, ambito="Agua")
    Blanco.objects.create(clave="gobierno_estatal", tipo_id="gobierno", descripcion="Gobierno estatal")
    return {"version": version, "medios": medios}


def _pieza(
    base: dict[str, Any],
    doc_id: str,
    parrafos: list[str],
    *,
    relevancia: dict[str, str] | None = None,
    medio: str | None = "uno",
    representante: bool = True,
    tipo_pieza: str = "nota",
    marcas: list[dict[str, Any]] | None = None,
    fecha: datetime | None = None,
) -> DocumentoTexto:
    crudo = DocumentoCrudo.objects.create(
        doc_id=doc_id,
        mecanismo_id="google_news",
        url=f"https://uno.example/{doc_id}",
        medio=None if medio is None else base["medios"][medio],
        titulo=f"Titular {doc_id}",
        fecha_publicacion=fecha or datetime(2026, 11, 2, 12, tzinfo=UTC),
        estado_texto_id="ok",
        version_id=base["version"],
    )
    texto = DocumentoTexto.objects.create(
        documento_crudo=crudo,
        version_id=base["version"],
        palabras=sum(len(p.split()) for p in parrafos),
        tipo_pieza_id=tipo_pieza,
        relevancia={
            a: {"nivel": n, "menciones": 1}
            for a, n in (relevancia or {"candidato_a": "protagonista"}).items()
        },
        es_representante=representante,
        por_revisar_anonimizacion=marcas or [],
    )
    Fragmento.objects.create(documento_texto=texto, localizador="titular", orden=1, texto=crudo.titulo)
    for i, p in enumerate(parrafos, 1):
        Fragmento.objects.create(documento_texto=texto, localizador=f"§{i}", orden=i + 1, texto=p)
    return texto


P1 = "El aspirante dijo que construirá una presa en el municipio."
P2 = "Vecinos se quejaron de la falta de agua desde hace meses."


def _armar() -> tuple[list[str], list[str]]:
    return casos.armar_lotes(RepositorioCapturaOrm(), parametros(), hoy=datetime(2026, 11, 9).date())


# ---------------------------------------------------------------------------------------------- lotes


def test_armar_lotes_selecciona_sube_a_oro_y_no_repite(base: dict[str, Any]) -> None:
    _pieza(base, "p-1", [P1, P2])
    _pieza(base, "p-2", [P1], relevancia={"rival_a": "mencionado"}, tipo_pieza="columna")
    _pieza(base, "p-ruido", [P2], relevancia={"candidato_a": "ruido"})
    _pieza(base, "p-copia", [P1], representante=False)
    _pieza(base, "p-referente", [P1], relevancia={"referente_a": "protagonista"})  # no es contendiente

    creados, avisos = _armar()
    assert creados == ["prensa-2026-0001"] and avisos == []
    lote = LoteCaptura.objects.get(lote_id="prensa-2026-0001")
    docs = list(
        LoteDocumento.objects.filter(lote=lote).values_list("documento_texto__documento__doc_id", "estado")
    )
    assert docs == [("p-1", "pendiente"), ("p-2", "pendiente")]
    esperado = sum(len(p.split()) for p in [P1, P2]) + len(P1.split())
    assert lote.palabras == esperado
    # Sube a oro con la versión de su texto y el formato de su tipo de pieza.
    d2 = Documento.objects.get(doc_id="p-2")
    assert d2.formato_id == "columna" and d2.version_id == base["version"] and d2.tipo_id == "prensa"
    assert not d2.fecha_dudosa and DocumentoCrudo.objects.get(documento=d2).doc_id == "p-2"

    assert _armar() == ([], [])  # idempotente: lo leído no vuelve
    _pieza(base, "p-3", [P2])
    assert _armar()[0] == ["prensa-2026-0002"]


def test_una_pieza_sin_medio_no_entra_y_avisa(base: dict[str, Any]) -> None:
    _pieza(base, "p-sin", [P1], medio=None)
    creados, avisos = _armar()
    assert creados == [] and len(avisos) == 1 and "p-sin" in avisos[0]
    assert not Documento.objects.filter(doc_id="p-sin").exists()


def test_lo_que_ya_leyo_el_prototipo_no_se_vuelve_a_leer(base: dict[str, Any]) -> None:
    Documento.objects.create(
        doc_id="p-1",
        tipo_id="prensa",
        medio=base["medios"]["uno"],
        formato_id="nota",
        fecha="2026-10-01",
        titulo="Del paquete",
        version_id=base["version"],
        primera_version_id=base["version"],
    )
    _pieza(base, "p-1", [P1])
    assert _armar() == ([], [])


# ---------------------------------------------------------------------------------------------- API


def _afirmacion(**cambios: Any) -> dict[str, Any]:
    return {
        "actor": "candidato_a",
        "localizador": "§1",
        "forma": "cita_directa",
        "texto": "construirá una presa en el municipio",
        "tema": "agua",
        "tipo": "propuesta",
        "concrecion": "propuesta",
        "municipios": ["32010"],
        **cambios,
    }


def _post(cliente: Client, ruta: str, datos: dict[str, Any] | None = None) -> Any:
    return cliente.post(f"/api{ruta}", datos or {}, content_type="application/json")


def _eventos(nombre: str) -> list[dict[str, Any]]:
    return list(Outbox.objects.filter(evento=nombre).order_by("id").values_list("carga", flat=True))


def test_captura_completa_por_la_api(base: dict[str, Any], cliente_verificado: Client) -> None:
    _pieza(base, "p-1", [P1, P2])
    _pieza(base, "p-2", [P2])
    r = _post(cliente_verificado, "/captura/lotes/armar")
    assert r.status_code == 200 and r.json()["lotes"] == ["prensa-2026-0001"]

    opciones = cliente_verificado.get("/api/captura/opciones").json()
    assert [m["cvegeo"] for m in opciones["municipios"]] == ["32010", "32056"]  # solo de Zacatecas
    assert {"candidato_a", "rival_a"} <= {a["clave"] for a in opciones["actores"]}
    assert opciones["umbral_cita"] == pytest.approx(parametros().umbral_cita)

    base_ruta = "/captura/lotes/prensa-2026-0001/documentos"
    r = _post(cliente_verificado, f"{base_ruta}/p-1/afirmaciones", _afirmacion())
    assert r.status_code == 200, r.json()
    a = r.json()["afirmacion"]
    assert a["afirmacion_id"] == "prensa-2026-0001-001"
    assert a["coincidencia"] == pytest.approx(round(cobertura_de_cita(_afirmacion()["texto"], P1), 3))
    assert a["estado_verificacion"] == "por_verificar_fuente" and a["avisos"] == []
    assert r.json()["documento"]["estado"] == "capturado"
    guardada = Afirmacion.objects.get(afirmacion_id=a["afirmacion_id"])
    assert guardada.origen_registro_id == "persona" and guardada.version_id == base["version"]
    assert (
        LoteCaptura.objects.get(afirmaciones=guardada).estado_id == "en_captura"
        and guardada.fragmento.localizador == "§1"
    )
    assert _eventos("discurso.afirmacion_aprobada")[0]["afirmacion_id"] == a["afirmacion_id"]

    # RF-G-05: un tema nuevo no pierde la afirmación.
    r = _post(
        cliente_verificado, f"{base_ruta}/p-1/afirmaciones", _afirmacion(forma="parafrasis", tema="Minería")
    )
    assert r.status_code == 200
    nueva = r.json()["afirmacion"]
    assert nueva["tema"] == "por_clasificar" and nueva["propuestos"] == [["tema", "Minería"]]
    assert (
        ValorPropuesto.objects.get(afirmacion__afirmacion_id=nueva["afirmacion_id"]).estado_id == "pendiente"
    )

    # Un localizador que no existe no se acepta (se elige de una lista).
    r = _post(cliente_verificado, f"{base_ruta}/p-1/afirmaciones", _afirmacion(localizador="§9"))
    assert r.status_code == 422 and r.json()["errores"][0].startswith("localizador")

    # Señal ciudadana en dos municipios: una fila por municipio.
    r = _post(
        cliente_verificado,
        f"{base_ruta}/p-1/senales",
        {
            "tipo": "queja",
            "tema": "agua",
            "municipios": ["32010", "32056"],
            "formulada_por": "ciudadania",
            "localizador": "§2",
            "asunto": "  Falta de agua  en las colonias ",
        },
    )
    assert r.status_code == 200 and len(r.json()["senales"]) == 2
    assert {s["asunto"] for s in r.json()["senales"]} == {"Falta de agua en las colonias"}
    assert DemandaCiudadana.objects.filter(documento__doc_id="p-1", vigente=True).count() == 2

    # Quitar una afirmación la deja no vigente; su id no se reutiliza.
    r = _post(cliente_verificado, f"/captura/afirmaciones/{nueva['afirmacion_id']}/quitar")
    assert r.status_code == 200 and len(r.json()["afirmaciones"]) == 1
    r = _post(cliente_verificado, f"{base_ruta}/p-1/afirmaciones", _afirmacion(forma="parafrasis"))
    assert r.json()["afirmacion"]["afirmacion_id"] == "prensa-2026-0001-003"

    # No se termina con documentos pendientes; un documento con capturas no se marca «sin afirmaciones».
    assert _post(cliente_verificado, "/captura/lotes/prensa-2026-0001/terminar").status_code == 409
    r = _post(cliente_verificado, f"{base_ruta}/p-1/estado", {"estado": "sin_afirmaciones"})
    assert r.status_code == 409
    r = _post(cliente_verificado, f"{base_ruta}/p-2/estado", {"estado": "sin_afirmaciones"})
    assert r.status_code == 200 and r.json()["estado"] == "sin_afirmaciones"

    r = _post(cliente_verificado, "/captura/lotes/prensa-2026-0001/terminar")
    assert r.status_code == 200 and r.json()["estado"] == "capturado"
    usuario = cliente_verificado.session["_auth_user_id"]
    assert _eventos("discurso.lote_terminado") == [
        {"lote_id": "prensa-2026-0001", "usuario_id": int(usuario)}
    ]

    # Un lote terminado ya no admite cambios.
    r = _post(cliente_verificado, f"{base_ruta}/p-2/afirmaciones", _afirmacion())
    assert r.status_code == 409

    lista = cliente_verificado.get("/api/captura/lotes").json()
    assert lista[0]["afirmaciones"] == 2 and lista[0]["senales"] == 2 and lista[0]["pendientes"] == 0


def test_los_nombres_marcados_bloquean_la_captura_hasta_resolverse(
    base: dict[str, Any], cliente_verificado: Client
) -> None:
    parrafo = f"Lo dijo {NOMBRE_PUBLICO} en la plaza."
    inicio = parrafo.index(NOMBRE_PUBLICO)
    marca = {"localizador": "§1", "inicio": inicio, "fin": inicio + len(NOMBRE_PUBLICO)}
    _pieza(base, "p-1", [parrafo], marcas=[marca])
    _armar()
    ruta = "/captura/lotes/prensa-2026-0001/documentos/p-1"
    r = _post(cliente_verificado, f"{ruta}/afirmaciones", _afirmacion(forma="parafrasis"))
    assert r.status_code == 409 and "nombre marcado" in r.json()["detail"]

    r = _post(cliente_verificado, f"{ruta}/anonimizacion", {**marca, "decision": "persona"})
    assert r.status_code == 200
    documento = r.json()
    assert documento["marcas"] == []
    assert documento["fragmentos"][1]["texto"] == parrafo.replace(NOMBRE_PUBLICO, MARCA)
    assert NOMBRE_PUBLICO not in r.content.decode()
    assert DocumentoTexto.objects.get(documento_crudo__doc_id="p-1").personas_anonimizadas == 1

    r = _post(cliente_verificado, f"{ruta}/afirmaciones", _afirmacion(forma="parafrasis"))
    assert r.status_code == 200


def test_la_demanda_de_la_ficha_cuenta_documentos_y_medio_propio(
    base: dict[str, Any], cliente_verificado: Client
) -> None:
    _pieza(base, "p-1", [P1, P2])
    _pieza(base, "p-2", [P2], medio="propio")
    _pieza(base, "p-viejo", [P2], fecha=datetime(2025, 1, 10, 12, tzinfo=UTC))
    _armar()
    ruta = "/captura/lotes/prensa-2026-0001/documentos"
    queja = {
        "tipo": "queja",
        "tema": "agua",
        "municipios": ["32010"],
        "formulada_por": "ciudadania",
        "asunto": "Falta de agua",
    }
    for doc in ("p-1", "p-2", "p-viejo"):
        assert (
            _post(cliente_verificado, f"{ruta}/{doc}/senales", {**queja, "localizador": "§1"}).status_code
            == 200
        )
    # Dos señales en la misma nota cuentan un documento.
    _post(cliente_verificado, f"{ruta}/p-1/senales", {**queja, "tipo": "peticion"})
    refrescar_lectura()

    todo = cliente_verificado.get("/api/ficha/32010/demanda?meses=0").json()
    assert todo["senales"] == 4 and todo["documentos"] == 3 and todo["en_medio_propio"] == 1
    agua = todo["temas"][0]
    assert agua["clave"] == "agua" and agua["documentos"] == 3
    assert dict((t, n) for t, n in agua["por_tipo"]) == {"queja": 3, "peticion": 1}
    assert [m["mes"] for m in todo["por_mes"]] == ["2025-01", "2026-11"]
    assert todo["recientes"][0]["fecha"] == "2026-11-02"

    reciente = cliente_verificado.get("/api/ficha/32010/demanda?meses=12").json()
    assert reciente["documentos"] == 2 and reciente["desde"] is not None
    assert cliente_verificado.get("/api/ficha/32056/demanda").json()["senales"] == 0
    assert cliente_verificado.get("/api/ficha/32010/demanda?meses=5").status_code == 422

    senal = todo["recientes"][-1]["senal_id"]
    e = cliente_verificado.get(f"/api/evidencia/senal_ciudadana/{senal}").json()
    assert e["tipo"] == "senal_ciudadana" and e["actor"] is None
    assert e["documento"]["texto_disponible"] is True and e["localizador"] == "§1"
    assert dict((d["clave"], d["valor"]) for d in e["datos"])["municipio"] == "32010"


def _percepcion(**cambios: Any) -> dict[str, Any]:
    return {
        "localizador": "§2",
        "municipio": "32010",
        "sobre": "gobierno_estatal",
        "tono": "desfavorable",
        "quien": "ciudadania",
        "tema": "agua",
        "asunto": "Falta de agua",
        "cita": "se quejaron de la falta de agua",
        **cambios,
    }


def test_la_senal_pide_asunto_y_las_opciones_sugieren_los_ya_usados(
    base: dict[str, Any], cliente_verificado: Client
) -> None:
    _pieza(base, "p-1", [P1, P2])
    _armar()
    ruta = "/captura/lotes/prensa-2026-0001/documentos/p-1"
    senal = {"tipo": "queja", "tema": "agua", "municipios": ["32010"], "formulada_por": "ciudadania"}
    assert _post(cliente_verificado, f"{ruta}/senales", senal).status_code == 422  # falta el asunto
    r = _post(cliente_verificado, f"{ruta}/senales", {**senal, "asunto": "   "})
    assert r.status_code == 422 and r.json()["errores"][0].startswith("asunto")
    r = _post(cliente_verificado, f"{ruta}/senales", {**senal, "asunto": "x" * 121})
    assert r.status_code == 422

    assert cliente_verificado.get("/api/captura/opciones").json()["asuntos"] == []
    assert (
        _post(cliente_verificado, f"{ruta}/senales", {**senal, "asunto": "Falta de agua"}).status_code == 200
    )
    assert (
        _post(
            cliente_verificado, f"{ruta}/percepciones", _percepcion(asunto="Obras sin terminar")
        ).status_code
        == 200
    )
    o = cliente_verificado.get("/api/captura/opciones").json()
    assert [(a["clave"], a["grupo"]) for a in o["asuntos"]] == [
        ("Falta de agua", "agua"),
        ("Obras sin terminar", "agua"),
    ]
    assert {t["clave"] for t in o["tonos_percepcion"]} == {"favorable", "desfavorable", "mixto"}
    assert len(o["quien_percepcion"]) == 6


def test_percepcion_manual_se_guarda_se_cuenta_y_se_quita(
    base: dict[str, Any], cliente_verificado: Client
) -> None:
    _pieza(base, "p-1", [P1, P2])
    _armar()
    lote = "prensa-2026-0001"
    ruta = f"/captura/lotes/{lote}/documentos/p-1"

    r = _post(cliente_verificado, f"{ruta}/percepciones", _percepcion())
    assert r.status_code == 200, r.json()
    cuerpo = r.json()
    assert cuerpo["avisos"] == [] and cuerpo["documento"]["estado"] == "capturado"
    [p] = cuerpo["documento"]["percepciones"]
    assert p["percepcion_id"] == cuerpo["percepcion_id"]
    assert (p["sobre"], p["tono"], p["quien"], p["cvegeo"]) == (
        "gobierno_estatal",
        "desfavorable",
        "ciudadania",
        "32010",
    )
    assert p["cita_coincide"] is True and p["localizador"] == "§2"
    fila = Percepcion.objects.get(pk=p["percepcion_id"])
    assert fila.origen_registro_id == "persona" and fila.lote.lote_id == lote
    assert fila.fecha == Documento.objects.get(doc_id="p-1").fecha and fila.clave_paquete is None
    assert fila.fragmento is not None and fila.fragmento.localizador == "§2"
    assert _eventos("discurso.demanda_registrada")[-1]["percepciones"] == [fila.pk]

    # Estatal, sobre un actor del catálogo y con una cita que no coincide: entra por verificar.
    r = _post(
        cliente_verificado,
        f"{ruta}/percepciones",
        _percepcion(
            municipio=None, sobre="candidato_a", cita="frase que no aparece en el texto de ninguna manera"
        ),
    )
    assert r.status_code == 200 and "por verificar" in r.json()["avisos"][0]
    estatal = Percepcion.objects.get(pk=r.json()["percepcion_id"])
    assert estatal.cvegeo is None and estatal.cita_coincide is False

    # El documento con percepciones no se marca «sin afirmaciones»; el detalle del lote las devuelve.
    assert _post(cliente_verificado, f"{ruta}/estado", {"estado": "sin_afirmaciones"}).status_code == 409
    detalle = cliente_verificado.get(f"/api/captura/lotes/{lote}").json()
    assert len(detalle["documentos"][0]["percepciones"]) == 2

    # Fuera de catálogo (sobre, tono, localizador): 422 con todos los errores juntos.
    r = _post(
        cliente_verificado,
        f"{ruta}/percepciones",
        _percepcion(sobre="juan_perez", tono="x", localizador="§9"),
    )
    assert r.status_code == 422 and {e.split(":")[0] for e in r.json()["errores"]} == {
        "sobre",
        "tono",
        "localizador",
    }

    # Quitarlas deja el documento pendiente; quitar de nuevo no existe.
    assert _post(cliente_verificado, f"/captura/percepciones/{fila.pk}/quitar").status_code == 200
    r = _post(cliente_verificado, f"/captura/percepciones/{estatal.pk}/quitar")
    assert r.status_code == 200 and r.json()["estado"] == "pendiente" and r.json()["percepciones"] == []
    assert _post(cliente_verificado, f"/captura/percepciones/{estatal.pk}/quitar").status_code == 404
    assert not Percepcion.objects.filter(vigente=True).exists()


def test_percepcion_respeta_las_marcas_de_anonimizacion(
    base: dict[str, Any], cliente_verificado: Client
) -> None:
    parrafo = f"Lo dijo {NOMBRE_PUBLICO} en la plaza."
    inicio = parrafo.index(NOMBRE_PUBLICO)
    marca = {"localizador": "§1", "inicio": inicio, "fin": inicio + len(NOMBRE_PUBLICO)}
    _pieza(base, "p-1", [parrafo], marcas=[marca])
    _armar()
    ruta = "/captura/lotes/prensa-2026-0001/documentos/p-1"
    r = _post(
        cliente_verificado, f"{ruta}/percepciones", _percepcion(localizador="§1", cita="Lo dijo en la plaza")
    )
    assert r.status_code == 409 and "nombre marcado" in r.json()["detail"]


def test_suscriptores_de_la_captura() -> None:
    assert "entorno.refrescar_lectura" in [
        n for n, _ in suscriptores.suscriptores("discurso.afirmacion_aprobada")
    ]
    assert "entorno.refrescar_lectura" in [
        n for n, _ in suscriptores.suscriptores("discurso.demanda_registrada")
    ]
    assert "hallazgos.reglas_del_discurso" in [
        n for n, _ in suscriptores.suscriptores("discurso.lote_terminado")
    ]


def test_la_coincidencia_se_guarda_con_tres_decimales(base: dict[str, Any]) -> None:
    _pieza(base, "p-1", [P1])
    _armar()
    cita = "construirá dos presas nuevas"
    with transaction.atomic():
        _guardar(cita)
    a = Afirmacion.objects.get(afirmacion_id="prensa-2026-0001-001")
    assert a.coincidencia_cita == Decimal(str(round(cobertura_de_cita(cita, P1), 3)))


def _guardar(cita: str) -> None:
    casos.guardar_afirmacion(
        RepositorioCapturaOrm(),
        parametros(),
        "prensa-2026-0001",
        "p-1",
        EntradaAfirmacion(
            actor="candidato_a",
            localizador="§1",
            forma="cita_directa",
            texto=cita,
            tema="agua",
            subtema="",
            tipo="propuesta",
            concrecion="propuesta",
            hablante_confianza=None,
            municipios=(),
            actores_mencionados=(),
            blancos=(),
            datos_citados="",
            notas="",
        ),
        usuario_id=None,
    )


def test_una_cifra_citada_entra_por_verificar_y_se_quita_con_su_afirmacion(
    base: dict[str, Any], cliente_verificado: Client
) -> None:
    _pieza(base, "p-1", [P1])
    _armar()
    cifra = {
        "indicador": "Presas nuevas",
        "valor": "2",
        "valor_maximo": "3",
        "unidad": "presas",
        "periodo": "2027",
    }
    r = _post(
        cliente_verificado,
        "/captura/lotes/prensa-2026-0001/documentos/p-1/afirmaciones",
        _afirmacion(forma="parafrasis", cifras=[cifra]),
    )
    assert r.status_code == 200 and r.json()["afirmacion"]["cifras"] == 1
    c = CifraCitada.objects.get(cifra_id="prensa-2026-0001-001-c1")
    assert c.estado_id == "por_verificar" and c.valor == Decimal("2") and c.valor_maximo == Decimal("3")
    assert c.periodo_referido == "2027" and c.version_id == base["version"]
    _post(cliente_verificado, "/captura/afirmaciones/prensa-2026-0001-001/quitar")
    assert not CifraCitada.objects.get(pk=c.pk).vigente


def test_los_sectores_se_ofrecen_y_se_guardan_con_la_afirmacion(
    base: dict[str, Any], cliente_verificado: Client
) -> None:
    """E9 (RF-M3-10): catálogo cerrado y editable; la afirmación guarda sus sectores y los devuelve."""
    from veta.entorno.adaptadores.orm.conversacion import AfirmacionSector, Sector

    Sector.objects.create(clave="jovenes", nombre="Jóvenes")
    Sector.objects.create(clave="retirado", nombre="Retirado", vigente=False)
    _pieza(base, "p-1", [P1, P2])
    _post(cliente_verificado, "/captura/lotes/armar")
    opciones = cliente_verificado.get("/api/captura/opciones").json()
    assert [x["clave"] for x in opciones["sectores"]] == list(
        Sector.objects.filter(vigente=True).order_by("nombre").values_list("clave", flat=True)
    )
    ruta = "/captura/lotes/prensa-2026-0001/documentos/p-1/afirmaciones"
    assert _post(cliente_verificado, ruta, _afirmacion(sectores=["retirado"])).status_code == 422
    r = _post(cliente_verificado, ruta, _afirmacion(sectores=["jovenes"]))
    assert r.status_code == 200, r.json()
    a = r.json()["afirmacion"]
    assert a["sectores"] == ["jovenes"]
    guardados = AfirmacionSector.objects.filter(afirmacion__afirmacion_id=a["afirmacion_id"])
    assert [x.sector.clave for x in guardados] == ["jovenes"]

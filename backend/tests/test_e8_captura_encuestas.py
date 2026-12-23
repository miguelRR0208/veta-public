"""E8, sesión 4: captura de encuestas en VETA (M-06 y estudio en PDF M-05) y bandeja de posibles encuestas.

Lo capturado entra a las mismas tablas que el paquete, con su propia versión, y un paquete nuevo no lo toca.
"""

import hashlib
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command

from tests.test_e8_cotejo import semillas  # noqa: F401  fixture compartida (con casas encuestadoras)
from veta.entorno.adaptadores.orm.discurso import DiscursoCambio, Encuesta, EncuestaResultado
from veta.entorno.adaptadores.orm.encuestas import CasaEncuestadora, PosibleEncuesta
from veta.entorno.adaptadores.orm.lectura import refrescar_lectura
from veta.entorno.adaptadores.tareas.encuestas import detectar
from veta.entorno.adaptadores.tareas.verificacion import sembrar_verificacion
from veta.entorno.aplicacion.captura_encuestas import CONJUNTO, EVENTO
from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.ingesta.tests.pdf_prueba import pdf_con_tablas
from veta.plataforma.aplicacion.eventos import suscriptores

pytestmark = pytest.mark.django_db(transaction=True)

PAQUETE = os.environ.get("VETA_PAQUETE_DISCURSO")
# Las notas del paquete de prueba con un párrafo de encuesta al final (los de antes no cambian: las citas
# valen).
TEXTOS = {
    "d-1": base.TEXTO_D1 + "[§3] La encuesta de Casa A da a Actor A 33.1%.\n",
    "d-2": base.TEXTO_D2 + "[00:00:20] Otro sondeo de Casa A: 30%, 25% y 10%.\n",
}


@pytest.fixture
def listo(catalogos: None, settings: Any, tmp_path: Path, semillas: Path) -> Path:  # noqa: F811
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    conjunto = Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")
    base._importar(conjunto, settings, textos=TEXTOS)
    sembrar_verificacion(semillas)
    return semillas


def _captura(**cambios: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
        "casa": "casaa",
        "levantamiento_inicio": "2026-10-20",
        "levantamiento_fin": "2026-10-22",
        "muestra": 800,
        "metodo": "telefonica",
        "margen_error": "3.5",
        "documento": "d-2",
        "resultados": [
            {
                "escenario": "base",
                "actor": "actor_a",
                "metrica": "intencion_bruta",
                "valor": "35",
                "pagina": 2,
            },
            {"escenario": "base", "actor": "partido_x", "metrica": "preferencia_partido", "valor": "20"},
        ],
    }
    datos.update(cambios)
    return datos


def _post(cliente: Any, ruta: str, datos: Any) -> Any:
    return cliente.post(ruta, datos, content_type="application/json")


RUTAS = [
    ("get", "/api/encuestas/captura/opciones"),
    ("post", "/api/encuestas/captura"),
    ("get", "/api/encuestas/posibles"),
    ("post", "/api/encuestas/posibles/detectar"),
    ("get", "/api/encuestas/captura/enc_x/estudio"),
]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_las_rutas_de_captura_exigen_sesion(client: Any, metodo: str, ruta: str) -> None:
    assert getattr(client, metodo)(ruta).status_code in (401, 403)


def test_el_evento_de_captura_refresca_la_serie_y_corre_las_reglas() -> None:
    nombres = [n for n, _ in suscriptores.suscriptores(EVENTO)]
    assert "entorno.refrescar_lectura" in nombres and "hallazgos.reglas_del_discurso" in nombres


def test_las_opciones_traen_los_catalogos_del_formulario(listo: Path, cliente_verificado: Any) -> None:
    datos = cliente_verificado.get("/api/encuestas/captura/opciones").json()
    assert [c["clave"] for c in datos["casas"]] == ["casaa"]
    assert {"actor_a", "partido_x"} <= {a["clave"] for a in datos["actores"]}
    grupos = {m["clave"]: m["grupo"] for m in datos["metricas"]}
    assert grupos["preferencia_partido"] == "partido"
    assert {"ieez", "por_verificar"} <= {r["clave"] for r in datos["registros"]}


def test_registrar_una_encuesta_la_suma_a_la_serie_con_su_version(
    listo: Path, cliente_verificado: Any
) -> None:
    r = _post(cliente_verificado, "/api/encuestas/captura", _captura())
    assert r.status_code == 200, r.content
    salida = r.json()
    assert (salida["encuesta_id"], salida["avisos"]) == ("enc_casaa_oct26", [])
    e = Encuesta.objects.select_related("primera_version__conjunto").get(encuesta_id="enc_casaa_oct26")
    assert e.primera_version.conjunto.nombre == CONJUNTO and e.version_id == salida["version_id"]
    assert (e.casa, e.registro_origen, e.documento.doc_id) == ("Casa A", "veta", "d-2")
    paginas = dict(EncuestaResultado.objects.filter(encuesta=e).values_list("resultado_id", "pagina"))
    assert paginas == {"enc_casaa_oct26-001": 2, "enc_casaa_oct26-002": None}
    refrescar_lectura()
    tendencia = cliente_verificado.get("/api/encuestas/tendencia").json()
    serie = next(
        s for s in tendencia["series"] if s["actor"] == "actor_a" and s["metrica"] == "intencion_bruta"
    )
    assert [p["encuesta_id"] for p in serie["puntos"]] == [base.ENCUESTA["encuesta_id"], "enc_casaa_oct26"]
    nueva = serie["puntos"][1]
    assert (Decimal(nueva["inferior"]), Decimal(nueva["superior"])) == (Decimal("31.5"), Decimal("38.5"))
    otra = _post(
        cliente_verificado,
        "/api/encuestas/captura",
        _captura(documento=None, fuente_primaria_url="https://casa.mx/e.pdf"),
    )
    assert otra.json()["encuesta_id"] == "enc_casaa_oct26_2"  # misma casa y mes: no choca


def test_lo_que_no_se_puede_guardar_sale_junto_y_lo_dudoso_con_aviso(
    listo: Path, cliente_verificado: Any
) -> None:
    malos = _captura(casa="nadie", documento="d-99", resultados=[])
    r = _post(cliente_verificado, "/api/encuestas/captura", malos)
    assert r.status_code == 422
    errores = " | ".join(r.json()["errores"])
    assert "casa:" in errores and "d-99" in errores and "resultados:" in errores
    assert not Encuesta.objects.filter(encuesta_id__startswith="enc_nadie").exists()
    sumas = _captura(
        resultados=[
            {"escenario": "base", "actor": "actor_a", "metrica": "intencion_bruta", "valor": "70"},
            {"escenario": "base", "actor": "no_sabe", "metrica": "intencion_bruta", "valor": "40"},
        ]
    )
    r = _post(cliente_verificado, "/api/encuestas/captura", sumas)
    assert r.status_code == 200 and len(r.json()["avisos"]) == 1


def test_un_escenario_nuevo_entra_con_la_captura(listo: Path, cliente_verificado: Any) -> None:
    datos = _captura(
        resultados=[{"escenario": "sin_b", "actor": "actor_a", "metrica": "intencion_bruta", "valor": "40"}],
        escenarios_nuevos=[{"clave": "sin_b", "nombre": "Sin B"}],
    )
    assert _post(cliente_verificado, "/api/encuestas/captura", datos).status_code == 200
    from veta.entorno.adaptadores.orm.verificacion import EscenarioEncuesta

    assert EscenarioEncuesta.objects.get(clave="sin_b").nombre == "Sin B"


def test_un_paquete_nuevo_no_toca_lo_capturado_ni_el_registro_anotado(
    listo: Path, settings: Any, cliente_verificado: Any
) -> None:
    _post(cliente_verificado, "/api/encuestas/captura", _captura())
    ruta = f"/api/encuestas/captura/{base.ENCUESTA['encuesta_id']}/anotaciones"
    sin_evidencia = cliente_verificado.patch(
        ruta, {"registrada_ante": "ieez"}, content_type="application/json"
    )
    assert sin_evidencia.status_code == 422
    r = cliente_verificado.patch(
        ruta,
        {
            "registrada_ante": "ieez",
            "registro_evidencia": "Estudio entregado al IEEZ (bajado a mano)",
            "coincide_medio": "si",
        },
        content_type="application/json",
    )
    assert r.status_code == 204, r.content
    conjunto = Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")
    otra_version = [{**base.ENCUESTA, "notas": "Versión corregida del paquete"}]  # trae «por_verificar»
    base._importar(conjunto, settings, textos=TEXTOS, encuestas=otra_version)
    paquete = Encuesta.objects.get(encuesta_id=base.ENCUESTA["encuesta_id"])
    assert (paquete.registrada_ante_id, paquete.coincide_medio_id, paquete.registro_origen) == (
        "ieez",
        "si",
        "veta",
    )
    capturada = Encuesta.objects.get(encuesta_id="enc_casaa_oct26")
    assert capturada.vigente
    assert EncuestaResultado.objects.filter(encuesta=capturada, vigente=True).count() == 2


def test_solo_lo_capturado_en_veta_se_corrige_o_se_retira(listo: Path, cliente_verificado: Any) -> None:
    _post(cliente_verificado, "/api/encuestas/captura", _captura())
    del_paquete = f"/api/encuestas/captura/{base.ENCUESTA['encuesta_id']}"
    assert cliente_verificado.put(del_paquete, _captura(), content_type="application/json").status_code == 409
    assert _post(cliente_verificado, f"{del_paquete}/retirar", {"motivo": "x"}).status_code == 409
    corregida = _captura(
        margen_error="3.0",
        resultados=[
            {"escenario": "base", "actor": "partido_x", "metrica": "preferencia_partido", "valor": "21"},
            {"escenario": "base", "actor": "no_sabe", "metrica": "intencion_bruta", "valor": "15"},
        ],
    )
    r = cliente_verificado.put(
        "/api/encuestas/captura/enc_casaa_oct26", corregida, content_type="application/json"
    )
    assert r.status_code == 200, r.content
    filas = dict(
        EncuestaResultado.objects.filter(encuesta__encuesta_id="enc_casaa_oct26").values_list(
            "resultado_id", "vigente"
        )
    )
    assert filas == {"enc_casaa_oct26-001": False, "enc_casaa_oct26-002": True, "enc_casaa_oct26-003": True}
    assert DiscursoCambio.objects.filter(tabla="encuesta", clave="enc_casaa_oct26").exists()
    retiro = _post(
        cliente_verificado, "/api/encuestas/captura/enc_casaa_oct26/retirar", {"motivo": "Duplicada"}
    )
    assert retiro.status_code == 200
    assert not Encuesta.objects.get(encuesta_id="enc_casaa_oct26").vigente
    assert not EncuestaResultado.objects.filter(
        encuesta__encuesta_id="enc_casaa_oct26", vigente=True
    ).exists()
    assert (
        _post(
            cliente_verificado, "/api/encuestas/captura/enc_casaa_oct26/retirar", {"motivo": "x"}
        ).status_code
        == 409
    )


def test_el_estudio_en_pdf_va_a_bronce_y_se_lee_por_pagina(
    listo: Path, settings: Any, cliente_verificado: Any
) -> None:
    from django.core.files.uploadedfile import SimpleUploadedFile

    contenido = pdf_con_tablas(
        [[["Candidato", "Porcentaje"], ["Actor A", "35"]], [["Pregunta", "Si"], ["P1", "60"]]]
    )
    ruta = f"/api/encuestas/captura/{base.ENCUESTA['encuesta_id']}/estudio"
    falso = cliente_verificado.post(ruta, {"archivo": SimpleUploadedFile("x.pdf", b"hola")})
    assert falso.status_code == 422
    r = cliente_verificado.post(ruta, {"archivo": SimpleUploadedFile("estudio.pdf", contenido)})
    assert r.status_code == 200, r.content
    assert (r.json()["paginas"], r.json()["sha256"]) == (2, hashlib.sha256(contenido).hexdigest())
    assert any(p.is_file() for p in Path(settings.VETA_BRONCE_DIR).rglob("*"))
    leido = cliente_verificado.get(ruta).json()
    assert [p["numero"] for p in leido["texto"]] == [1, 2]
    assert "35" in leido["texto"][0]["texto"] and "60" in leido["texto"][1]["texto"]
    assert cliente_verificado.get("/api/encuestas/captura/enc_casaa_oct26/estudio").status_code == 404


def test_la_bandeja_detecta_liga_sugiere_y_se_resuelve(listo: Path, cliente_verificado: Any) -> None:
    assert _post(cliente_verificado, "/api/encuestas/posibles/detectar", {}).json() == {"nuevas": 2}
    assert detectar() == 0  # idempotente: un texto pasa una sola vez
    todas = {p["doc_id"]: p for p in cliente_verificado.get("/api/encuestas/posibles?estado=").json()}
    # d-1 ya es la nota de la encuesta del paquete: entra ligada; d-2 queda pendiente con la sugerencia.
    assert (todas["d-1"]["estado"], todas["d-1"]["encuesta_id"]) == (
        "ya_registrada",
        base.ENCUESTA["encuesta_id"],
    )
    pendiente = todas["d-2"]
    assert pendiente["estado"] == "pendiente" and pendiente["casas"] == ["casaa"]
    assert pendiente["misma_encuesta"] == [base.ENCUESTA["encuesta_id"]]
    pid = pendiente["posible_id"]
    resolver = f"/api/encuestas/posibles/{pid}/resolver"
    assert _post(cliente_verificado, resolver, {"accion": "descartar"}).status_code == 422
    assert (
        _post(cliente_verificado, resolver, {"accion": "descartar", "motivo": "Es otra"}).status_code == 204
    )
    assert _post(cliente_verificado, resolver, {"accion": "reabrir"}).status_code == 204
    r = _post(cliente_verificado, "/api/encuestas/captura", _captura(posible_id=pid))
    assert r.status_code == 200
    p = PosibleEncuesta.objects.select_related("encuesta").get(pk=pid)
    assert p.encuesta is not None
    assert (p.estado, p.encuesta.encuesta_id) == ("capturada", r.json()["encuesta_id"])
    assert _post(cliente_verificado, "/api/encuestas/captura", _captura(posible_id=pid)).status_code == 409
    assert cliente_verificado.get("/api/encuestas/posibles").json() == []


def test_las_casas_se_siembran_una_vez_y_respetan_lo_editado(listo: Path) -> None:
    CasaEncuestadora.objects.filter(clave="casaa").update(nombre="Casa A editada")
    assert sembrar_verificacion(listo).casas == 0
    assert CasaEncuestadora.objects.get(clave="casaa").nombre == "Casa A editada"


@pytest.mark.skipif(not PAQUETE or not Path(PAQUETE).is_file(), reason="sin VETA_PAQUETE_DISCURSO")
def test_con_el_paquete_real_el_detector_encuentra_la_nota_de_cada_encuesta(
    catalogos: None, settings: Any, tmp_path: Path
) -> None:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    conjunto = Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")
    origen = Path(str(PAQUETE))
    datos = origen.read_bytes()
    sha = hashlib.sha256(datos).hexdigest()
    destino = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    v = Version.objects.create(
        conjunto=conjunto,
        sha256=sha,
        ruta=destino.name,
        nombre_original=origen.name,
        bytes=len(datos),
        fecha_obtencion="2026-11-04T00:00:00Z",
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="recibida",
        ficha={},
    )
    assert base.importar_ok(v.pk).estado == "completa"
    sembrar_verificacion()
    # Cada casa de las encuestas del paquete se reconoce en el catálogo sembrado (la clave sale de ahí).
    from veta.entorno.adaptadores.orm.repositorio_encuestas import RepositorioEncuestasOrm
    from veta.entorno.dominio.captura_encuestas import casa_de

    casas = RepositorioEncuestasOrm().casas()
    for e in Encuesta.objects.all():
        clave = casa_de(e.casa, casas)
        assert clave is not None and e.encuesta_id.startswith(f"enc_{clave}_"), e.encuesta_id
    detectar()
    con_texto = Encuesta.objects.filter(documento__texto__isnull=False)
    assert con_texto.count() == Encuesta.objects.count()
    for e in con_texto:
        assert PosibleEncuesta.objects.filter(encuesta=e, estado="ya_registrada").exists(), e.encuesta_id


def test_postulado_por_se_guarda_se_compara_y_se_borra_al_corregir(
    listo: Path, cliente_verificado: Any
) -> None:
    """Sesión 9: el formulario dice con qué partido o coalición plantea la encuesta al candidato; la
    comparación va contra eso y, al corregir sin el dato, se borra (en lo capturado, el formulario manda)."""
    from veta.entorno.adaptadores.orm.verificacion import PostulacionEncuesta

    datos = _captura()
    datos["resultados"][0]["postulado_por"] = "partido_x"
    r = _post(cliente_verificado, "/api/encuestas/captura", datos)
    assert r.status_code == 200, r.content
    clave = r.json()["encuesta_id"]
    filas = PostulacionEncuesta.objects.filter(encuesta__encuesta_id=clave)
    assert list(filas.values_list("escenario", "actor__clave", "postulado_por__clave")) == [
        ("base", "actor_a", "partido_x")
    ]
    tendencia = cliente_verificado.get("/api/encuestas/tendencia").json()
    [d] = [d for d in tendencia["candidato_contra_partido"] if d["encuesta_id"] == clave]
    assert (d["contra"], Decimal(d["diferencia"]), d["supera_margen"]) == ("postulacion", Decimal(15), True)
    ficha = next(f for f in cliente_verificado.get("/api/encuestas").json() if f["encuesta_id"] == clave)
    assert {(x["actor"], x["postulado_por"]) for x in ficha["resultados"]} == {
        ("actor_a", "partido_x"),
        ("partido_x", None),
    }
    r = cliente_verificado.put(f"/api/encuestas/captura/{clave}", _captura(), content_type="application/json")
    assert r.status_code == 200, r.content
    assert not filas.exists()


def test_postulado_por_solo_un_partido_y_solo_en_la_intencion(listo: Path, cliente_verificado: Any) -> None:
    datos = _captura()
    datos["resultados"][0]["postulado_por"] = "no_sabe"  # una opción, no un partido
    datos["resultados"][1]["postulado_por"] = "partido_x"  # en la preferencia por partido
    r = _post(cliente_verificado, "/api/encuestas/captura", datos)
    assert r.status_code == 422
    errores = " | ".join(r.json()["errores"])
    assert "no es un partido o coalición" in errores and "solo va en la intención" in errores

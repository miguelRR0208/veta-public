"""E8, sesión 6: propuestas automáticas de números para la captura de encuestas.

Reglas sobre la nota, tablas y texto del estudio en PDF, OCR de lo escaneado y de imágenes, asistente de IA
marcado y registrado (RT-12), y la medición contra los resultados del paquete real con su piso.
"""

import hashlib
import io
import os
import shutil
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command

from tests.test_e8_captura_encuestas import listo  # noqa: F401  fixture compartida (paquete de prueba)
from tests.test_e8_cotejo import semillas  # noqa: F401  fixture compartida (con casas encuestadoras)
from veta.entorno.adaptadores import semillas as archivos_semilla
from veta.entorno.adaptadores.orm.discurso import Encuesta, EncuestaResultado
from veta.entorno.adaptadores.propuestas import servicios
from veta.entorno.adaptadores.texto_archivos import paginas_pdf, tablas_pdf
from veta.entorno.aplicacion.propuestas_encuesta import medir
from veta.entorno.dominio import propuestas_encuesta as reglas
from veta.entorno.dominio.propuestas_encuesta import FragmentoTexto
from veta.entorno.puertos.propuestas import PropuestaIA
from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.ingesta.tests.pdf_prueba import pdf_con_tablas
from veta.plataforma.adaptadores.orm.operacion import RegistroUsoIA

pytestmark = pytest.mark.django_db(transaction=True)

PAQUETE = os.environ.get("VETA_PAQUETE_DISCURSO")
DATOS_PUBLICOS = os.environ.get("VETA_DATOS_PUBLICOS")
ESTUDIO_IEEZ = "ieez/encuestas_pe2024/estudio_encuesta_zacatecas_capital_2024-06-03.pdf"
SIN_OCR = shutil.which("tesseract") is None
ESTUDIO = f"/api/encuestas/captura/{base.ENCUESTA['encuesta_id']}/estudio"


class IaFalsa:
    """Un asistente de prueba: propone una fila con su número en el texto y otra con un número inventado."""

    modelo: str | None = "falso-1"

    def proponer(
        self, fragmentos: Sequence[FragmentoTexto], actores: Sequence[str], metricas: Sequence[str]
    ) -> list[PropuestaIA]:
        assert "actor_a" in actores and "intencion_bruta" in metricas
        return [
            PropuestaIA("actor_a", "intencion_bruta", Decimal("33.1"), "§3"),
            PropuestaIA("actor_a", "intencion_bruta", Decimal("77.7"), "§3"),
        ]


def _filas(respuesta: Any) -> list[tuple[str, str | None, Decimal]]:
    return [(p["origen"], p["actor"], Decimal(p["valor"])) for p in respuesta.json()["propuestas"]]


def _imagen(texto: str, formato: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    imagen = Image.new("RGB", (1400, 220), "white")
    ImageDraw.Draw(imagen).text((40, 60), texto, fill="black", font=ImageFont.load_default(size=72))
    salida = io.BytesIO()
    imagen.save(salida, formato)
    return salida.getvalue()


RUTAS = [
    ("get", "/api/encuestas/propuestas?doc_id=d-1"),
    ("get", "/api/encuestas/captura/enc_x/estudio/propuestas"),
    ("post", "/api/encuestas/propuestas/imagen"),
]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_las_rutas_de_propuestas_exigen_sesion(client: Any, metodo: str, ruta: str) -> None:
    assert getattr(client, metodo)(ruta).status_code in (401, 403)


def test_de_la_nota_salen_propuestas_con_su_lugar_y_sin_guardar_nada(
    listo: Path,  # noqa: F811
    cliente_verificado: Any,
) -> None:
    antes = EncuestaResultado.objects.count()
    r = cliente_verificado.get("/api/encuestas/propuestas?doc_id=d-1")
    assert r.status_code == 200, r.content
    cuerpo = r.json()
    assert ("texto", "actor_a", Decimal("33.1")) in _filas(r)
    assert cuerpo["propuestas"][0]["referencia"] == "§3" and cuerpo["uso_ia"] is None
    assert EncuestaResultado.objects.count() == antes and not RegistroUsoIA.objects.exists()
    assert cliente_verificado.get("/api/encuestas/propuestas?doc_id=d-x").status_code == 404


def test_lo_que_propone_la_ia_va_marcado_registrado_y_sin_numeros_inventados(
    listo: Path,  # noqa: F811
    settings: Any,
    cliente_verificado: Any,
    operador: tuple[Any, Any],
) -> None:
    settings.VETA_IA_PROPUESTAS = "tests.test_e8_propuestas.IaFalsa"
    r = cliente_verificado.get("/api/encuestas/propuestas?doc_id=d-1")
    assert r.status_code == 200, r.content
    de_ia = [p for p in r.json()["propuestas"] if p["origen"] == "ia"]
    assert [(p["actor"], Decimal(p["valor"]), p["modelo"]) for p in de_ia] == [
        ("actor_a", Decimal("33.1"), "falso-1")
    ]
    assert any("descartaron" in a for a in r.json()["avisos"])
    uso = RegistroUsoIA.objects.get(pk=r.json()["uso_ia"])
    assert (uso.proceso, uso.modelo, uso.creado_por) == (
        "entorno.propuestas_encuesta",
        "falso-1",
        operador[0].pk,
    )
    assert uso.decision_id is None  # la decisión la anota la persona al revisar
    ruta = f"/api/encuestas/propuestas/uso-ia/{uso.pk}"
    respuesta = cliente_verificado.post(ruta, {"decision": "corregido"}, content_type="application/json")
    assert respuesta.status_code == 204, respuesta.content
    uso.refresh_from_db()
    assert (uso.decision_id, uso.revisado_por) == ("corregido", operador[0].pk)
    otra = cliente_verificado.post(ruta, {"decision": "quizas"}, content_type="application/json")
    assert otra.status_code == 422
    falta = cliente_verificado.post(
        "/api/encuestas/propuestas/uso-ia/999999", {"decision": "aceptado"}, content_type="application/json"
    )
    assert falta.status_code == 404


def test_del_estudio_salen_las_tablas_sin_repetirlas_desde_el_texto(
    listo: Path,  # noqa: F811
    cliente_verificado: Any,
) -> None:
    filas = [["Candidato", "Porcentaje"], ["Actor A", "35"], ["Partido X", "20.5"]]
    contenido = pdf_con_tablas([filas])
    assert (
        cliente_verificado.post(ESTUDIO, {"archivo": SimpleUploadedFile("e.pdf", contenido)}).status_code
        == 200
    )
    r = cliente_verificado.get(f"{ESTUDIO}/propuestas")
    assert r.status_code == 200, r.content
    esperadas = {("tabla", f[0], Decimal(f[1])) for f in filas[1:]}
    tablas = {(o, a, v) for o, a, v in _filas(r) if o == "tabla"}
    assert {(o, v) for o, _, v in tablas} == {(o, v) for o, _, v in esperadas}
    assert {a for _, a, _ in tablas} == {"actor_a", "partido_x"}
    repetidas = [(a, v) for o, a, v in _filas(r) if o == "texto" and a and (o, a, v) in tablas]
    assert not repetidas and all(p["pagina"] == 1 for p in r.json()["propuestas"])
    sin_estudio = "/api/encuestas/captura/enc_casaa_oct26/estudio/propuestas"
    assert cliente_verificado.get(sin_estudio).status_code == 404


@pytest.mark.skipif(SIN_OCR, reason="sin el binario tesseract")
def test_una_pagina_escaneada_se_lee_con_ocr(listo: Path, cliente_verificado: Any) -> None:  # noqa: F811
    valor = Decimal(41)
    escaneado = _imagen(f"Actor A {valor}%", "PDF")
    assert (
        cliente_verificado.post(ESTUDIO, {"archivo": SimpleUploadedFile("e.pdf", escaneado)}).status_code
        == 200
    )
    r = cliente_verificado.get(f"{ESTUDIO}/propuestas")
    assert ("ocr", "actor_a", valor) in _filas(r), r.json()
    assert r.json()["propuestas"][0]["referencia"] == "p. 1 (OCR)"


@pytest.mark.skipif(SIN_OCR, reason="sin el binario tesseract")
def test_una_imagen_se_lee_con_ocr_y_no_se_guarda(
    listo: Path,  # noqa: F811
    settings: Any,
    cliente_verificado: Any,
) -> None:
    valor = Decimal(27)
    ruta = "/api/encuestas/propuestas/imagen"
    r = cliente_verificado.post(
        ruta, {"archivo": SimpleUploadedFile("i.png", _imagen(f"Partido X {valor}%", "PNG"))}
    )
    assert r.status_code == 200, r.content
    assert ("ocr", "partido_x", valor) in _filas(r)
    assert not any(Path(settings.VETA_BRONCE_DIR).rglob("*.png"))
    assert cliente_verificado.post(ruta, {"archivo": SimpleUploadedFile("i.png", b"hola")}).status_code == 422


def test_sin_ocr_se_avisa_que_paginas_faltan(listo: Path, cliente_verificado: Any, monkeypatch: Any) -> None:  # noqa: F811
    from veta.entorno.adaptadores.ocr import OcrTesseract

    monkeypatch.setattr(OcrTesseract, "disponible", lambda self: False)
    from PIL import Image

    salida = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(salida, "PDF")
    assert (
        cliente_verificado.post(
            ESTUDIO, {"archivo": SimpleUploadedFile("e.pdf", salida.getvalue())}
        ).status_code
        == 200
    )
    r = cliente_verificado.get(f"{ESTUDIO}/propuestas").json()
    assert r["propuestas"] == [] and r["avisos"] == [
        "Sin OCR disponible: las páginas 1 no tienen texto y no se leyeron."
    ]


@pytest.mark.skipif(not DATOS_PUBLICOS, reason="sin VETA_DATOS_PUBLICOS")
def test_el_oficio_real_del_ieez_no_da_falsos_resultados() -> None:
    # El estudio entregado al IEEZ es el oficio con la metodología: sus únicos números son el nivel de
    # confianza, el error de estimación, la muestra, fechas y el costo. Ninguno es un resultado.
    contenido = (Path(str(DATOS_PUBLICOS)) / ESTUDIO_IEEZ).read_bytes()
    actores = [
        reglas.ActorConocido(
            f["actor"], f["nombre"], f["tipo"], tuple(x for x in f["patrones"].split("|") if x)
        )
        for f in archivos_semilla.leer_csv("actores.csv")
    ]
    r = reglas.leer_reglas(archivos_semilla.reglas_propuestas(), actores)
    de_tablas = reglas.de_tablas(tablas_pdf(contenido), r)
    de_texto = [
        p
        for n, texto in enumerate(paginas_pdf(contenido), start=1)
        for p in reglas.del_texto(reglas.lineas(texto, f"p. {n}"), r, pagina=n)
    ]
    assert de_tablas == [] and de_texto == []


@pytest.mark.skipif(not PAQUETE or not Path(PAQUETE).is_file(), reason="sin VETA_PAQUETE_DISCURSO")
def test_con_el_paquete_real_las_propuestas_no_bajan_del_piso(
    catalogos: None, settings: Any, tmp_path: Path, capsys: Any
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
    s = servicios()
    informe = medir(s, archivos_semilla.piso_propuestas())
    con_nota = Encuesta.objects.filter(vigente=True, documento__isnull=False)
    assert [c for c, _ in informe.por_encuesta] == sorted(con_nota.values_list("encuesta_id", flat=True))
    vigentes = EncuestaResultado.objects.filter(encuesta__in=con_nota, vigente=True).count()
    assert informe.total.resultados == vigentes and not informe.bajo_el_piso, informe.bajo_el_piso
    # Nada inventado: cada número propuesto está escrito en el párrafo del que sale.
    r = reglas.leer_reglas(s.semilla, s.fuentes.actores())
    for e in s.fuentes.para_medir():
        assert all(reglas.valor_en_fuente(p) for p in reglas.del_texto(e.fragmentos, r)), e.clave
    call_command("medir_propuestas", "--estricto")
    assert "TOTAL:" in capsys.readouterr().out

"""Transversal (PostGIS real y Chromium): diagnóstico territorial y escenario de alianza (E5, sesión 3).

Usa las elecciones sintéticas y el recálculo de E4 (`test_e4_recalculo`). Los valores esperados salen de las
tablas de lectura de la campaña, nunca a mano. Cubre el CSV y el Excel con la marca, el destinatario y las
fuentes arriba de la tabla (RT-08), la hoja «Acerca de», y el PDF del escenario con su leyenda (R10).
"""

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone
from openpyxl import load_workbook
from pypdf import PdfReader

from tests.test_e4_recalculo import api, datos  # noqa: F401  fixtures de E4
from veta.entregables.dominio.entregable import LEYENDA_ESCENARIO, NOTA_R10, marca
from veta.plataforma.aplicacion.seguridad import con_contexto
from veta.territorial.adaptadores.orm.electoral import Eleccion
from veta.territorial.adaptadores.orm.lectura_campana import (
    EscenarioResultado,
    PrioridadMunicipio,
    SegmentoTerritorio,
)
from veta.territorial.adaptadores.orm.lectura_electoral import ResultadoTerritorio
from veta.territorial.tests.integracion.test_electoral_oro import base  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def exportar(request: pytest.FixtureRequest, settings: Any, tmp_path: Path) -> tuple[Client, Any, list[int]]:
    settings.VETA_EXPORTACIONES_DIR = tmp_path
    return request.getfixturevalue("api")  # type: ignore[no-any-return]


def _exportar(cliente: Client, **campos: Any) -> tuple[dict[str, Any], bytes]:
    pedida = cliente.post("/api/exportaciones", data=json.dumps(campos), content_type="application/json")
    assert pedida.status_code == 202, pedida.content
    hecha = cliente.get(f"/api/exportaciones/{pedida.json()['id']}").json()
    assert hecha["estado"] == "lista", hecha["error"]
    return hecha, b"".join(cliente.get(hecha["descarga"]).streaming_content)  # type: ignore[attr-defined]


def test_diagnostico_en_csv_y_excel(exportar: tuple[Client, Any, list[int]]) -> None:
    cliente, campana, _ = exportar
    with con_contexto(None, [campana.pk]):
        municipios = PrioridadMunicipio.objects.filter(campana_id=campana.pk).count()
    assert municipios > 0
    sello = marca(campana.nombre, timezone.localdate())

    hecha, contenido = _exportar(cliente, tipo="diagnostico", formato="csv", destinatario="Coordinación")
    filas = list(csv.reader(io.StringIO(contenido.decode("utf-8-sig"))))
    assert filas[0] == [sello] and filas[1] == ["Para: Coordinación"]
    assert filas[2] == ["Fuentes: " + "; ".join(hecha["fuentes"])] and hecha["fuentes"]
    assert filas[3] == [] and filas[4][:3] == ["Clave INEGI", "Municipio", "Segmento"]
    assert len(filas) - 5 == municipios

    _, contenido = _exportar(cliente, tipo="diagnostico", formato="xlsx", destinatario="Coordinación")
    libro = load_workbook(io.BytesIO(contenido))
    assert libro["Datos"]["A1"].value == sello
    assert libro["Datos"].max_row - 5 == municipios
    acerca = {f[0].value: f[1].value for f in libro["Acerca de"].iter_rows(min_row=2)}
    assert (acerca["Destinatario"], acerca["Marca"]) == ("Coordinación", sello)

    _, contenido = _exportar(cliente, tipo="diagnostico", formato="pdf", destinatario="Coordinación")
    texto = " ".join(
        re.sub(r"\s+", " ", p.extract_text() or "") for p in PdfReader(io.BytesIO(contenido)).pages
    )
    assert sello in texto and NOTA_R10[:40] in texto


def test_escenario_en_pdf_y_excel_con_su_leyenda(exportar: tuple[Client, Any, list[int]]) -> None:
    cliente, campana, elecciones = exportar
    escenario = cliente.post(
        "/api/escenarios",
        data=json.dumps({"nombre": "PAN con PRI", "eleccion_id": elecciones[1], "partidos": ["pan", "pri"]}),
        content_type="application/json",
    ).json()
    with con_contexto(None, [campana.pk]):
        resultados = list(EscenarioResultado.objects.filter(escenario_id=escenario["id"], nivel="municipio"))
    ganan = sum(r.gana for r in resultados)

    _, contenido = _exportar(
        cliente, tipo="escenarios", formato="pdf", destinatario="Equipo", escenario_id=escenario["id"]
    )
    texto = " ".join(
        re.sub(r"\s+", " ", p.extract_text() or "") for p in PdfReader(io.BytesIO(contenido)).pages
    )
    assert LEYENDA_ESCENARIO in texto
    assert f"Gana en {ganan} de {len(resultados)} municipios" in texto
    assert marca(campana.nombre, timezone.localdate()) in texto

    _, contenido = _exportar(
        cliente, tipo="escenarios", formato="xlsx", destinatario="Equipo", escenario_id=escenario["id"]
    )
    hoja = load_workbook(io.BytesIO(contenido))["Datos"]
    filas = list(hoja.iter_rows(min_row=6, values_only=True))
    assert len(filas) == len(resultados)
    assert sum(f[2] == "Gana" for f in filas) == ganan


def test_resumen_municipal_con_la_ultima_eleccion_de_referencia(
    exportar: tuple[Client, Any, list[int]],
) -> None:
    cliente, campana, elecciones = exportar
    ultima = Eleccion.objects.filter(pk__in=elecciones).order_by("-fecha_jornada").first()
    assert ultima is not None
    resultado = ResultadoTerritorio.objects.filter(
        eleccion=ultima, nivel="municipio", primero__isnull=False
    ).first()
    assert resultado is not None
    with con_contexto(None, [campana.pk]):
        segmento = SegmentoTerritorio.objects.get(
            campana_id=campana.pk, nivel="municipio", clave=resultado.clave
        )
    _, contenido = _exportar(
        cliente, tipo="resumen_municipal", formato="pdf", destinatario="Equipo", cvegeo=resultado.clave
    )
    texto = " ".join(
        re.sub(r"\s+", " ", p.extract_text() or "") for p in PdfReader(io.BytesIO(contenido)).pages
    )
    assert f"{ultima.anio}:" in texto and f"ganó {str(resultado.primero).upper()}" in texto
    assert f"Segmento de la campaña: {segmento.segmento.capitalize()}" in texto

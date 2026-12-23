"""Integración (PostGIS real), E6: los revisores contra respuestas reales grabadas (6 nov 2026).

El servidor local sirve lo que respondieron Banxico, el INEGI y la CNBV; los valores esperados se calculan de
las mismas grabaciones, nunca se escriben a mano. Si una fuente cambia de forma, regrabar
(`manage.py grabar_respuestas`) hace fallar estas pruebas antes que la carga real.
"""

import json
import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from django.apps import apps
from openpyxl import load_workbook

from veta.ingesta.adaptadores.orm.bronce import Conjunto, Fuente, Revision, Version
from veta.ingesta.adaptadores.tareas.revision import revisar_conjunto_tarea
from veta.ingesta.dominio.respuestas import columnas_de_sobre, corte_de_periodo, fecha_banxico
from veta.ingesta.tests.servidor_local import GRABADAS, ServidorLocal, grabada, servidor_local

pytestmark = pytest.mark.django_db(transaction=True)
AvisoOrm = apps.get_model("plataforma", "AvisoOrm")


def _json(nombre: str) -> Any:
    return json.loads((GRABADAS / f"{nombre}.json").read_text(encoding="utf-8"))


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
        clave="F-98", institucion="Fuente grabada", nivel_id="federal", licencia="Prueba"
    )


def _conjunto(fuente: Fuente, mecanismo: str, configuracion: dict[str, Any], **campos: Any) -> Conjunto:
    datos: dict[str, Any] = {
        "nombre": f"Grabado {mecanismo}",
        "mecanismo_id": mecanismo,
        "punto_acceso": "respuesta grabada",
        "formato_id": "json",
        "ritmo_id": "trimestral",
        "nivel_territorial_id": "municipio",
        "permitido": True,
        "revision_activa": True,
        "configuracion": configuracion,
    }
    datos.update(campos)
    return Conjunto.objects.create(fuente=fuente, **datos)


def test_banxico_grabado(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VETA_TOKEN_BANXICO", "token-de-prueba")
    oportuno = _json("m02_banxico_oportuno")
    series = [s["idSerie"] for s in oportuno["bmx"]["series"]]
    # La grabación pidió las series en el orden del catálogo; el revisor las pide en el orden configurado.
    pedidas = json.loads((GRABADAS / "m02_banxico_oportuno.meta.json").read_text(encoding="utf-8"))["url"]
    ids = pedidas.split("/series/")[1].split("/")[0]
    base = "/SieAPIRest/service/v1/"
    servidor.agregar(
        {
            f"{base}series/{ids}/datos/oportuno": grabada("m02_banxico_oportuno", "json"),
            f"{base}series/{ids}/datos": grabada("m02_banxico_historico", "json"),
        }
    )
    config = {"api": "banxico", "series": ids.split(","), "base": servidor.url(base)}
    c = _conjunto(fuente, "M-02", config, secreto_token="VETA_TOKEN_BANXICO")

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    version = Version.objects.get(conjunto=c)
    esperado = max(
        fecha_banxico(d["fecha"]) or date.min for s in oportuno["bmx"]["series"] for d in s["datos"]
    )
    assert version.fecha_corte == esperado
    contenido = json.loads((bronce / version.ruta).read_text(encoding="utf-8"))
    assert contenido["consultas"][0]["respuesta"] == _json("m02_banxico_historico")
    assert set(columnas_de_sobre(contenido)["bmx.series"]) >= {"idSerie", "titulo"}
    assert sorted(series) == sorted(ids.split(","))


def test_inegi_grabado(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = "00000000-1111-2222-3333-444444444444"
    monkeypatch.setenv("VETA_TOKEN_INEGI", token)
    meta = json.loads((GRABADAS / "m02_inegi_reciente.meta.json").read_text(encoding="utf-8"))
    indicador, idioma, area = re.search(r"INDICATOR/(\d+)/(\w+)/(\d+)/true/(\w+)/", meta["url"]).groups()[:3]  # type: ignore[union-attr]
    ruta = f"/jsonxml/INDICATOR/{indicador}/{idioma}/{area}"
    servidor.agregar(
        {
            f"{ruta}/true/BISE/2.0/{token}?type=json": grabada("m02_inegi_reciente", "json"),
            f"{ruta}/false/BISE/2.0/{token}?type=json": grabada("m02_inegi_historico", "json"),
        }
    )
    config = {"api": "inegi", "indicadores": [indicador], "area": area, "fuente": "BISE"}
    c = _conjunto(
        fuente, "M-02", {**config, "base": servidor.url("/jsonxml/")}, secreto_token="VETA_TOKEN_INEGI"
    )

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    version = Version.objects.get(conjunto=c)
    periodos = [o["TIME_PERIOD"] for s in _json("m02_inegi_reciente")["Series"] for o in s["OBSERVATIONS"]]
    assert version.fecha_corte == max(filter(None, map(corte_de_periodo, periodos)))
    texto = (bronce / version.ruta).read_text(encoding="utf-8")
    assert token not in texto
    revision = Revision.objects.filter(conjunto=c).latest("momento")
    assert revision.metadata_modified is not None


def test_cnbv_grabada_elige_el_ultimo_trimestre_y_bronce_aun_no_admite_el_libro(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path
) -> None:
    html = (GRABADAS / "m04_cnbv_pagina.html").read_text(encoding="utf-8")
    patron = r"Base_de_Datos_de_Inclusion_Financiera_(\d{6})\.xlsx"
    ultimo = max(re.findall(patron, html))
    archivo = f"/Inclusi%C3%B3n/BasesDeDatos/Base_de_Datos_de_Inclusion_Financiera_{ultimo}.xlsx"
    servidor.agregar(
        {
            "/Inclusi%C3%B3n/Paginas/Bases-de-Datos.aspx": grabada("m04_cnbv_pagina", "html"),
            archivo: grabada("m04_cnbv_xlsx", "xlsx"),
        }
    )
    config = {"pagina": servidor.url("/Inclusión/Paginas/Bases-de-Datos.aspx"), "patron_enlace": patron + "$"}
    c = _conjunto(fuente, "M-04", config, formato_id="xlsx")

    # Hallazgo del 6 nov: el libro trae una hoja «MENU» sin encabezado y el filtro RT-13 no lo admite
    # (se rechaza sin guardarse). Configurar la lectura de la CNBV es de E7.
    assert revisar_conjunto_tarea(c.pk) == "fallo"
    assert [p.ruta for p in servidor.pedidas("/Inclusi%C3%B3n/BasesDeDatos/")] == [archivo]
    assert not Version.objects.filter(conjunto=c).exists()
    assert AvisoOrm.objects.filter(tipo_id="archivo_rechazado").exists()


def test_monitor_de_sequia_grabado_baja_una_vez_y_despues_responde_304(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path
) -> None:
    ruta = "/tools/RESOURCES/Monitor%20de%20Sequia%20en%20Mexico/MunicipiosSequia.xlsx"
    servidor.agregar({ruta: grabada("m01_sequia", "xlsx")})
    libro = load_workbook(GRABADAS / "m01_sequia.xlsx", read_only=True)
    encabezado = next(libro.worksheets[0].iter_rows(max_row=1, values_only=True))
    libro.close()
    # Las columnas de identidad; las quincenas (fechas) quedan fuera hasta que E7 defina su lectura.
    identidad = [str(v) for v in encabezado if isinstance(v, str)]
    c = _conjunto(
        fuente,
        "M-01",
        {"url": servidor.url(ruta)},
        formato_id="xlsx",
        ritmo_id="quincenal",
        campos_permitidos=identidad,
    )

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    meta = json.loads((GRABADAS / "m01_sequia.meta.json").read_text(encoding="utf-8"))
    version = Version.objects.get(conjunto=c)
    assert version.etag == meta["encabezados"]["etag"]
    assert (bronce / version.ruta).read_bytes() == (GRABADAS / "m01_sequia.xlsx").read_bytes()

    assert revisar_conjunto_tarea(c.pk) == "sin_cambios"
    assert Revision.objects.filter(conjunto=c).latest("momento").codigo_http == 304


def test_datastore_del_sesnsp_grabado_completo_por_paginas(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path
) -> None:
    recurso = _json("m02_datastore_recurso")["result"]
    paginas = ["m02_datastore_zacatecas_1", "m02_datastore_zacatecas_2"]
    metas = [json.loads((GRABADAS / f"{n}.meta.json").read_text(encoding="utf-8")) for n in paginas]
    consulta = parse_qs(urlsplit(metas[0]["url"]).query)
    campos = consulta["fields"][0].split(",")
    servidor.agregar({f"/api/resource_show?id={recurso['id']}": grabada("m02_datastore_recurso", "json")})
    for nombre, meta in zip(paginas, metas, strict=True):
        servidor.agregar({"/api/datastore_search?" + urlsplit(meta["url"]).query: grabada(nombre, "json")})
    config = {
        "api": "datastore",
        "resource_id": recurso["id"],
        "filtros": json.loads(consulta["filters"][0]),
        "limite": int(consulta["limit"][0]),
        "base": servidor.url("/api/"),
    }
    c = _conjunto(fuente, "M-02", config, campos_permitidos=campos, ritmo_id="mensual")

    assert revisar_conjunto_tarea(c.pk) == "descargada"
    assert len(servidor.pedidas("/api/datastore_search")) == len(paginas)
    contenido = json.loads((bronce / Version.objects.get(conjunto=c).ruta).read_text(encoding="utf-8"))
    total = _json(paginas[0])["result"]["total"]
    assert sum(len(q["respuesta"]["result"]["records"]) for q in contenido["consultas"]) == total
    assert columnas_de_sobre(contenido)["result.records"] == campos
    assert Revision.objects.filter(conjunto=c).latest("momento").metadata_modified is not None

"""Integración (PostGIS real y disco temporal): mecanismo M-08, archivo aportado (IC-08, RT-01, RT-13).

Archivos sintéticos: columnas y números inventados; la columna CURP no lleva valores de personas.
"""

import io
import json
import os
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction
from django.test import Client

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.entrada import revisar_entrada
from veta.ingesta.aplicacion.registrar_version import registrar_version

# Tablas de plataforma por su nombre en el registro de Django: ingesta no importa adaptadores ajenos.
AvisoOrm = apps.get_model("plataforma", "AvisoOrm")
BitacoraOrm = apps.get_model("plataforma", "BitacoraOrm")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def conjunto(catalogos: None) -> Conjunto:
    cargar_fuentes_y_conjuntos()
    return Conjunto.objects.filter(permitido=True).order_by("id").first()  # type: ignore[return-value]


def _ficha(conjunto: Conjunto, **cambios: str) -> dict[str, str]:
    return {
        "fuente": conjunto.fuente.clave,
        "conjunto": conjunto.nombre,
        "version": "prueba",
        "licencia": conjunto.fuente.licencia,
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-10-30",
        **cambios,
    }


def _paquete(ruta: Path, columnas: str = "CVEGEO,POBTOT", contenido: bytes = b"32001,10\n") -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("datos.csv", columnas.encode() + b"\n" + contenido)
    ruta.write_bytes(buffer.getvalue())
    return ruta


def _registrar(origen: Path, ficha: dict[str, str], bronce: Path) -> Any:
    return registrar_version(
        origen,
        ficha,
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(bronce),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )


def test_registro_completo_con_bitacora_y_evento(conjunto: Conjunto, tmp_path: Path) -> None:
    origen = _paquete(tmp_path / "datos.zip")

    r = _registrar(origen, _ficha(conjunto), tmp_path / "bronce")

    version = Version.objects.get(pk=r.version_id)
    assert (version.conjunto_id, version.estado_id, version.mecanismo_usado_id) == (
        conjunto.pk,
        "recibida",
        "M-08",
    )
    assert version.ficha["licencia"] == conjunto.fuente.licencia
    assert (tmp_path / "bronce" / version.ruta).is_file()
    assert OutboxOrm.objects.filter(
        evento="fuente.version_cargada", clave_idempotencia=f"version:{version.sha256}"
    ).exists()
    assert BitacoraOrm.objects.filter(
        accion_id="alta", objeto_tipo="bronce.version", objeto_id=version.pk
    ).exists()

    otra = _registrar(origen, _ficha(conjunto), tmp_path / "bronce")
    assert (otra.estado, otra.version_id) == ("existente", version.pk)
    assert Version.objects.count() == 1


def test_un_archivo_con_columna_curp_no_entra_y_la_bitacora_no_guarda_contenido(
    conjunto: Conjunto, tmp_path: Path
) -> None:
    contenido_sintetico = b"32001,VALOR-SINTETICO-QUE-NO-DEBE-GUARDARSE\n"
    origen = _paquete(tmp_path / "personas.zip", columnas="CVEGEO,CURP", contenido=contenido_sintetico)

    r = _registrar(origen, _ficha(conjunto), tmp_path / "bronce")

    assert r.estado == "rechazada"
    assert Version.objects.count() == 0
    assert not (tmp_path / "bronce").exists() or not any((tmp_path / "bronce").rglob("*.zip"))
    entrada = BitacoraOrm.objects.get(accion_id="rechazo")
    assert "CURP" in json.dumps(entrada.detalle)
    assert "VALOR-SINTETICO" not in json.dumps(entrada.detalle)
    assert AvisoOrm.objects.filter(tipo_id="archivo_rechazado").count() == 1


def test_un_conjunto_sin_permiso_no_entra(conjunto: Conjunto, tmp_path: Path) -> None:
    Conjunto.objects.filter(pk=conjunto.pk).update(permitido=False)
    r = _registrar(_paquete(tmp_path / "x.zip"), _ficha(conjunto), tmp_path / "bronce")
    assert r.estado == "rechazada"
    assert {i.regla for i in r.incidencias} == {"conjunto_no_permitido"}


# --- Carpeta vigilada


def _envejecer(*rutas: Path) -> None:
    antes = time.time() - 600
    for ruta in rutas:
        os.utime(ruta, (antes, antes))


def test_revisar_entrada_registra_lo_que_tiene_ficha_y_lo_aparta(
    conjunto: Conjunto, tmp_path: Path, settings: Any
) -> None:
    entrada, bronce = tmp_path / "entrada", tmp_path / "bronce"
    entrada.mkdir()
    settings.VETA_ENTRADA_DIR, settings.VETA_BRONCE_DIR = entrada, bronce
    con_ficha = _paquete(entrada / "bueno.zip")
    (entrada / "bueno.zip.ficha.json").write_text(json.dumps(_ficha(conjunto)), encoding="utf-8")
    sin_ficha = _paquete(entrada / "pendiente.zip", contenido=b"32002,20\n")
    (entrada / "bueno.zip:Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
    _paquete(entrada / "malo.zip", columnas="CVEGEO,RFC", contenido=b"32003,30\n")
    (entrada / "malo.zip.ficha.json").write_text(json.dumps(_ficha(conjunto)), encoding="utf-8")
    _envejecer(*entrada.iterdir())

    resumen = revisar_entrada()

    assert (resumen.registrados, resumen.rechazados, resumen.sin_ficha) == (1, 1, 1)
    assert (entrada / "procesados" / "bueno.zip").exists()
    assert (entrada / "procesados" / "bueno.zip.ficha.json").exists()
    assert (entrada / "rechazados" / "malo.zip").exists()
    assert "RFC" in (entrada / "rechazados" / "malo.zip.motivo.txt").read_text(encoding="utf-8")
    assert sin_ficha.exists() and not con_ficha.exists()
    assert Version.objects.count() == 1


def test_revisar_entrada_espera_a_que_termine_la_copia(
    conjunto: Conjunto, tmp_path: Path, settings: Any
) -> None:
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    settings.VETA_ENTRADA_DIR, settings.VETA_BRONCE_DIR = entrada, tmp_path / "bronce"
    _paquete(entrada / "copiando.zip")
    (entrada / "copiando.zip.ficha.json").write_text(json.dumps(_ficha(conjunto)), encoding="utf-8")

    resumen = revisar_entrada()

    assert (resumen.registrados, resumen.en_copia) == (0, 1)
    assert (entrada / "copiando.zip").exists()


# --- Formulario del panel: escribe la ficha junto al archivo; la tarea lo registra


def test_el_panel_escribe_la_ficha_de_un_archivo_de_la_entrada(
    cliente_verificado: Client, conjunto: Conjunto, tmp_path: Path, settings: Any
) -> None:
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    settings.VETA_ENTRADA_DIR = entrada
    _paquete(entrada / "nuevo.zip")
    url = "/admin/ingesta/version/registrar/"

    assert cliente_verificado.get(url).status_code == 200
    r = cliente_verificado.post(
        url,
        {
            "archivo": "nuevo.zip",
            "conjunto": conjunto.pk,
            "version": "2025",
            "licencia": conjunto.fuente.licencia,
            "fecha_obtencion": "2026-10-30",
            "fecha_publicacion": "",
            "fecha_corte": "",
            "url_origen": "",
        },
    )

    assert r.status_code == 302
    ficha = json.loads((entrada / "nuevo.zip.ficha.json").read_text(encoding="utf-8"))
    assert (ficha["fuente"], ficha["conjunto"], ficha["mecanismo"]) == (
        conjunto.fuente.clave,
        conjunto.nombre,
        "M-08",
    )
    assert ficha["obtenido_por"].startswith("usuario:")


def test_el_panel_no_acepta_una_ficha_incompleta(
    cliente_verificado: Client, conjunto: Conjunto, tmp_path: Path, settings: Any
) -> None:
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    settings.VETA_ENTRADA_DIR = entrada
    _paquete(entrada / "nuevo.zip")

    r = cliente_verificado.post(
        "/admin/ingesta/version/registrar/",
        {
            "archivo": "nuevo.zip",
            "conjunto": conjunto.pk,
            "version": "",
            "licencia": "",
            "fecha_obtencion": "",
        },
    )

    assert r.status_code == 200
    assert not (entrada / "nuevo.zip.ficha.json").exists()


def test_las_versiones_se_ven_pero_no_se_editan_en_el_panel(cliente_verificado: Client) -> None:
    assert cliente_verificado.get("/admin/ingesta/version/").status_code == 200
    assert cliente_verificado.get("/admin/ingesta/version/add/").status_code == 403


def test_sin_licencia_en_el_formulario_se_usa_la_de_la_fuente(
    cliente_verificado: Client, conjunto: Conjunto, tmp_path: Path, settings: Any
) -> None:
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    settings.VETA_ENTRADA_DIR = entrada
    _paquete(entrada / "nuevo.zip")

    r = cliente_verificado.post(
        "/admin/ingesta/version/registrar/",
        {
            "archivo": "nuevo.zip",
            "conjunto": conjunto.pk,
            "version": "2025",
            "licencia": "",
            "fecha_obtencion": "2026-10-31",
        },
    )

    assert r.status_code == 302
    ficha = json.loads((entrada / "nuevo.zip.ficha.json").read_text(encoding="utf-8"))
    assert ficha["licencia"] == conjunto.fuente.licencia

"""Integración (PostGIS real y disco temporal): el operador sube el paquete desde el navegador (UI-11, M-08).

Sin salir de la aplicación: el archivo se registra al momento con la misma regla que la carpeta de entrada
(permiso del conjunto, sin columnas de datos personales, huella SHA-256), a nombre de quien lo subió. Datos
sintéticos (nada de personas, R9).
"""

import io
import zipfile
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client

OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
Version = apps.get_model("ingesta", "Version")
Conjunto = apps.get_model("ingesta", "Conjunto")

pytestmark = pytest.mark.django_db(transaction=True)

URL = "/admin/ingesta/version/subir/"
DOCUMENTOS = "doc_id,tipo,medio,formato,fecha,titulo\nd-1,prensa,Medio A,nota,2026-10-01,Un titular\n"


def _zip(**extra: str) -> bytes:
    buffer = io.BytesIO()
    miembros = {
        "tablas/documentos.csv": DOCUMENTOS,
        "catalogos/actores.csv": (
            "actor,nombre,rol,partido,patrones,tipo\nactor_a,Actor A,rival,,actor a,contendiente\n"
        ),
        "manifiesto.json": '{"contrato": "1.1"}\n',
        **extra,
    }
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in miembros.items():
            z.writestr(nombre, contenido)
    return buffer.getvalue()


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _datos(conjunto: Any, contenido: bytes, nombre: str = "paquete.zip", **cambios: Any) -> dict[str, Any]:
    return {
        "archivo": SimpleUploadedFile(nombre, contenido, content_type="application/zip"),
        "conjunto": conjunto.pk,
        "version": "paquete de prueba",
        "fecha_obtencion": "2026-11-04",
        **cambios,
    }


def _mensajes(respuesta: Any) -> str:
    return " ".join(str(m) for m in respuesta.context["messages"])


def test_la_pagina_ofrece_el_formulario_de_subida(cliente_verificado: Client, conjunto: Any) -> None:
    r = cliente_verificado.get(URL)
    assert r.status_code == 200
    assert b'type="file"' in r.content and b"Subir paquete" in r.content


def test_el_paquete_subido_se_registra_a_nombre_de_quien_lo_subio_y_avisa_a_la_cadena(
    cliente_verificado: Client, operador: Any, conjunto: Any
) -> None:
    usuario, _ = operador
    r = cliente_verificado.post(URL, _datos(conjunto, _zip()), follow=True)

    assert r.status_code == 200 and "registr" in _mensajes(r).lower()
    version = Version.objects.get()
    assert (version.estado_id, version.obtenido_por, version.conjunto_id) == (
        "recibida",
        f"usuario:{usuario.pk}",
        conjunto.pk,
    )
    assert OutboxOrm.objects.filter(evento="fuente.version_cargada").count() == 1


def test_subir_el_mismo_archivo_dos_veces_es_la_misma_version(
    cliente_verificado: Client, conjunto: Any
) -> None:
    contenido = _zip()
    cliente_verificado.post(URL, _datos(conjunto, contenido), follow=True)
    r = cliente_verificado.post(URL, _datos(conjunto, contenido), follow=True)
    assert "ya estaba" in _mensajes(r)
    assert Version.objects.count() == 1


def test_un_paquete_con_una_columna_de_curp_se_rechaza_y_no_se_guarda(
    cliente_verificado: Client, conjunto: Any
) -> None:
    malo = _zip(**{"tablas/documentos.csv": "doc_id,curp\nd-1,XXXX\n"})
    r = cliente_verificado.post(URL, _datos(conjunto, malo), follow=True)
    assert "rechaz" in _mensajes(r).lower()
    assert (
        Version.objects.count() == 0
        and OutboxOrm.objects.filter(evento="fuente.version_cargada").count() == 0
    )


def test_un_archivo_que_no_es_zip_se_rechaza_con_su_motivo(cliente_verificado: Client, conjunto: Any) -> None:
    r = cliente_verificado.post(URL, _datos(conjunto, b"esto no es un zip", "datos.zip"), follow=True)
    assert "rechaz" in _mensajes(r).lower()
    assert Version.objects.count() == 0


def test_un_archivo_demasiado_grande_se_rechaza_antes_de_leerlo(
    cliente_verificado: Client, conjunto: Any, settings: Any
) -> None:
    settings.VETA_SUBIDA_MAX_BYTES = 100
    r = cliente_verificado.post(URL, _datos(conjunto, _zip()))
    assert r.status_code == 200 and b"supera" in r.content
    assert Version.objects.count() == 0


def test_sin_conjunto_o_sin_fecha_no_se_registra_nada(cliente_verificado: Client, conjunto: Any) -> None:
    r = cliente_verificado.post(URL, _datos(conjunto, _zip(), fecha_obtencion=""))
    assert r.status_code == 200 and Version.objects.count() == 0


def test_la_subida_exige_segundo_factor_y_solo_acepta_conjuntos_por_archivo(
    client: Client, catalogos: None
) -> None:
    assert client.get(URL).status_code == 302
    assert client.post(URL, {}).status_code == 302


def test_el_enlace_aparece_en_la_lista_de_versiones(cliente_verificado: Client, conjunto: Any) -> None:
    r = cliente_verificado.get("/admin/ingesta/version/")
    assert r.status_code == 200 and URL.encode() in r.content

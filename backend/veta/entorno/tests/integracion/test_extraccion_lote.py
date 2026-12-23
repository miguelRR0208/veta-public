"""Extracción de un lote por archivo contra PostGIS (C-61): exportar, llenar la plantilla, subir y terminar.

Datos sintéticos (los de `test_captura`): actores, medios, municipios y textos inventados.
"""

import csv
import io
import json
import zipfile
from typing import Any

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from veta.entorno.adaptadores.orm.discurso import Afirmacion, TemaDiscurso
from veta.entorno.adaptadores.orm.recoleccion import DemandaCiudadana, LoteCaptura, LoteDocumento
from veta.entorno.dominio.extraccion_lote import TAPADO
from veta.entorno.tests.integracion.test_captura import (  # noqa: F401  (fixtures)
    P1,
    P2,
    _armar,
    _catalogo_municipal,
    _pieza,
    _vistas_vacias,
    base,
)

pytestmark = pytest.mark.django_db(transaction=True)

LOTE = "prensa-2026-0001"
RUTA = f"/api/captura/lotes/{LOTE}"
UsoIA = apps.get_model("plataforma", "RegistroUsoIA")
Version = apps.get_model("ingesta", "Version")


def _csv(texto: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(texto.decode("utf-8-sig"))))


def _escribir(columnas: list[str], filas: list[dict[str, str]]) -> str:
    salida = io.StringIO()
    w = csv.DictWriter(salida, fieldnames=columnas, lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    return salida.getvalue()


def _extraccion(
    exportado: bytes, *, manifiesto: dict[str, Any] | None = None, **tablas: list[dict[str, str]]
) -> bytes:
    """El contenido de paquete/ del ZIP exportado con las tablas y datos del manifiesto dados."""
    origen = zipfile.ZipFile(io.BytesIO(exportado))
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as z:
        for nombre in origen.namelist():
            if not nombre.startswith("paquete/"):
                continue
            miembro = nombre[len("paquete/") :]
            corto = miembro.removeprefix("tablas/").removesuffix(".csv")
            if miembro == "manifiesto.json":
                datos = json.loads(origen.read(nombre))
                datos.update(manifiesto or {})
                z.writestr(miembro, json.dumps(datos))
            elif corto in tablas:
                columnas = next(csv.reader(io.StringIO(origen.read(nombre).decode("utf-8-sig"))))
                z.writestr(miembro, _escribir(columnas, tablas[corto]))
            else:
                z.writestr(miembro, origen.read(nombre))
    return salida.getvalue()


AFIRMACION = {
    "afirmacion_id": f"{LOTE}.a001",
    "lote_id": LOTE,
    "doc_id": "p-1",
    "actor": "candidato_a",
    "localizador": "§1",
    "forma": "cita_directa",
    "hablante_confianza": "na",
    "tema": "agua",
    "subtema": "presa",
    "afirmacion": P1,
    "tipo": "propuesta",
    "concrecion": "propuesta",
    "municipios": "Municipio Uno",
    "municipios_clave": "32010",
    "actores_mencionados": "",
    "blanco": "",
    "datos_citados": "",
    "notas": "",
    "revisado": "por_verificar_fuente",
}
SENAL = {
    "senal_id": f"{LOTE}.d001",
    "doc_id": "p-1",
    "localizador": "§2",
    "municipio": "32010",
    "tema": "agua",
    "asunto": "falta de agua",
    "tipo": "queja",
    "formulada_por": "ciudadania",
    "fragmento": "Vecinos se quejaron de la falta de agua",
    "notas": "",
}
LEIDO_P2 = {"leidos_sin_registros": ["p-2"], "modelo": "asistente de prueba"}


def _subir(cliente: Client, contenido: bytes) -> Any:
    archivo = SimpleUploadedFile(f"{LOTE}_extraccion.zip", contenido, content_type="application/zip")
    return cliente.post(f"{RUTA}/extraccion", {"archivo": archivo})


def _dos_notas(datos: dict[str, Any], cliente: Client) -> bytes:
    _pieza(datos, "p-1", [P1, P2])
    _pieza(datos, "p-2", [P2])
    assert _armar()[0] == [LOTE]
    r = cliente.get(f"{RUTA}/exportar")
    assert r.status_code == 200 and r["Content-Type"] == "application/zip"
    return bytes(r.content)


def _estados() -> dict[str, str]:
    return dict(
        LoteDocumento.objects.filter(lote__lote_id=LOTE).values_list(
            "documento_texto__documento__doc_id", "estado_id"
        )
    )


def test_exportar_llenar_subir_y_terminar(base: dict[str, Any], cliente_verificado: Client) -> None:  # noqa: F811
    exportado = _dos_notas(base, cliente_verificado)
    z = zipfile.ZipFile(io.BytesIO(exportado))
    nombres = set(z.namelist())
    assert {"LEEME.txt", "instrucciones_extraccion.md", f"{LOTE}.txt", "paquete/manifiesto.json"} <= nombres
    assert {
        "paquete/textos/p-1.txt",
        "paquete/tablas/afirmaciones.csv",
        "paquete/catalogos/temas.csv",
    } <= nombres
    assert f"[§1] {P1}" in z.read("paquete/textos/p-1.txt").decode()
    assert {d["doc_id"] for d in _csv(z.read("paquete/tablas/documentos.csv"))} == {"p-1", "p-2"}
    assert "candidato_a" in {a["actor"] for a in _csv(z.read("paquete/catalogos/actores.csv"))}

    contenido = _extraccion(exportado, manifiesto=LEIDO_P2, afirmaciones=[AFIRMACION], demanda=[SENAL])
    r = _subir(cliente_verificado, contenido)
    assert r.status_code == 200, r.json()
    datos = r.json()
    assert (datos["estado_carga"], datos["capturados"], datos["sin_afirmaciones"], datos["terminado"]) == (
        "completa",
        1,
        1,
        True,
    )
    lote = LoteCaptura.objects.get(lote_id=LOTE)
    assert lote.estado_id == "capturado"
    afirmacion = Afirmacion.objects.get(afirmacion_id=f"{LOTE}.a001")
    assert afirmacion.lote_captura_id == lote.pk and afirmacion.fragmento.localizador == "§1"
    senal = DemandaCiudadana.objects.get(clave_paquete=f"{LOTE}.d001")
    assert (senal.lote_id, senal.asunto) == (lote.pk, "falta de agua")
    assert _estados() == {"p-1": "capturado", "p-2": "sin_afirmaciones"}
    uso = UsoIA.objects.get(proceso="extraccion_lote")
    assert (uso.modelo, uso.entrada_ref, uso.decision_id) == (
        "asistente de prueba",
        f"lote:{LOTE}",
        "aceptado",
    )

    # Subir lo mismo otra vez crea otra versión (el paquete se rearma desde la base) y no duplica nada.
    versiones = Version.objects.count()
    r = _subir(cliente_verificado, contenido)
    assert r.status_code == 200 and r.json()["terminado"] is False
    assert Version.objects.count() == versiones + 1
    assert Afirmacion.objects.filter(lote_captura=lote, vigente=True).count() == 1


def test_sin_declarar_el_documento_sigue_pendiente(base: dict[str, Any], cliente_verificado: Client) -> None:  # noqa: F811
    exportado = _dos_notas(base, cliente_verificado)
    r = _subir(cliente_verificado, _extraccion(exportado, afirmaciones=[AFIRMACION]))
    assert r.status_code == 200, r.json()
    datos = r.json()
    assert (datos["capturados"], datos["pendientes"], datos["terminado"]) == (1, 1, False)
    assert "p-2" in datos["avisos"][0]
    assert _estados() == {"p-1": "capturado", "p-2": "pendiente"}
    assert not UsoIA.objects.exists()  # sin modelo en el manifiesto: lo extrajo una persona


def test_lo_del_archivo_fuera_de_las_tablas_no_cuenta(
    base: dict[str, Any],  # noqa: F811
    cliente_verificado: Client,
) -> None:
    exportado = _dos_notas(base, cliente_verificado)
    original = zipfile.ZipFile(
        io.BytesIO(_extraccion(exportado, manifiesto=LEIDO_P2, afirmaciones=[AFIRMACION]))
    )
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as z:
        for nombre in original.namelist():
            contenido = original.read(nombre)
            if nombre == "catalogos/temas.csv":  # un tema inventado en el catálogo del archivo
                contenido += b"tema_inventado,Inventado\n"
            if nombre == "textos/p-1.txt":  # un texto cambiado
                contenido = b"[titular] otro\n[\xc2\xa71] Texto que no es el de la nota.\n"
            z.writestr(nombre, contenido)
    r = _subir(cliente_verificado, salida.getvalue())
    assert r.status_code == 200, r.json()
    assert not TemaDiscurso.objects.filter(clave="tema_inventado").exists()
    assert Afirmacion.objects.get(afirmacion_id=f"{LOTE}.a001").fragmento.texto == P1


def test_un_archivo_que_no_es_del_lote_no_toca_nada(base: dict[str, Any], cliente_verificado: Client) -> None:  # noqa: F811
    exportado = _dos_notas(base, cliente_verificado)
    sin_prefijo = {**AFIRMACION, "afirmacion_id": f"{LOTE}-001"}
    r = _subir(cliente_verificado, _extraccion(exportado, afirmaciones=[sin_prefijo]))
    assert r.status_code == 422
    assert any("debe empezar con" in e for e in r.json()["errores"])
    r = _subir(cliente_verificado, _extraccion(exportado, manifiesto={"retirar": {"documentos": ["p-9"]}}))
    assert r.status_code == 422 and any("retirar" in e for e in r.json()["errores"])
    assert not Afirmacion.objects.exists()
    assert LoteCaptura.objects.get(lote_id=LOTE).estado_id == "pendiente"
    assert _subir(cliente_verificado, b"no es zip").status_code == 422
    assert cliente_verificado.get("/api/captura/lotes/prensa-2026-0099/exportar").status_code == 404


def test_una_carga_parcial_no_marca_nada(base: dict[str, Any], cliente_verificado: Client) -> None:  # noqa: F811
    exportado = _dos_notas(base, cliente_verificado)
    forma_inexistente = {**AFIRMACION, "afirmacion_id": f"{LOTE}.a002", "forma": "inventada"}
    contenido = _extraccion(exportado, manifiesto=LEIDO_P2, afirmaciones=[AFIRMACION, forma_inexistente])
    r = _subir(cliente_verificado, contenido)
    assert r.status_code == 200, r.json()
    datos = r.json()
    assert datos["estado_carga"] == "parcial" and datos["terminado"] is False and datos["avisos"]
    assert _estados() == {"p-1": "pendiente", "p-2": "pendiente"}
    uso = UsoIA.objects.get(proceso="extraccion_lote")
    assert uso.decision_id is None


def test_los_nombres_por_revisar_salen_tapados(base: dict[str, Any], cliente_verificado: Client) -> None:  # noqa: F811
    marca = {"localizador": "§1", "inicio": 3, "fin": 12}
    _pieza(base, "p-1", [P1, P2], marcas=[marca])
    _armar()
    z = zipfile.ZipFile(io.BytesIO(cliente_verificado.get(f"{RUTA}/exportar").content))
    for nombre in (f"{LOTE}.txt", "paquete/textos/p-1.txt"):
        texto = z.read(nombre).decode()
        assert TAPADO in texto and P1[3:12] not in texto, nombre

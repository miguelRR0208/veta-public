"""Integración (PostGIS real), E6 sesión 3: M-03, M-05, M-06, M-07 y el procesador tabular genérico.

Nada sale a la red: el catálogo CKAN y el PDF los sirve el servidor local. Los valores esperados se calculan
de los datos de prueba.
"""

import csv
import io
import json
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from django.apps import apps
from django.db import transaction
from django.utils import timezone

from veta.compartido.eventos import EventoDominio
from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.archivos.plantilla import generar_plantilla
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Fuente, Version
from veta.ingesta.adaptadores.orm.plata import Carga, MarcaCalidad
from veta.ingesta.adaptadores.orm.plata_tabular import DatoTabular
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.repositorio_seguimiento import (
    RepositorioSeguimientoOrm,
    RepositorioTablasPdfOrm,
)
from veta.ingesta.adaptadores.orm.seguimiento import (
    DescargaAsistida,
    DiaInhabil,
    PlazoTransparencia,
    SolicitudTransparencia,
    TablaPdf,
)
from veta.ingesta.adaptadores.tareas import seguimiento as tarea_seguimiento
from veta.ingesta.adaptadores.tareas.procesamiento import procesar, reprocesar_desactualizadas
from veta.ingesta.adaptadores.tareas.revision import revisar_conjunto_tarea
from veta.ingesta.aplicacion import seguimiento, tablas_pdf
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.dominio import transparencia as tr
from veta.ingesta.dominio.tabular import leer_esquema
from veta.ingesta.tests.pdf_prueba import pdf_con_tablas
from veta.ingesta.tests.servidor_local import Ruta, ServidorLocal, servidor_local

pytestmark = pytest.mark.django_db(transaction=True)
AvisoOrm = apps.get_model("plataforma", "AvisoOrm")

ESQUEMA: dict[str, Any] = {
    "procesador": "tabular",
    "clave": {"columna": "Clave", "nivel": "municipio", "prefijo": "32", "digitos": 3},
    "columnas": [{"nombre": "Monto", "variable": "monto", "min": 0}],
}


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
        clave="F-98", institucion="Fuente de prueba", nivel_id="estatal", licencia="Libre uso de prueba"
    )


def _conjunto(fuente: Fuente, mecanismo: str, **campos: Any) -> Conjunto:
    datos: dict[str, Any] = {
        "nombre": f"Conjunto {mecanismo}",
        "mecanismo_id": mecanismo,
        "punto_acceso": "prueba",
        "formato_id": "csv",
        "ritmo_id": "mensual",
        "nivel_territorial_id": "municipio",
        "permitido": True,
        "revision_activa": True,
    }
    datos.update(campos)
    return Conjunto.objects.create(fuente=fuente, **datos)


def _registrar(origen: Path, conjunto: Conjunto, bronce: Path, mecanismo: str = "M-08") -> int:
    ficha = {
        "fuente": conjunto.fuente.clave,
        "conjunto": conjunto.nombre,
        "version": "prueba",
        "licencia": conjunto.fuente.licencia,
        "mecanismo": mecanismo,
        "fecha_obtencion": "2026-11-06",
    }
    resultado = registrar_version(
        origen,
        ficha,
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(bronce),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert resultado.estado == "registrada", resultado.incidencias
    assert resultado.version_id is not None
    return resultado.version_id


def _evento(version_id: int) -> EventoDominio:
    version = Version.objects.get(pk=version_id)
    return EventoDominio(
        "fuente.version_cargada",
        {"version_id": version_id, "conjunto_id": version.conjunto_id},
        f"version:{version.sha256}",
    )


def _csv(filas: list[list[str]]) -> bytes:
    salida = io.StringIO()
    csv.writer(salida, lineterminator="\n").writerows(filas)
    return salida.getvalue().encode()


# ------------------------------------------------------------------------------------------ M-03
def _paquete_ckan(modificado: str) -> bytes:
    recursos = [
        {
            "name": "Cobertura 2025",
            "format": "CSV",
            "url": "https://www.datos.gob.mx/x/cobertura.csv",
            "last_modified": modificado,
        },
        {
            "name": "Diccionario",
            "format": "PDF",
            "url": "https://www.datos.gob.mx/x/dic.pdf",
            "last_modified": "2027-01-01T00:00:00",
        },
    ]
    return json.dumps(
        {"success": True, "result": {"metadata_modified": modificado, "resources": recursos}}
    ).encode()


def test_m03_descarga_asistida_recorre_su_ciclo(
    fuente: Fuente, servidor: ServidorLocal, bronce: Path, tmp_path: Path
) -> None:
    """Detectada → aviso → archivo depositado → versión registrada → cerrada (criterio de aceptación)."""
    estado = {"modificado": "2026-10-01T10:00:00"}
    servidor.agregar(
        {
            "/api/3/action/package_show?id=cobertura-movil": lambda _p: Ruta(
                _paquete_ckan(estado["modificado"]), 200
            )
        }
    )
    configuracion = {
        "paquete": "cobertura-movil",
        "motivo": "P-17: un clic por archivo",
        "base": servidor.url("/api/3/action/"),
        "recurso": r"\.csv$",
    }
    c = _conjunto(fuente, "M-03", configuracion=configuracion)

    assert revisar_conjunto_tarea(c.pk) == "asistida"
    descarga = DescargaAsistida.objects.get(conjunto=c)
    assert (descarga.estado_id, descarga.url_navegador) == (
        "pendiente",
        "https://www.datos.gob.mx/x/cobertura.csv",
    )
    assert descarga.metadata_modified is not None and descarga.metadata_modified.isoformat().startswith(
        "2026-10-01"
    )
    assert AvisoOrm.objects.filter(tipo_id="descarga_asistida").count() == 1
    # El mismo cambio no abre otra descarga ni vuelve a avisar; el diccionario (PDF) no cuenta.
    assert revisar_conjunto_tarea(c.pk) == "sin_cambios"
    assert AvisoOrm.objects.filter(tipo_id="descarga_asistida").count() == 1
    assert Version.objects.filter(conjunto=c).count() == 0  # M-03 nunca baja el archivo solo

    archivo = tmp_path / "cobertura.csv"
    archivo.write_bytes(_csv([["Clave", "Monto"], ["10", "5"]]))
    version_id = _registrar(archivo, c, bronce, "M-03")
    tarea_seguimiento.al_cargar_version(_evento(version_id))
    descarga.refresh_from_db()
    assert (descarga.estado_id, descarga.version_id) == ("recibida", version_id)

    # Un cambio nuevo del catálogo abre otra descarga.
    estado["modificado"] = "2026-11-01T10:00:00"
    assert revisar_conjunto_tarea(c.pk) == "asistida"
    assert DescargaAsistida.objects.filter(conjunto=c, estado_id="pendiente").count() == 1
    assert AvisoOrm.objects.filter(tipo_id="descarga_asistida").count() == 2


# ------------------------------------------------------------------------------------------ M-05
TABLA_FONDOS = [["Clave", "Monto"], ["10", "1500"], ["56", "2750.5"], ["", "Total"]]
TABLA_PERSONAL = [["Nombre", "CURP"], ["Ana", "XXXX"]]


def test_m05_ningun_numero_del_pdf_llega_a_plata_sin_revision(
    fuente: Fuente,
    servidor: ServidorLocal,
    bronce: Path,
    crear_usuario: Callable[[str], Any],
) -> None:
    pdf = pdf_con_tablas([TABLA_FONDOS, TABLA_PERSONAL])
    servidor.agregar({"/docs/fondos.pdf": Ruta(pdf, 200, {"ETag": '"f1"'})})
    c = _conjunto(
        fuente,
        "M-05",
        formato_id="pdf",
        configuracion={"url": servidor.url("/docs/fondos.pdf")},
        esquema_esperado=ESQUEMA,
    )
    assert revisar_conjunto_tarea(c.pk) == "descargada"
    version = Version.objects.get(conjunto=c)
    assert version.ruta.endswith(".pdf") and version.mecanismo_usado_id == "M-05"

    # El procesamiento llega antes que la extracción: espera.
    assert procesar(version.pk).estado == "pendiente_revision"
    tarea_seguimiento.al_cargar_version(_evento(version.pk))
    tablas = list(TablaPdf.objects.filter(version=version).order_by("pagina"))
    assert [(t.pagina, t.indice) for t in tablas] == [(1, 1), (2, 1)]
    assert tablas[0].celdas == TABLA_FONDOS
    assert (tablas[0].estado_id, tablas[1].estado_id) == ("pendiente", "descartada")  # CURP: RT-13
    assert "CURP" in tablas[1].nota
    assert AvisoOrm.objects.filter(tipo_id="tablas_pdf_por_revisar").count() == 1
    tarea_seguimiento.al_cargar_version(_evento(version.pk))  # idempotente
    assert TablaPdf.objects.filter(version=version).count() == 2

    assert procesar(version.pk).estado == "pendiente_revision"
    assert not DatoTabular.objects.exists()

    # R7: sin persona no se aprueba; una persona aprueba y la versión pasa a plata.
    with pytest.raises(tablas_pdf.RevisionInvalida):
        tablas_pdf.revisar_tabla(
            tablas[0].pk,
            aprobar=True,
            usuario_id=None,
            momento=timezone.now(),
            repo=RepositorioTablasPdfOrm(),
        )
    operador = crear_usuario("operador-pdf")
    revisada = tablas_pdf.revisar_tabla(
        tablas[0].pk,
        aprobar=True,
        usuario_id=operador.pk,
        momento=timezone.now(),
        repo=RepositorioTablasPdfOrm(),
    )
    assert revisada.lista
    assert procesar(version.pk).estado == "completa"
    esperados = {"32" + fila[0].zfill(3): Decimal(fila[1]) for fila in TABLA_FONDOS[1:] if fila[0]}
    guardados = {d.cvegeo: d.valor for d in DatoTabular.objects.filter(version=version, variable="monto")}
    assert guardados == esperados
    assert TablaPdf.objects.get(pk=tablas[0].pk).revisado_por == operador.pk


# ------------------------------------------------------------------------------------------ M-06
def test_m06_plantilla_se_captura_y_se_procesa_con_el_generico(
    fuente: Fuente, bronce: Path, tmp_path: Path
) -> None:
    c = _conjunto(fuente, "M-06", formato_id="xlsx", revision_activa=False, esquema_esperado=ESQUEMA)
    esquema, _ = leer_esquema(ESQUEMA)
    assert esquema is not None
    territorios = [("32010", "Fresnillo"), ("32056", "Zacatecas")]
    libro = openpyxl.load_workbook(io.BytesIO(generar_plantilla(esquema, c.nombre, territorios)))
    assert libro.sheetnames == ["Captura", "Instrucciones"]
    hoja = libro["Captura"]
    encabezado = [celda.value for celda in hoja[1]]
    assert encabezado == ["Clave", "Territorio", "Monto"]
    assert [(hoja.cell(i, 1).value, hoja.cell(i, 2).value) for i in (2, 3)] == [
        ("010", "Fresnillo"),
        ("056", "Zacatecas"),
    ]
    capturados = {2: 120, 3: 80}
    for fila, valor in capturados.items():
        hoja.cell(fila, 3).value = valor
    archivo = tmp_path / "captura.xlsx"
    libro.save(archivo)

    version_id = _registrar(archivo, c, bronce, "M-06")
    assert procesar(version_id).estado == "completa"
    guardados = {d.cvegeo: d.valor for d in DatoTabular.objects.filter(version_id=version_id)}
    assert guardados == {territorios[f - 2][0]: Decimal(v) for f, v in capturados.items()}


# ------------------------------------------------------------------------------------------ M-07
def test_m07_plazos_aviso_por_vencer_y_cierre_con_la_respuesta(
    fuente: Fuente, bronce: Path, tmp_path: Path
) -> None:
    c = _conjunto(fuente, "M-07", revision_activa=False, esquema_esperado=ESQUEMA)
    repo = RepositorioSeguimientoOrm()
    envio = date(2026, 11, 6)
    assert seguimiento.fecha_limite(envio, repo=repo) is None  # sin plazos configurados no se supone la ley
    PlazoTransparencia.objects.create(clave="respuesta", dias_habiles=10)
    PlazoTransparencia.objects.create(clave="aviso", dias_habiles=3)
    DiaInhabil.objects.create(fecha=date(2026, 11, 16), motivo="día inhábil de prueba")
    limite = seguimiento.fecha_limite(envio, repo=repo)
    assert limite == tr.sumar_dias_habiles(envio, 10, {date(2026, 11, 16)})
    assert limite is not None
    solicitud = SolicitudTransparencia.objects.create(
        folio="330000000000001",
        dependencia="Dependencia de prueba",
        conjunto=c,
        texto_solicitud="Montos por municipio",
        fecha_envio=envio,
        fecha_limite=limite,
    )
    assert seguimiento.revisar_solicitudes(envio, repo=repo) == 0
    cerca = next(
        envio + timedelta(days=n)
        for n in range(40)
        if tr.por_vencer(envio + timedelta(days=n), limite, 3, {date(2026, 11, 16)})
    )
    assert seguimiento.revisar_solicitudes(cerca, repo=repo) == 1
    assert (
        seguimiento.revisar_solicitudes(cerca + timedelta(days=1), repo=repo) == 0
    )  # un aviso por fecha límite
    assert AvisoOrm.objects.filter(tipo_id="transparencia_por_vencer").count() == 1

    archivo = tmp_path / "respuesta.csv"
    archivo.write_bytes(_csv([["Clave", "Monto"], ["10", "7"]]))
    version_id = _registrar(archivo, c, bronce, "M-07")
    tarea_seguimiento.al_cargar_version(_evento(version_id))
    solicitud.refresh_from_db()
    assert (solicitud.estado_id, solicitud.version_respuesta_id) == ("respondida", version_id)


# ------------------------------------------------------------------------------- procesador genérico
def test_generico_csv_cambio_brusco_y_reproceso_al_cambiar_el_esquema(
    fuente: Fuente, bronce: Path, tmp_path: Path
) -> None:
    esquema = {**ESQUEMA, "dimensiones": ["Anio"]}
    c = _conjunto(fuente, "M-08", revision_activa=False, esquema_esperado=esquema)
    primera = [["Clave", "Anio", "Monto"], ["10", "2025", "100"], ["56", "2025", "50"], ["99x", "2025", "1"]]
    a = tmp_path / "v1.csv"
    a.write_bytes(_csv(primera))
    v1 = _registrar(a, c, bronce)
    resultado = procesar(v1)
    assert resultado.estado == "parcial"  # la clave ilegible va a cuarentena; lo demás pasa
    assert resultado.carga is not None and resultado.carga.filas_detenidas == 1

    segunda = [["Clave", "Anio", "Monto"], ["10", "2025", "500"], ["56", "2025", "51"]]
    b = tmp_path / "v2.csv"
    b.write_bytes(_csv(segunda))
    v2 = _registrar(b, c, bronce)
    assert procesar(v2).estado == "completa"
    marcadas = MarcaCalidad.objects.filter(tipo_id="cambio_brusco", carga__version_id=v2).values_list(
        "columna", flat=True
    )
    # 100 → 500 pasa el umbral de 100% (cambio relativo simétrico); 50 → 51 no.
    assert list(marcadas) == ["monto|Anio=2025"]

    # Cambiar el esquema cambia la versión del procesador: se reprocesa desde bronce y queda vigente.
    Conjunto.objects.filter(pk=c.pk).update(esquema_esperado={**esquema, "nulos": ["-"]})
    assert reprocesar_desactualizadas().por_estado == {"parcial": 1, "completa": 1}
    vigentes = Carga.objects.filter(version_id=v2, vigente=True)
    assert vigentes.count() == 1 and vigentes.get().procesador_version.startswith("tabular-1:")


def test_esquema_invalido_detiene_la_version_y_avisa(fuente: Fuente, bronce: Path, tmp_path: Path) -> None:
    c = _conjunto(
        fuente, "M-08", revision_activa=False, esquema_esperado={"procesador": "tabular", "columnas": []}
    )
    a = tmp_path / "x.csv"
    a.write_bytes(_csv([["Clave", "Monto"], ["10", "1"]]))
    version_id = _registrar(a, c, bronce)
    assert procesar(version_id).estado == "detenida"
    assert AvisoOrm.objects.filter(tipo_id="carga_detenida").exists()

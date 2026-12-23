"""Integración (PostGIS real): tablas comunes de plata y procesamiento de una versión, con un procesador
sintético (los procesadores reales de cada conjunto llegan en sus commits).
"""

import io
import zipfile
from collections.abc import Iterator, Sequence
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import IntegrityError, transaction

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.ingesta.adaptadores.orm.plata import Carga, Cuarentena, MarcaCalidad, Validacion
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.repositorio_plata import RepositorioPlataOrm
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos
from veta.ingesta.aplicacion.procesar_version import procesadores, procesar_version
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.dominio.reglas import Accion, Alcance, Incidencia
from veta.ingesta.puertos.plata import FilaPlata, Lote

pytestmark = pytest.mark.django_db(transaction=True)
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")


class ProcesadorSintetico:
    tabla = "plata.sintetica"

    def __init__(self, incidencias: Sequence[Incidencia] = ()) -> None:
        self.incidencias = list(incidencias)

    def leer(self, ruta: Path) -> Lote:
        assert ruta.is_file()
        filas = [FilaPlata(n, f"3200{n}", {"POBTOT": n}) for n in (2, 3)]
        return Lote(2, filas, self.incidencias, {f.fila_origen: {"CVEGEO": f.cvegeo} for f in filas})

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        return {f.fila_origen: f.fila_origen for f in filas}


@pytest.fixture
def version(catalogos: None, tmp_path: Path, settings: Any) -> Iterator[Version]:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    # Conjunto propio de la prueba: los del catálogo tienen su procesador real (el del Marco, por ejemplo).
    conjunto = Conjunto.objects.create(
        fuente=Conjunto.objects.filter(permitido=True).first().fuente,  # type: ignore[union-attr]
        nombre="Conjunto sintético de las pruebas de plata",
        mecanismo_id="M-08",
        punto_acceso="sin acceso: solo pruebas",
        formato_id="zip",
        ritmo_id="anual",
        nivel_territorial_id="municipio",
        permitido=True,
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("datos.csv", "CVEGEO,POBTOT\n32002,2\n32003,3\n")
    origen = tmp_path / "datos.zip"
    origen.write_bytes(buffer.getvalue())
    ficha = {
        "fuente": conjunto.fuente.clave,
        "conjunto": conjunto.nombre,
        "version": "prueba",
        "licencia": conjunto.fuente.licencia,
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-10-30",
    }
    r = registrar_version(
        origen,
        ficha,
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(tmp_path / "bronce"),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert r.version_id is not None, r.incidencias
    llave = (conjunto.fuente.clave, conjunto.nombre)
    anterior = procesadores.obtener(llave)
    yield Version.objects.get(pk=r.version_id)
    # Deja el registro como estaba: el procesador real de ese conjunto lo usan otras pruebas.
    if anterior is None:
        procesadores.quitar(llave)
    else:
        procesadores.registrar(llave, anterior)


def _registrar_procesador(version: Version, procesador: ProcesadorSintetico) -> None:
    procesadores.registrar((version.conjunto.fuente.clave, version.conjunto.nombre), procesador)


def _procesar(version: Version, tmp_path: Path) -> Any:
    return procesar_version(
        version.pk,
        repo=RepositorioPlataOrm(),
        procesadores=procesadores,
        raiz_bronce=tmp_path / "bronce",
        transaccion=transaction.atomic,
    )


def test_procesar_guarda_la_carga_y_publica_el_evento(version: Version, tmp_path: Path) -> None:
    _registrar_procesador(version, ProcesadorSintetico())

    r = _procesar(version, tmp_path)

    carga = Carga.objects.get(pk=r.carga.id)
    assert (carga.estado_id, carga.filas_leidas, carga.filas_cargadas, carga.filas_detenidas) == (
        "completa",
        2,
        2,
        0,
    )
    assert carga.fin is not None
    assert Version.objects.get(pk=version.pk).estado_id == "procesada"
    assert OutboxOrm.objects.filter(evento="plata.conjunto_validado").count() == 1

    assert _procesar(version, tmp_path).estado == "existente"
    assert Carga.objects.count() == 1


def test_validaciones_cuarentena_y_marcas_quedan_en_plata(version: Version, tmp_path: Path) -> None:
    detenida = Incidencia(
        "valor_ilegible", Accion.DETENER, Alcance.REGISTRO, 3, "POBTOT", "abc", "ilegible", None, None
    )
    marcada = Incidencia(
        "precision_baja", Accion.MARCAR, Alcance.VALOR, 2, "POBTOT", "31", "CV alto", "30", "precision_baja"
    )
    _registrar_procesador(version, ProcesadorSintetico([detenida, marcada]))

    r = _procesar(version, tmp_path)

    assert r.estado == "parcial"
    assert Validacion.objects.filter(carga_id=r.carga.id).count() == 2
    (cuarentena,) = Cuarentena.objects.all()
    assert (cuarentena.estado_id, cuarentena.registro_original) == ("pendiente", {"CVEGEO": "32003"})
    (marca,) = MarcaCalidad.objects.all()
    assert marca.columna == "POBTOT"
    assert (marca.tabla, marca.fila_id, marca.tipo_id, marca.carga_id) == (
        "plata.sintetica",
        2,
        "precision_baja",
        r.carga.id,
    )


def test_un_archivo_detenido_deja_la_version_en_cuarentena_con_aviso(
    version: Version, tmp_path: Path
) -> None:
    falta = Incidencia(
        "columna_faltante", Accion.DETENER, Alcance.ARCHIVO, None, "X", None, "falta X", None, None
    )
    _registrar_procesador(version, ProcesadorSintetico([falta]))

    r = _procesar(version, tmp_path)

    assert r.estado == "detenida"
    assert Version.objects.get(pk=version.pk).estado_id == "cuarentena"
    assert apps.get_model("plataforma", "AvisoOrm").objects.filter(tipo_id="carga_detenida").count() == 1


def test_la_carga_es_unica_por_version_y_reglas(version: Version) -> None:
    Carga.objects.create(version=version, regla_version="r1", estado_id="completa")
    with pytest.raises(IntegrityError), transaction.atomic():
        Carga.objects.create(version=version, regla_version="r1", estado_id="completa")


def test_el_comando_procesa_las_versiones_que_esperaban(
    version: Version, tmp_path: Path, settings: Any
) -> None:
    salida = StringIO()
    call_command("procesar_versiones", stdout=salida)
    assert "sin procesador: 1" in salida.getvalue()
    assert Version.objects.get(pk=version.pk).estado_id == "recibida"

    _registrar_procesador(version, ProcesadorSintetico())
    call_command("procesar_versiones", stdout=salida)

    assert Version.objects.get(pk=version.pk).estado_id == "procesada"


def test_el_suscriptor_procesa_al_recibir_el_evento(version: Version) -> None:
    from veta.plataforma.aplicacion.eventos import suscriptores

    nombres = [nombre for nombre, _ in suscriptores.suscriptores("fuente.version_cargada")]
    assert "ingesta.procesar_version" in nombres

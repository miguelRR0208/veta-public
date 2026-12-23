"""Integración (PostGIS real), E6 sesión 4: el centro de datos en el panel (UI-11; decisiones del 6 nov).

- Estado de las fuentes: cola de errores con «Reintentar» y «Revisar ahora» (solo lo que se revisa solo).
- Cuarentena: corregir a mano (se vuelve a validar y entra a plata con su marca), descartar con motivo y
  reprocesar la versión.
- Ficha y linaje de una versión, y el enlace de vuelta desde un dato calculado.

Datos sintéticos; nada sale a la red (el revisor es un falso). Lo esperado se calcula de los datos de prueba.
"""

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction
from django.test import Client

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Fuente
from veta.ingesta.adaptadores.orm.plata import Carga, Cuarentena, MarcaCalidad
from veta.ingesta.adaptadores.orm.plata_tabular import DatoTabular
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion import linaje
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.aplicacion.revisar_conjuntos import nombre_tarea, revisores
from veta.ingesta.dominio.planificacion import Huella
from veta.ingesta.puertos.revision import ConfigConjunto, ResultadoRevisor
from veta.plataforma.aplicacion import tareas as servicio_tareas
from veta.plataforma.aplicacion.tareas import EstadoTarea

pytestmark = pytest.mark.django_db(transaction=True)
BitacoraOrm = apps.get_model("plataforma", "BitacoraOrm")

ESTADO = "/admin/ingesta/conjunto/estado/"
ESQUEMA: dict[str, Any] = {
    "procesador": "tabular",
    "clave": {"columna": "Clave", "nivel": "municipio", "prefijo": "32", "digitos": 3},
    "columnas": [{"nombre": "Monto", "variable": "monto", "min": 0}],
}


@pytest.fixture
def fuente(catalogos: None) -> Fuente:
    return Fuente.objects.create(
        clave="F-97", institucion="Fuente de prueba", nivel_id="estatal", licencia="Libre uso de prueba"
    )


def _conjunto(fuente: Fuente, nombre: str, mecanismo: str = "M-01", **campos: Any) -> Conjunto:
    datos: dict[str, Any] = {
        "nombre": nombre,
        "mecanismo_id": mecanismo,
        "punto_acceso": "https://datos.ejemplo.gob.mx/x.csv",
        "formato_id": "csv",
        "ritmo_id": "mensual",
        "nivel_territorial_id": "municipio",
        "permitido": True,
        "revision_activa": True,
    }
    datos.update(campos)
    return Conjunto.objects.create(fuente=fuente, **datos)


@dataclass
class RevisorFalso:
    llamadas: int = 0

    def revisar(self, conjunto: ConfigConjunto, secreto: str | None) -> ResultadoRevisor:
        self.llamadas += 1
        return ResultadoRevisor(Huella(etag='"x"'), codigo_http=304, criterio="etag")


@pytest.fixture
def revisor() -> Iterator[RevisorFalso]:
    falso = RevisorFalso()
    real = revisores.obtener("M-01")
    revisores.registrar("M-01", falso)
    yield falso
    if real is not None:
        revisores.registrar("M-01", real)
    else:
        revisores.quitar("M-01")


# ------------------------------------------------------------------------------ estado de las fuentes
def test_estado_cola_de_errores_reintentar_y_revisar_ahora(
    fuente: Fuente, revisor: RevisorFalso, cliente_verificado: Client
) -> None:
    fallido = _conjunto(fuente, "Conjunto que falla")
    manual = _conjunto(fuente, "Conjunto manual", mecanismo="M-08", revision_activa=False)
    servicio_tareas.guardar_tarea(
        EstadoTarea(
            nombre_tarea(fallido.pk),
            "mensual",
            resultado="fallo",
            intentos=4,
            error="tiempo agotado",
            referencia_tipo="bronce.conjunto",
            referencia_id=fallido.pk,
        )
    )
    pagina = cliente_verificado.get(ESTADO)
    assert pagina.status_code == 200
    contexto = pagina.context
    assert [f.id for f in contexto["cola"]] == [fallido.pk]
    assert {f.id: f.se_revisa_solo for f in contexto["filas"]} == {fallido.pk: True, manual.pk: False}
    assert cliente_verificado.get(f"{ESTADO}{fallido.pk}/reintentar/").status_code == 405

    assert cliente_verificado.post(f"{ESTADO}{fallido.pk}/reintentar/").status_code == 302
    tarea = servicio_tareas.leer_tarea(nombre_tarea(fallido.pk))
    assert tarea is not None and not tarea.en_cola_de_errores and tarea.intentos == 0
    assert BitacoraOrm.objects.filter(objeto_tipo="bronce.conjunto", objeto_id=fallido.pk).exists()

    # «Revisar ahora» no saca a la red lo que no se revisa solo.
    cliente_verificado.post(f"{ESTADO}{manual.pk}/revisar/")
    assert revisor.llamadas == 0
    # Lo que sí: se encola (en pruebas corre en el mismo proceso) y queda su revisión.
    cliente_verificado.post(f"{ESTADO}{fallido.pk}/revisar/")
    assert revisor.llamadas == 1
    assert fallido.revisiones.filter(resultado_id="sin_cambios").exists()


# ---------------------------------------------------------------------------------------- cuarentena
def _csv(filas: list[list[str]]) -> bytes:
    salida = io.StringIO()
    csv.writer(salida, lineterminator="\n").writerows(filas)
    return salida.getvalue().encode()


@pytest.fixture
def con_cuarentena(fuente: Fuente, tmp_path: Path, settings: Any) -> tuple[int, Conjunto]:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    c = _conjunto(
        fuente, "Tabular con cuarentena", mecanismo="M-08", revision_activa=False, esquema_esperado=ESQUEMA
    )
    archivo = tmp_path / "datos.csv"
    archivo.write_bytes(_csv([["Clave", "Monto"], ["10", "100"], ["9x", "5"], ["ab", "7"]]))
    ficha = {
        "fuente": fuente.clave,
        "conjunto": c.nombre,
        "version": "prueba",
        "licencia": fuente.licencia,
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-11-06",
    }
    resultado = registrar_version(
        archivo,
        ficha,
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(settings.VETA_BRONCE_DIR),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert resultado.version_id is not None
    assert procesar(resultado.version_id).estado == "parcial"
    return resultado.version_id, c


def _de_fila(version_id: int, clave: str) -> Cuarentena:
    return Cuarentena.objects.get(validacion__carga__version_id=version_id, registro_original__Clave=clave)


def test_cuarentena_corregir_a_mano_descartar_y_reprocesar(
    con_cuarentena: tuple[int, Conjunto], cliente_verificado: Client
) -> None:
    version_id, _ = con_cuarentena
    carga = Carga.objects.get(version_id=version_id, vigente=True)
    detenidas_antes = carga.filas_detenidas
    assert detenidas_antes == 2

    mala = _de_fila(version_id, "9x")
    url = f"/admin/ingesta/cuarentena/{mala.pk}/change/"
    assert cliente_verificado.get(url).status_code == 200
    # Una corrección que sigue sin pasar no cambia nada y muestra por qué.
    respuesta = cliente_verificado.post(url, {"accion": "corregir", "campo:Clave": "zz", "campo:Monto": "5"})
    assert respuesta.status_code == 200 and respuesta.context["incidencias"]
    mala.refresh_from_db()
    assert mala.estado_id == "pendiente"

    # Corregida: entra a la carga vigente con su marca y la carga cuadra.
    cliente_verificado.post(url, {"accion": "corregir", "campo:Clave": "17", "campo:Monto": "5"})
    mala.refresh_from_db()
    assert (mala.estado_id, mala.correccion) == ("corregido", {"Clave": "17"})
    dato = DatoTabular.objects.get(carga=carga, cvegeo="32017")
    assert MarcaCalidad.objects.filter(carga=carga, fila_id=dato.pk, tipo_id="corregido_a_mano").exists()
    carga.refresh_from_db()
    assert (carga.filas_detenidas, carga.estado_id) == (detenidas_antes - 1, "parcial")
    assert BitacoraOrm.objects.filter(objeto_tipo="plata.cuarentena", objeto_id=mala.pk).exists()

    # Descartar pide motivo.
    otra = _de_fila(version_id, "ab")
    url_otra = f"/admin/ingesta/cuarentena/{otra.pk}/change/"
    cliente_verificado.post(url_otra, {"accion": "descartar", "motivo": ""})
    otra.refresh_from_db()
    assert otra.estado_id == "pendiente"
    cliente_verificado.post(
        url_otra, {"accion": "descartar", "motivo": "Fila de totales, no es un municipio"}
    )
    otra.refresh_from_db()
    assert (otra.estado_id, otra.motivo) == ("descartado", "Fila de totales, no es un municipio")

    # Reprocesar sin cambios en reglas ni esquema no hace una carga nueva.
    cargas_antes = Carga.objects.filter(version_id=version_id).count()
    cliente_verificado.post(url_otra, {"accion": "reprocesar"})  # ya resuelta: no hace nada
    admin_lista = "/admin/ingesta/cuarentena/"
    cliente_verificado.post(admin_lista, {"action": "reprocesar_versiones", "_selected_action": [otra.pk]})
    assert Carga.objects.filter(version_id=version_id).count() == cargas_antes


# ------------------------------------------------------------------------------------ ficha y linaje
def test_ficha_de_la_version_y_linaje(
    con_cuarentena: tuple[int, Conjunto], cliente_verificado: Client
) -> None:
    version_id, _ = con_cuarentena
    linaje.registrar_linaje("oro.dato_citable", 9001, [version_id])
    assert linaje.versiones_de("oro.dato_citable", 9001) == [version_id]

    pagina = cliente_verificado.get(f"/admin/ingesta/version/{version_id}/change/")
    assert pagina.status_code == 200
    dependientes = dict(pagina.context["dependientes"])
    filas_plata = DatoTabular.objects.filter(version_id=version_id).count()
    assert ("plata.dato_tabular", filas_plata) in dependientes["Plata"]
    assert dependientes["Calculado (linaje)"] == [("oro.dato_citable", 1)]
    assert dict(pagina.context["ficha"])["conjunto"] == "Tabular con cuarentena"

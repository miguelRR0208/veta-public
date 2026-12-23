"""Integración (PostGIS real y disco temporal): un paquete de discurso entra por M-08, se lee seguro y
su carga queda registrada, todo con datos sintéticos (nada de personas, R9).

Cubre lo que ingesta ofrece a `entorno` en E2: el conjunto «Contrato de discurso 1.1» (fuente F-40), la
lectura del paquete con la lista de campos permitidos y el registro de una carga hecha por otro módulo.
"""

import csv
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.conf import settings
from django.db import transaction

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.ingesta.adaptadores.orm.plata import Carga, Cuarentena, Validacion
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos
from veta.ingesta.aplicacion.cargas_externas import (
    IncidenciaExterna,
    carga_existente,
    registrar_carga_externa,
)
from veta.ingesta.aplicacion.paquetes import PaqueteInvalido, leer_paquete
from veta.ingesta.aplicacion.registrar_version import registrar_version

AvisoOrm = apps.get_model("plataforma", "AvisoOrm")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")

pytestmark = pytest.mark.django_db(transaction=True)

DOCUMENTOS = "doc_id,tipo,medio,formato,fecha,titulo\nd-1,prensa,Medio A,nota,2026-10-01,Un titular\n"
ACTORES = "actor,nombre,rol,partido,patrones,tipo\nactor_a,Actor A,rival,,actor a,contendiente\n"


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Conjunto:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _paquete(ruta: Path, miembros: dict[str, str]) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in miembros.items():
            z.writestr(nombre, contenido)
    ruta.write_bytes(buffer.getvalue())
    return ruta


def _registrar(
    origen: Path, conjunto: Conjunto, tmp_path: Path, obtenido_por: str = "sistema", **ficha: str
) -> Any:
    datos = {
        "fuente": "F-40",
        "conjunto": conjunto.nombre,
        "version": "prueba",
        "licencia": conjunto.fuente.licencia,
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-11-04",
        **ficha,
    }
    return registrar_version(
        origen,
        datos,
        obtenido_por=obtenido_por,
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(tmp_path / "bronce"),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )


def _miembros(**extra: str) -> dict[str, str]:
    return {
        "tablas/documentos.csv": DOCUMENTOS,
        "catalogos/actores.csv": ACTORES,
        "textos/d-1.txt": "[titular] Un titular\n[§1] Un párrafo.\n",
        "manifiesto.json": '{"contrato": "1.1"}\n',
        **extra,
    }


# --- la semilla


def test_las_semillas_dejan_la_fuente_propia_y_su_conjunto(conjunto: Conjunto) -> None:
    assert conjunto.fuente.nivel_id == "propio"
    assert (conjunto.mecanismo_id, conjunto.formato_id, conjunto.permitido) == ("M-08", "zip", True)
    assert "nombre" in (conjunto.campos_permitidos or [])
    # E10: F-40 tiene también los conjuntos de las corridas propias de VETA (recolección, videos, archivos y
    # registros legislativos); los nombres esperados salen de la semilla.
    semilla = Path(settings.BASE_DIR) / "catalogos" / "conjuntos.csv"
    with semilla.open(encoding="utf-8-sig", newline="") as archivo:
        esperados = {f["nombre"] for f in csv.DictReader(archivo) if f["fuente"] == "F-40"}
    nombres = list(Conjunto.objects.filter(fuente__clave="F-40").values_list("nombre", flat=True))
    assert conjunto.nombre in esperados and len(esperados) > 1
    assert sorted(nombres) == sorted(esperados)


# --- entrada por M-08


def test_un_paquete_con_catalogos_y_nombres_de_actores_entra(conjunto: Conjunto, tmp_path: Path) -> None:
    r = _registrar(_paquete(tmp_path / "p.zip", _miembros()), conjunto, tmp_path)
    assert r.estado == "registrada", r.incidencias
    version = Version.objects.get(pk=r.version_id)
    assert (version.conjunto_id, version.estado_id) == (conjunto.pk, "recibida")
    assert OutboxOrm.objects.filter(
        evento="fuente.version_cargada", clave_idempotencia=f"version:{version.sha256}"
    ).exists()


def test_un_paquete_con_una_columna_de_curp_se_rechaza_y_no_se_guarda(
    conjunto: Conjunto, tmp_path: Path
) -> None:
    malo = _miembros(**{"tablas/documentos.csv": "doc_id,curp\nd-1,XXXX\n"})
    r = _registrar(_paquete(tmp_path / "p.zip", malo), conjunto, tmp_path)
    assert r.estado == "rechazada"
    assert Version.objects.count() == 0
    assert not (tmp_path / "bronce").exists() or not any((tmp_path / "bronce").rglob("*.zip"))


def test_el_mismo_paquete_dos_veces_es_la_misma_version(conjunto: Conjunto, tmp_path: Path) -> None:
    origen = _paquete(tmp_path / "p.zip", _miembros())
    primera = _registrar(origen, conjunto, tmp_path)
    segunda = _registrar(origen, conjunto, tmp_path)
    assert (segunda.estado, segunda.version_id) == ("existente", primera.version_id)


# --- lectura por otro módulo


def test_leer_el_paquete_entrega_tablas_textos_y_huellas(conjunto: Conjunto, tmp_path: Path) -> None:
    r = _registrar(_paquete(tmp_path / "p.zip", _miembros()), conjunto, tmp_path)
    p = leer_paquete(r.version_id)
    assert p.tablas["tablas/documentos.csv"][0]["doc_id"] == "d-1"
    assert p.tablas["catalogos/actores.csv"][0]["nombre"] == "Actor A"
    assert p.textos["textos/d-1.txt"].startswith("[titular] Un titular")
    assert set(p.huellas) == set(_miembros())


def test_una_columna_fuera_de_la_lista_entra_pero_nunca_se_lee(conjunto: Conjunto, tmp_path: Path) -> None:
    extra = _miembros(
        **{
            "tablas/documentos.csv": DOCUMENTOS.replace("doc_id,", "doc_id,telefono,").replace(
                "d-1,", "d-1,5512345678,"
            )
        }
    )
    r = _registrar(_paquete(tmp_path / "p.zip", extra), conjunto, tmp_path)
    assert r.estado == "registrada"
    p = leer_paquete(r.version_id)
    assert "telefono" not in p.tablas["tablas/documentos.csv"][0]
    assert p.columnas_descartadas["tablas/documentos.csv"] == ("telefono",)
    assert "5512345678" not in str(p.tablas)


def test_leer_una_version_inexistente_o_sin_archivo(conjunto: Conjunto, tmp_path: Path) -> None:
    with pytest.raises(PaqueteInvalido, match="No existe"):
        leer_paquete(999_999)
    r = _registrar(_paquete(tmp_path / "p.zip", _miembros()), conjunto, tmp_path)
    for archivo in (tmp_path / "bronce").rglob("*"):
        if archivo.is_file():
            archivo.unlink()
    with pytest.raises(PaqueteInvalido, match="no está"):
        leer_paquete(r.version_id)


# --- registro de la carga que hace otro módulo


def _version(conjunto: Conjunto, tmp_path: Path) -> int:
    return int(_registrar(_paquete(tmp_path / "p.zip", _miembros()), conjunto, tmp_path).version_id)


def test_una_carga_completa_deja_la_version_procesada(conjunto: Conjunto, tmp_path: Path) -> None:
    v = _version(conjunto, tmp_path)
    r = registrar_carga_externa(v, "discurso-prueba", filas_leidas=5, filas_cargadas=5, incidencias=[])
    assert (r.estado, r.filas_cargadas) == ("completa", 5)
    assert Version.objects.get(pk=v).estado_id == "procesada"
    assert Carga.objects.get(version_id=v).regla_version == "discurso-prueba"


def test_un_registro_detenido_queda_en_cuarentena_con_su_motivo(conjunto: Conjunto, tmp_path: Path) -> None:
    v = _version(conjunto, tmp_path)
    ataque = IncidenciaExterna(
        "valor_ilegible",
        "ataque sin blanco",
        miembro="tablas/afirmaciones.csv",
        fila=7,
        columna="blanco",
        registro={"afirmacion_id": "x-001", "tipo": "ataque"},
    )
    r = registrar_carga_externa(v, "discurso-prueba", filas_leidas=10, filas_cargadas=9, incidencias=[ataque])
    assert (r.estado, r.filas_detenidas) == ("parcial", 1)
    validacion = Validacion.objects.get(carga_id=r.id)
    assert (validacion.regla_id, validacion.accion_id, validacion.fila_origen) == (
        "valor_ilegible",
        "detener",
        7,
    )
    cuarentena = Cuarentena.objects.get(validacion=validacion)
    assert cuarentena.estado_id == "pendiente"
    assert cuarentena.registro_original["registro"] == {"afirmacion_id": "x-001", "tipo": "ataque"}
    assert Version.objects.get(pk=v).estado_id == "procesada"


def test_una_regla_que_detiene_el_archivo_deja_la_version_en_cuarentena_y_avisa(
    conjunto: Conjunto, tmp_path: Path
) -> None:
    v = _version(conjunto, tmp_path)
    falta = IncidenciaExterna(
        "columna_faltante", "falta «doc_id»", alcance="archivo", miembro="tablas/documentos.csv"
    )
    r = registrar_carga_externa(v, "discurso-prueba", filas_leidas=0, filas_cargadas=0, incidencias=[falta])
    assert r.estado == "detenida"
    assert Version.objects.get(pk=v).estado_id == "cuarentena"
    aviso = AvisoOrm.objects.get(tipo_id="carga_detenida")
    assert aviso.referencia_id == v


def test_repetir_la_carga_con_las_mismas_reglas_no_duplica_nada(conjunto: Conjunto, tmp_path: Path) -> None:
    v = _version(conjunto, tmp_path)
    mala = IncidenciaExterna("valor_ilegible", "x", miembro="t.csv", fila=2, registro={})
    primera = registrar_carga_externa(
        v, "discurso-prueba", filas_leidas=3, filas_cargadas=2, incidencias=[mala]
    )
    segunda = registrar_carga_externa(
        v, "discurso-prueba", filas_leidas=3, filas_cargadas=2, incidencias=[mala]
    )
    assert segunda == primera
    assert carga_existente(v, "discurso-prueba") == primera
    assert carga_existente(v, "otras-reglas") is None
    assert (Carga.objects.count(), Validacion.objects.count(), Cuarentena.objects.count()) == (1, 1, 1)
    # con reglas nuevas, en cambio, es otra corrida
    otra = registrar_carga_externa(v, "discurso-prueba-2", filas_leidas=3, filas_cargadas=3, incidencias=[])
    assert otra.id != primera.id and Carga.objects.count() == 2


# --- la versión más reciente ya procesada de un conjunto


def test_la_ultima_version_procesada_ignora_las_que_aun_no_se_cargan(
    conjunto: Conjunto, tmp_path: Path
) -> None:
    from veta.ingesta.aplicacion.paquetes import ultima_version_procesada

    assert ultima_version_procesada("F-40", conjunto.nombre) is None

    primera = int(_registrar(_paquete(tmp_path / "a.zip", _miembros()), conjunto, tmp_path).version_id)
    segunda_miembros = _miembros(**{"manifiesto.json": '{"contrato": "1.1", "n": 2}\n'})
    segunda = int(_registrar(_paquete(tmp_path / "b.zip", segunda_miembros), conjunto, tmp_path).version_id)
    assert ultima_version_procesada("F-40", conjunto.nombre) is None  # ambas siguen «recibidas»

    registrar_carga_externa(primera, "reglas-a", filas_leidas=1, filas_cargadas=1, incidencias=[])
    assert ultima_version_procesada("F-40", conjunto.nombre) == primera

    registrar_carga_externa(segunda, "reglas-a", filas_leidas=1, filas_cargadas=1, incidencias=[])
    assert ultima_version_procesada("F-40", conjunto.nombre) == segunda
    assert ultima_version_procesada("F-40", "Otro conjunto") is None


# --- quién trajo la versión


def test_la_version_dice_que_usuario_la_trajo_si_fue_una_persona(conjunto: Conjunto, tmp_path: Path) -> None:
    from veta.ingesta.aplicacion.paquetes import usuario_que_registro

    de_persona = _registrar(_paquete(tmp_path / "a.zip", _miembros()), conjunto, tmp_path, "usuario:7")
    otro = _miembros(**{"manifiesto.json": '{"n": 2}\n'})
    de_sistema = _registrar(_paquete(tmp_path / "b.zip", otro), conjunto, tmp_path)
    assert usuario_que_registro(int(de_persona.version_id)) == 7
    assert usuario_que_registro(int(de_sistema.version_id)) is None
    assert usuario_que_registro(999_999) is None

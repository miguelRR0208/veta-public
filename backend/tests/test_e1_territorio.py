"""Transversal (E1): de la carpeta de entrada al catálogo territorial en oro, con paquetes sintéticos que
copian la estructura del Marco Geoestadístico 2025 y del ITER 2020. Recorre ingesta (bronce y plata) y
territorial (oro) por sus eventos, como en producción, despachando el outbox.

Criterio de E1: los conteos se comprueban contra el archivo, no contra una cifra escrita de antemano.
"""

from pathlib import Path
from typing import Any

import pytest
from django.db import transaction

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.iter2020 import CONJUNTO_ITER2020
from veta.ingesta.adaptadores.conjuntos.mg2025 import CONJUNTO_MG2025
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.tests.integracion.test_iter2020 import FILAS, paquete_iter
from veta.ingesta.tests.integracion.test_mg2025 import MUNICIPIOS, paquete_sintetico
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.territorial.adaptadores.orm.territorio import Localidad, Municipio

pytestmark = pytest.mark.django_db(transaction=True)


def _registrar(archivo: Path, conjunto: tuple[str, str], version: str, bronce: Path) -> None:
    fuente, nombre = conjunto
    resultado = registrar_version(
        archivo,
        {
            "fuente": fuente,
            "conjunto": nombre,
            "version": version,
            "licencia": "Términos de libre uso de la información del INEGI",
            "mecanismo": "M-08",
            "fecha_obtencion": "2026-10-31",
            "fecha_corte": "2025-07-31",
        },
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(bronce),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert resultado.version_id is not None, resultado.incidencias


def _despachar(vueltas: int = 3) -> None:
    # Versión cargada → plata validada → territorio actualizado.
    for _ in range(vueltas):
        despachar_outbox()


@pytest.fixture
def entorno(catalogos: None, tmp_path: Path, settings: Any) -> Path:
    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    return tmp_path


def test_de_la_entrada_al_catalogo_territorial(entorno: Path) -> None:
    _registrar(paquete_sintetico(entorno / "794551163061_s.zip"), CONJUNTO_MG2025, "2025", entorno / "bronce")
    _despachar()

    esperados = sorted(g for g, e, _, _ in MUNICIPIOS if e == "32")
    assert sorted(Municipio.objects.values_list("territorio__cvegeo", flat=True)) == esperados
    padres = {m.territorio.padre_id for m in Municipio.objects.select_related("territorio")}
    assert padres == {Municipio.objects.first().entidad.territorio_id}  # type: ignore[union-attr]


def test_el_marco_y_luego_el_iter_dejan_las_localidades_en_oro(entorno: Path) -> None:
    _registrar(paquete_sintetico(entorno / "794551163061_s.zip"), CONJUNTO_MG2025, "2025", entorno / "bronce")
    _despachar()
    _registrar(
        paquete_iter(entorno / "iter_32_cpv2020_csv.zip"), CONJUNTO_ITER2020, "2020", entorno / "bronce"
    )
    _despachar()

    esperadas = sorted(f[0] + f[2] + f[4] for f in FILAS if f[4] not in {"0000", "9998", "9999"})
    claves = sorted(Localidad.objects.values_list("territorio__cvegeo", flat=True))
    assert claves == esperadas
    assert {loc.municipio_id for loc in Localidad.objects.all()} == {
        Municipio.objects.get(territorio__cvegeo="32001").pk
    }

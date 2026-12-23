"""Transversal (E1): Marco Geoestadístico y Encuesta Intercensal sintéticos, de la entrada a
`oro.indicador_valor`, por eventos. Criterio de E1: tres valores tomados al azar coinciden con el CSV
original guardado en bronce, y ningún valor con CV de 30% o más se oculta.
"""

import csv
import io
import random
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.db import transaction

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.eic2025 import CONJUNTO_EIC2025
from veta.ingesta.adaptadores.conjuntos.mg2025 import CONJUNTO_MG2025
from veta.ingesta.adaptadores.orm.bronce import Version
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.tests.integracion.test_eic2025 import ESTIMADORES, ID, paquete_eic
from veta.ingesta.tests.integracion.test_mg2025 import MUNICIPIOS, paquete_sintetico
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.territorial.adaptadores.orm.semillas_indicadores import leer
from veta.territorial.adaptadores.orm.valores import IndicadorValor

pytestmark = pytest.mark.django_db(transaction=True)


def _filas_eic(variables: list[str]) -> list[list[str]]:
    """Todos los territorios del Marco sintético, con cifras distintas por territorio y variable; el
    Municipio Dos con CV alto en la primera variable."""
    territorios = [("320000000", "000", "Total de la entidad")] + [
        (f"{g}0000", m, n) for g, e, m, n in MUNICIPIOS if e == "32"
    ]
    filas = []
    for t, (cvegeo, mun, nombre) in enumerate(territorios):
        for est in ESTIMADORES:
            cifras = []
            for v in range(len(variables)):
                base = Decimal(t * 7 + v % 50) + Decimal("0.5")
                cifra = {
                    "Valor": base,
                    "Error estándar": Decimal("0.1"),
                    "Límite inferior de confianza": base - 1,
                    "Límite superior de confianza": base + 1,
                    "Coeficiente de variación": Decimal(45) if (t == 2 and v == 0) else Decimal("2.5"),
                }[est]
                cifras.append(str(cifra))
            filas.append([cvegeo, "32", "Entidad", mun, nombre, "0000", nombre, est, *cifras])
    return filas


def _registrar(archivo: Path, conjunto: tuple[str, str], ficha: dict[str, str], bronce: Path) -> int:
    fuente, nombre = conjunto
    r = registrar_version(
        archivo,
        {"fuente": fuente, "conjunto": nombre, "licencia": "Libre uso INEGI", "mecanismo": "M-08", **ficha},
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(bronce),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert r.version_id is not None, r.incidencias
    for _ in range(3):
        despachar_outbox()
    return r.version_id


def test_de_la_entrada_al_registro_canonico(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    call_command("cargar_indicadores", stdout=io.StringIO())
    # Solo la EIC produce valores en este flujo (Marco + EIC sintéticos): `consolidar_valores_eic`
    # solo consolida los indicadores de ese conjunto. Los otros 23 indicadores del catálogo salen
    # de conjuntos que aquí no se cargan (Banxico, DENUE, SESNSP, ...) y no tienen variable en el
    # archivo, así que no consolidan nada.
    indicadores_eic = [i for i in leer("indicadores") if (i["fuente"], i["conjunto"]) == CONJUNTO_EIC2025]
    variables = sorted({i["variables_origen"] for i in indicadores_eic})

    _registrar(
        paquete_sintetico(tmp_path / "mg.zip"),
        CONJUNTO_MG2025,
        {"version": "2025", "fecha_obtencion": "2026-10-31", "fecha_corte": "2025-07-31"},
        tmp_path / "bronce",
    )
    version_eic = _registrar(
        paquete_eic(tmp_path / "eic.zip", filas=_filas_eic(variables), encabezado=[*ID, *variables]),
        CONJUNTO_EIC2025,
        {"version": "2025", "fecha_obtencion": "2026-10-30", "fecha_corte": "2025-10-15"},
        tmp_path / "bronce",
    )

    territorios = 1 + sum(1 for _, e, _, _ in MUNICIPIOS if e == "32")
    assert IndicadorValor.objects.count() == len(indicadores_eic) * territorios

    # Tres valores al azar contra el CSV original guardado en bronce.
    version = Version.objects.get(pk=version_eic)
    with zipfile.ZipFile(tmp_path / "bronce" / version.ruta) as z:
        original = list(
            csv.DictReader(
                io.StringIO(z.read("conjunto_de_datos/conjunto_datos_eic2025_105.csv").decode("cp1252"))
            )
        )
    azar = random.Random(20251015)  # noqa: S311  muestra reproducible de prueba, no criptografía
    for valor in azar.sample(list(IndicadorValor.objects.select_related("indicador", "territorio")), 3):
        variable = (valor.indicador.variables_origen or [""])[0]
        cvegeo = valor.territorio.cvegeo
        renglon = next(
            f
            for f in original
            if f["CVE_ENT"] + (f["CVE_MUN"] if f["CVE_MUN"] != "000" else "") == cvegeo
            and f["ESTIMADOR"] == "Valor"
        )
        assert valor.valor == Decimal(renglon[variable]), (cvegeo, variable)

    # El valor con CV alto está, con su marca.
    impreciso = IndicadorValor.objects.get(
        territorio__cvegeo="32002", indicador__variables_origen=[variables[0]]
    )
    assert impreciso.valor is not None
    assert "precision_baja" in (impreciso.marcas or [])

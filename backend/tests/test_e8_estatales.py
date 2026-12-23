"""E8, sesión 3: el PIBE y el IMSS llegan de bronce a oro como datos solo estatales (ingesta y
territorial). Archivos sintéticos con la forma de los reales.
"""

import csv
import io
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from django.core.management import call_command
from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.estatales import CONJUNTO_IMSS, CONJUNTO_PIBE
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Fuente
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.adaptadores.tareas.consolidacion import al_validar_plata

pytestmark = pytest.mark.django_db(transaction=True)

TOTAL = "Millones de pesos|B.1bV---Valor agregado bruto|Actividad económica total  <C1>"
MINERIA = "Millones de pesos|B.1bV---Valor agregado bruto|Actividad económica total  |Actividades secundarias|21---Minería<C1>"  # noqa: E501
VAB = {
    2022: (Decimal("265227.846"), Decimal("29547.411")),
    2023: (Decimal("279105.103"), Decimal("35999.147")),
}


@pytest.fixture
def base(catalogos: None, settings: Any, tmp_path: Path) -> Path:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    return tmp_path


def _cargar(archivo: Path, conjunto: tuple[str, str], corte: str, bronce: Path) -> int:
    ficha = {
        "fuente": conjunto[0],
        "conjunto": conjunto[1],
        "version": "1",
        "licencia": "Términos de la fuente",
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-11-10",
        "fecha_corte": corte,
    }
    r = registrar_version(
        archivo, ficha, obtenido_por="sistema", repo=RepositorioBronceOrm(), almacen=AlmacenEnDisco(bronce),
        lector=LectorEncabezadosArchivo(), transaccion=transaction.atomic,
    )  # fmt: skip
    assert r.version_id is not None
    assert procesar(r.version_id).estado == "completa"
    carga = {"version_id": r.version_id, "estado": "completa"}
    al_validar_plata(EventoDominio("plata.conjunto_validado", carga, f"prueba:{r.version_id}"))
    return r.version_id


def _zip_pibe(ruta: Path) -> Path:
    texto = io.StringIO()
    w = csv.writer(texto, lineterminator="\n")
    w.writerow(["Descriptores", "2022<R>", "2023<P>"])
    w.writerow([TOTAL, *(str(VAB[a][0]) for a in VAB)])
    w.writerow([MINERIA, *(str(VAB[a][1]) for a in VAB)])
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("conjunto_de_datos/conjunto_de_datos_pibe_entidad_zac2023_p.csv", texto.getvalue())
        z.writestr("metadatos/metadatos_pibe2023_p.txt", "Prueba")
    return ruta


def test_pibe_llega_a_oro_por_anio_completo_y_se_coteja(base: Path, settings: Any) -> None:
    _cargar(_zip_pibe(base / "pibe.zip"), CONJUNTO_PIBE, "2023-12-31", Path(settings.VETA_BRONCE_DIR))
    valores = {
        (v.periodo_inicio, v.periodo_fin, v.periodo_etiqueta): v.valor
        for v in IndicadorValor.objects.filter(indicador__clave="I-020", territorio__cvegeo="32")
    }
    esperado = {
        (date(a, 1, 1), date(a, 12, 31), str(a)): (m / t * 100).quantize(Decimal("0.000001"))
        for a, (t, m) in VAB.items()
    }
    assert valores == esperado
    # E13, sesión 4: el año que el INEGI publica con «<P>» lleva la marca `preliminar`; el revisado no.
    marcas = {
        v.periodo_etiqueta: tuple(v.marcas or ())
        for v in IndicadorValor.objects.filter(indicador__clave="I-020", territorio__cvegeo="32")
    }
    assert marcas == {"2022": ("censo_completo",), "2023": ("preliminar", "censo_completo")}


def test_imss_llega_a_oro_al_cierre_del_anio(base: Path, settings: Any) -> None:
    libro = openpyxl.Workbook()
    hoja = libro.active
    assert hoja is not None
    hoja.title = "I.1"
    for fila in [
        ("Cuadro No. I.1",),
        ("OOAD", "2024", None, None, None, None, "2025", None, None, None, None),
        ("Zacatecas", 180000, 150000, 29000, 1000, None, 191155, 159830, 28129, 960, None),
        ("   Fresnillo", 1, 1, 0, 0, None, 1, 1, 0, 0, None),
    ]:
        hoja.append(fila)
    control = libro.create_sheet("I.2")
    control.append(("OOAD", "2024", "2025"))
    control.append(("     Zacatecas", 180000, 191155))
    ruta = base / "imss.xlsx"
    libro.save(ruta)
    # La licencia del IMSS (F-03) sigue por verificar: el catálogo trae el conjunto sin permiso. Aquí se
    # habilita solo para la prueba; en la base real lo habilita el operador al verificar la licencia.
    Fuente.objects.filter(clave="F-03").update(licencia="Términos de uso del IMSS (prueba)")
    Conjunto.objects.filter(fuente__clave="F-03", nombre=CONJUNTO_IMSS[1]).update(permitido=True)
    _cargar(ruta, CONJUNTO_IMSS, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    valores = {
        (v.periodo_inicio, v.periodo_fin): v.valor
        for v in IndicadorValor.objects.filter(indicador__clave="I-099", territorio__cvegeo="32")
    }
    assert valores == {
        (date(2024, 12, 31), date(2024, 12, 31)): Decimal(180000),
        (date(2025, 12, 31), date(2025, 12, 31)): Decimal(191155),
    }

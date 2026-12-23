"""E13, sesión 4: la población urbana y rural del Censo 2020 llega del ITER a oro y a la tarjeta «urbana» de
«Mi estado». Paquete sintético con la forma del original; nombres y cifras inventados.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.management import call_command
from django.test import Client

from tests.test_e13_estado_fuentes import _registrar
from veta.compartido.eventos import EventoDominio
from veta.ingesta.adaptadores.conjuntos.iter2020 import CONJUNTO_ITER2020
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.tests.integracion.test_iter2020 import FILAS, paquete_iter
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.adaptadores.orm.territorio import Entidad, Localidad, Municipio, Territorio
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.adaptadores.tareas.consolidacion import al_validar_plata

pytestmark = pytest.mark.django_db(transaction=True)

# La entidad y un municipio: una localidad urbana (3,000), una reservada y el agregado de dos viviendas.
ITER_URBANA = [
    ["32", "Entidad", "000", "Total", "0000", "Total de la Entidad", "", "", "", "3300"],
    ["32", "Entidad", "001", "Municipio Uno", "0000", "Total del Municipio", "", "", "", "3300"],
    [*FILAS[3][:9], "3000"],
    *FILAS[4:],
]


@pytest.fixture
def base(catalogos: None, settings: Any, tmp_path: Path) -> Path:
    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    return tmp_path


def _municipio_uno(version_id: int) -> None:
    """El catálogo territorial de la prueba: solo el municipio 001 (en la base real lo pone el Marco)."""
    territorio = Territorio.objects.create(
        nivel_id="municipio", cvegeo="32001", nombre="Municipio Uno", nombre_normalizado="municipio uno",
        padre=Territorio.objects.get(cvegeo="32"),
    )  # fmt: skip
    cuadro = Polygon(((0, 0), (0, 1000), (1000, 1000), (1000, 0), (0, 0)), srid=6372)
    Municipio.objects.create(
        territorio=territorio, entidad=Entidad.objects.get(cve_ent="32"), cve_mun="001", area_km2="1",
        geom=MultiPolygon(cuadro, srid=6372), version_id=version_id,
    )  # fmt: skip


def _cargar_iter(base: Path, corte: str = "2020-03-15") -> int:
    registro = _registrar(
        paquete_iter(base / "iter_32_cpv2020_csv.zip", ITER_URBANA), CONJUNTO_ITER2020, corte, base / "bronce"
    )
    assert registro.version_id is not None, [i.detalle for i in registro.incidencias]
    _municipio_uno(registro.version_id)
    assert procesar(registro.version_id).estado == "completa"
    carga = {"version_id": registro.version_id, "estado": "completa"}
    al_validar_plata(EventoDominio("plata.conjunto_validado", carga, f"prueba:{registro.version_id}"))
    return registro.version_id


def test_el_iter_lleva_la_poblacion_urbana_y_rural_a_oro_con_el_dia_del_censo(base: Path) -> None:
    _cargar_iter(base)

    valores = {
        (v.territorio.cvegeo, v.indicador.clave): v
        for v in IndicadorValor.objects.select_related("territorio", "indicador").filter(
            indicador__clave__startswith="I-158."
        )
    }
    assert len(valores) == 8  # cuatro variables, de la entidad y del municipio
    assert valores[("32", "I-158.PCT_URBANA")].valor == Decimal("90.91")
    assert valores[("32", "I-158.PCT_RURAL")].valor == Decimal("9.09")
    assert valores[("32001", "I-158.POB_RURAL")].valor == Decimal(300)
    punto = valores[("32", "I-158.PCT_URBANA")]
    assert (punto.periodo_inicio, punto.periodo_fin, punto.periodo_etiqueta) == (
        date(2020, 3, 15),
        date(2020, 3, 15),
        "2020",
    )
    # Las localidades siguen llegando a oro como antes.
    assert sorted(Localidad.objects.values_list("territorio__cvegeo", flat=True)) == [
        "320010001",
        "320010002",
    ]


def test_la_tarjeta_urbana_trae_sus_dos_porcentajes(base: Path, cliente_verificado: Client) -> None:
    _cargar_iter(base)
    refrescar_lectura()
    cargar_estado()

    respuesta = cliente_verificado.get("/api/estado/secciones/poblacion")
    assert respuesta.status_code == 200, respuesta.content[:300]
    urbana = {t["clave"]: t for t in respuesta.json()["tarjetas"]}["urbana"]
    assert urbana["motivo_sin_dato"] is None and urbana["fuentes"] == ["INEGI"]
    assert urbana["categorias"] == ["Urbana", "Rural"]
    (variante,) = urbana["variantes"]
    assert variante["periodo"] == "2020"
    assert [Decimal(d) for d in variante["series"][0]["datos"]] == [Decimal("90.91"), Decimal("9.09")]

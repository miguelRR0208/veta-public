"""Integración (PostGIS real): siembra de ámbitos, temas, indicadores y metodologías (IC-14)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from veta.territorial.adaptadores.orm.indicadores import Ambito, Indicador, Metodologia, Tema
from veta.territorial.adaptadores.orm.semillas_indicadores import cargar_indicadores, leer

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def sembrado(catalogos: None) -> None:
    call_command("cargar_fuentes", stdout=StringIO())
    cargar_indicadores()


def test_la_siembra_carga_lo_que_traen_los_csv_y_es_idempotente(sembrado: None) -> None:
    assert Ambito.objects.count() == len(leer("ambitos"))
    assert Tema.objects.count() == len(leer("temas"))
    assert Indicador.objects.count() == len(leer("indicadores"))
    assert Metodologia.objects.count() == len(leer("metodologias"))

    segunda = cargar_indicadores()

    assert (segunda.creados, segunda.actualizados) == (0, 0)


def test_cada_indicador_queda_ligado_a_su_tema_y_su_conjunto(sembrado: None) -> None:
    fila = next(i for i in leer("indicadores") if i["clave"].startswith("I-090"))
    indicador = Indicador.objects.select_related("tema__ambito").get(clave=fila["clave"])
    assert (indicador.tema.clave, indicador.tema.ambito.clave) == (fila["tema"], fila["ambito"])
    assert indicador.conjunto_id is not None
    assert indicador.variables_origen == fila["variables_origen"].split(";")
    assert indicador.metodologias.get().version == "EIC-2025"


def test_la_siembra_actualiza_lo_que_cambio(sembrado: None) -> None:
    clave = leer("indicadores")[0]["clave"]
    Indicador.objects.filter(clave=clave).update(nombre="Otro nombre")
    assert cargar_indicadores().actualizados == 1
    assert Indicador.objects.get(clave=clave).nombre == leer("indicadores")[0]["nombre"]


def test_la_base_exige_denominador_a_los_porcentajes(sembrado: None) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Indicador.objects.filter(unidad_id="porcentaje").update(denominador=None)


def test_el_comando_informa(catalogos: None) -> None:
    call_command("cargar_fuentes", stdout=StringIO())
    salida = StringIO()
    call_command("cargar_indicadores", stdout=salida)
    assert "indicadores" in salida.getvalue()

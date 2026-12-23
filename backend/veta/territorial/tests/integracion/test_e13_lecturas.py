"""Integración (PostGIS real), E13 sesión 6: oraciones de lectura de «Mi estado».

Una oración sale de los datos de oro con su plantilla, queda por revisar y no viaja en la API hasta que el
operador la revisa; con datos nuevos la anterior deja de ser vigente y la nueva espera revisión. Una redacción
propia con un número que no está en los datos se rechaza (R11). Cifras sintéticas.
"""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from django.test import Client

from veta.territorial.adaptadores.orm.consultas_estado import LectorEstadoOrm
from veta.territorial.adaptadores.orm.estado import EstadoLectura, EstadoTarjeta
from veta.territorial.adaptadores.orm.indicadores import Indicador, Metodologia
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.repositorio_lecturas_estado import RepositorioLecturasOrm
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.adaptadores.orm.territorio import Territorio
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.aplicacion.lecturas_estado import (
    LecturaInvalida,
    actualizar_lecturas,
    revisar_lectura,
)
from veta.territorial.tests.integracion.datos_sinteticos import sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)

URBANA = "Lo más alto en 2020: urbana, 63.3 %; en segundo lugar, rural, 36.7 %."


def _valor(clave: str, cifra: str, version: int, anio: int = 2020) -> None:
    indicador = Indicador.objects.get(clave=clave)
    IndicadorValor.objects.update_or_create(
        indicador=indicador,
        territorio=Territorio.objects.get(cvegeo="32"),
        periodo_inicio=date(anio, 3, 15),
        periodo_fin=date(anio, 3, 15),
        metodologia=Metodologia.objects.get(indicador=indicador),
        defaults={
            "periodo_etiqueta": str(anio),
            "valor": Decimal(cifra),
            "origen_id": "publicado",
            "version_id": version,
        },
    )


def _actualizar() -> int:
    with transaction.atomic():
        return actualizar_lecturas(lector=LectorEstadoOrm(), repo=RepositorioLecturasOrm())


def _revisar(lectura_id: int, texto: str | None = None) -> str:
    with transaction.atomic():
        return revisar_lectura(lectura_id, texto=texto, repo=RepositorioLecturasOrm(), usuario_id=None)


def _resumen(cliente: Client, tema: str) -> Any:
    indice = cliente.get("/api/estado/indice").json()
    return next(t for t in indice["temas"] if t["clave"] == tema)["resumen"]


@pytest.fixture
def api(catalogos: None, cliente_verificado: Client) -> tuple[Client, int]:
    version = sembrar_lectura()
    _valor("I-158.PCT_URBANA", "63.26", version)
    _valor("I-158.PCT_RURAL", "36.74", version)
    refrescar_lectura()
    cargar_estado()
    return cliente_verificado, version


def test_la_oracion_sale_de_los_datos_y_no_viaja_sin_revisar(api: tuple[Client, int]) -> None:
    cliente, _ = api
    assert _actualizar() == 1
    (lectura,) = EstadoLectura.objects.all()
    assert (lectura.tema.clave if lectura.tema else None, lectura.periodo, lectura.texto) == (
        "poblacion",
        "2020",
        URBANA,
    )
    assert lectura.revisada_en is None and lectura.vigente
    assert _resumen(cliente, "poblacion") is None
    # Volver a calcular con los mismos datos no propone nada.
    assert _actualizar() == 0


def test_revisada_viaja_en_el_indice_y_admite_otra_redaccion_sin_numeros_nuevos(
    api: tuple[Client, int],
) -> None:
    cliente, _ = api
    _actualizar()
    lectura = EstadoLectura.objects.get()
    with pytest.raises(LecturaInvalida, match="números que no están en sus datos"):
        _revisar(lectura.pk, "La población urbana es 70 % en 2020.")
    propia = "En 2020, 63.3 % vive en localidades urbanas y 36.7 % en rurales."
    assert _revisar(lectura.pk, propia) == propia
    assert _resumen(cliente, "poblacion") == {
        "periodo": "2020",
        "texto": propia,
        "cifra": None,
        "cifra_texto": None,
        "etiqueta": None,
    }
    # Con los mismos datos la redacción del operador se queda.
    assert _actualizar() == 0
    assert EstadoLectura.objects.get().texto == propia


def test_con_datos_nuevos_la_anterior_se_retira_y_la_nueva_espera_revision(api: tuple[Client, int]) -> None:
    cliente, version = api
    _actualizar()
    anterior = EstadoLectura.objects.get()
    _revisar(anterior.pk)
    _valor("I-158.PCT_URBANA", "64.10", version)
    refrescar_lectura()
    assert _actualizar() == 1
    anterior.refresh_from_db()
    nueva = EstadoLectura.objects.get(vigente=True)
    assert not anterior.vigente and nueva.revisada_en is None
    assert nueva.texto.startswith("Lo más alto en 2020: urbana, 64.1 %")
    assert _resumen(cliente, "poblacion") is None
    with pytest.raises(LecturaInvalida, match="ya no está vigente"):
        _revisar(anterior.pk)


def test_la_lectura_de_tarjeta_trae_su_cifra_clave_y_el_enlace_al_mapa(api: tuple[Client, int]) -> None:
    cliente, _ = api
    EstadoTarjeta.objects.filter(clave="urbana").update(con_lectura=True)
    assert _actualizar() == 2
    _revisar(EstadoLectura.objects.get(tarjeta__clave="urbana").pk)
    seccion = cliente.get("/api/estado/secciones/poblacion").json()
    urbana = next(t for t in seccion["tarjetas"] if t["clave"] == "urbana")
    assert urbana["lectura"] == {
        "periodo": "2020",
        "texto": URBANA,
        "cifra": "63.26",
        "cifra_texto": "63.3 %",
        "etiqueta": "Urbana",
    }
    assert urbana["mapa_indicador"] == "I-158.PCT_URBANA"
    piramide = next(t for t in seccion["tarjetas"] if t["clave"] == "piramide")
    assert (piramide["lectura"], piramide["mapa_indicador"]) == (None, "I-001.POBTOT")
    # El índice avisa qué tarjetas traen lectura, para que el esqueleto reserve su lugar.
    indice = cliente.get("/api/estado/indice").json()
    tarjetas = {tj["clave"]: tj for t in indice["temas"] for st in t["subtemas"] for tj in st["tarjetas"]}
    assert (tarjetas["urbana"]["con_lectura"], tarjetas["piramide"]["con_lectura"]) == (True, False)


def test_si_cambia_la_plantilla_la_oracion_sin_revisar_se_reemplaza_y_la_revisada_no(
    api: tuple[Client, int],
) -> None:
    _actualizar()
    vieja = "Urbana encabeza con 63.3 % en 2020; le sigue rural con 36.7 %."  # redacción de antes
    EstadoLectura.objects.update(texto=vieja, texto_generado=vieja)
    assert _actualizar() == 1
    assert EstadoLectura.objects.get(vigente=True).texto == URBANA
    # Revisada con el texto viejo, la redacción aceptada por el operador se queda.
    actual = EstadoLectura.objects.get(vigente=True)
    _revisar(actual.pk, vieja)
    assert _actualizar() == 0
    assert EstadoLectura.objects.get(vigente=True).texto == vieja


def test_si_la_plantilla_sale_de_la_semilla_su_oracion_se_retira(api: tuple[Client, int]) -> None:
    _actualizar()
    EstadoTarjeta.objects.filter(clave="urbana").update(plantilla="")
    assert _actualizar() == 0
    assert not EstadoLectura.objects.filter(vigente=True).exists()

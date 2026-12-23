"""Integración (PostGIS real), E13 sesión 6: panel «Mi estado» del administrador.

Temas y tarjetas se ocultan desde la lista; las oraciones de lectura se revisan al guardar (sin números que
no estén en sus datos) o en lote; una retirada es de solo lectura. Cifras sintéticas.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.db import transaction
from django.test import Client
from django.urls import reverse

from veta.territorial.adaptadores.orm.consultas_estado import LectorEstadoOrm
from veta.territorial.adaptadores.orm.estado import EstadoLectura, EstadoTarjeta, EstadoTema
from veta.territorial.adaptadores.orm.indicadores import Indicador, Metodologia
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.repositorio_lecturas_estado import RepositorioLecturasOrm
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.adaptadores.orm.territorio import Territorio
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.aplicacion.lecturas_estado import actualizar_lecturas
from veta.territorial.tests.integracion.datos_sinteticos import sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)

PROPIA = "En 2020, 63.3 % vive en localidades urbanas y 36.7 % en rurales."


def _valor(clave: str, cifra: str, version: int) -> None:
    indicador = Indicador.objects.get(clave=clave)
    IndicadorValor.objects.update_or_create(
        indicador=indicador,
        territorio=Territorio.objects.get(cvegeo="32"),
        periodo_inicio=date(2020, 3, 15),
        periodo_fin=date(2020, 3, 15),
        metodologia=Metodologia.objects.get(indicador=indicador),
        defaults={
            "periodo_etiqueta": "2020",
            "valor": Decimal(cifra),
            "origen_id": "publicado",
            "version_id": version,
        },
    )


@pytest.fixture
def panel(catalogos: None, cliente_verificado: Client) -> Client:
    version = sembrar_lectura()
    _valor("I-158.PCT_URBANA", "63.26", version)
    _valor("I-158.PCT_RURAL", "36.74", version)
    refrescar_lectura()
    cargar_estado()
    EstadoTarjeta.objects.filter(clave="urbana").update(con_lectura=True)
    with transaction.atomic():
        actualizar_lecturas(lector=LectorEstadoOrm(), repo=RepositorioLecturasOrm())
    return cliente_verificado


def _url(nombre: str, *args: int) -> str:
    return reverse(f"admin:territorial_{nombre}", args=list(args))


def test_las_tres_listas_cargan(panel: Client) -> None:
    for lista in ("estadotema_changelist", "estadotarjeta_changelist", "estadolectura_changelist"):
        assert panel.get(_url(lista)).status_code == 200
    assert panel.get(_url("estadolectura_changelist") + "?estado=por_revisar").status_code == 200
    assert panel.get(_url("estadotarjeta_changelist") + "?tema=poblacion&visible__exact=1").status_code == 200
    assert panel.get(_url("estadotema_add")).status_code == 403


def test_guardar_el_formulario_revisa_la_oracion(panel: Client) -> None:
    lectura = EstadoLectura.objects.filter(tema__isnull=False).get()
    url = _url("estadolectura_change", lectura.pk)
    assert panel.get(url).status_code == 200
    respuesta = panel.post(url, {"texto": PROPIA, "_save": "Guardar"})
    assert respuesta.status_code == 302
    lectura.refresh_from_db()
    assert lectura.revisada_en is not None and lectura.texto == PROPIA
    assert lectura.revisada_por is not None


def test_un_numero_que_no_esta_en_los_datos_muestra_el_error_y_no_revisa(panel: Client) -> None:
    lectura = EstadoLectura.objects.filter(tema__isnull=False).get()
    respuesta = panel.post(
        _url("estadolectura_change", lectura.pk),
        {"texto": "La población urbana es 70 %.", "_save": "Guardar"},
    )
    assert respuesta.status_code == 200
    assert "números que no están en sus datos" in respuesta.content.decode()
    lectura.refresh_from_db()
    assert lectura.revisada_en is None


def test_la_accion_revisa_varias(panel: Client) -> None:
    ids = list(EstadoLectura.objects.values_list("pk", flat=True))
    assert len(ids) == 2
    respuesta = panel.post(
        _url("estadolectura_changelist"),
        {"action": "revisar_sin_cambios", "_selected_action": ids},
        follow=True,
    )
    assert respuesta.status_code == 200
    assert "2 revisadas." in respuesta.content.decode()
    assert EstadoLectura.objects.filter(revisada_en__isnull=False).count() == 2


def test_ocultar_una_tarjeta_desde_la_lista_la_saca_del_indice(panel: Client) -> None:
    def claves() -> set[str]:
        indice = panel.get("/api/estado/indice").json()
        return {tj["clave"] for t in indice["temas"] for st in t["subtemas"] for tj in st["tarjetas"]}

    assert "urbana" in claves()
    tarjetas = list(EstadoTarjeta.objects.order_by("subtema__orden", "orden", "clave"))
    datos = {
        "form-TOTAL_FORMS": str(len(tarjetas)),
        "form-INITIAL_FORMS": str(len(tarjetas)),
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
        "_save": "Guardar",
    }
    for i, tarjeta in enumerate(tarjetas):
        datos[f"form-{i}-id"] = str(tarjeta.pk)
        if tarjeta.clave != "urbana":
            datos[f"form-{i}-visible"] = "on"
    assert panel.post(_url("estadotarjeta_changelist"), datos).status_code == 302
    assert not EstadoTarjeta.objects.get(clave="urbana").visible
    assert "urbana" not in claves()
    assert EstadoTema.objects.filter(visible=True).exists()


def test_una_retirada_no_se_puede_editar(panel: Client) -> None:
    lectura = EstadoLectura.objects.filter(tema__isnull=False).get()
    EstadoLectura.objects.filter(pk=lectura.pk).update(vigente=False)
    url = _url("estadolectura_change", lectura.pk)
    assert panel.get(url).status_code == 200  # se ve, solo lectura
    assert panel.post(url, {"texto": PROPIA, "_save": "Guardar"}).status_code == 403
    lectura.refresh_from_db()
    assert lectura.revisada_en is None and lectura.texto != PROPIA
    # En lote avisa que falló, sin revisar.
    respuesta = panel.post(
        _url("estadolectura_changelist"),
        {"action": "revisar_sin_cambios", "_selected_action": [lectura.pk]},
        follow=True,
    )
    assert "ya no está vigente" in respuesta.content.decode()

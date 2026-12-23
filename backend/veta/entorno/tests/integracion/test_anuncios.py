"""Captura manual de anuncios de la Biblioteca de Anuncios de Meta (E9, sesión 2; ADR-028, M-06).

Reglas del dominio y el panel de punta a punta: versión del conjunto «Captura de anuncios», recaptura por id,
retiro sin borrar, bitácora y lectura para la actividad. Datos sintéticos (página y actores ficticios).
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.urls import reverse

from veta.entorno.adaptadores.orm.conversacion import AnuncioPolitico
from veta.entorno.adaptadores.orm.lector_conversacion import LectorConversacionOrm
from veta.entorno.dominio.captura_anuncios import CatalogosAnuncio, EntradaAnuncio, validar
from veta.entorno.tests.integracion import test_conversacion_api as api
from veta.entorno.tests.integracion import test_conversacion_lector as datos

conjunto = datos.conjunto
cliente = api.cliente

HOY = date(2026, 10, 20)
CAT = CatalogosAnuncio(frozenset({"actor_b"}), frozenset({"agua"}), frozenset({"facebook", "instagram"}))
URL = "https://www.facebook.com/ads/library/?id=1234567890"
BUENA = EntradaAnuncio(
    anuncio_id="1234567890",
    actor="actor_b",
    anunciante="Página B",
    fecha_inicio=date(2026, 10, 1),
    resumen="Invita a un evento sobre el agua.",
    url_biblioteca=URL,
    plataformas=("facebook",),
    capturado_en=HOY,
    gasto_minimo=Decimal(100),
    gasto_maximo=Decimal(199),
)


def test_un_anuncio_valido_no_tiene_errores() -> None:
    assert validar(BUENA, CAT, hoy=HOY) == []
    assert validar(replace(BUENA, gasto_maximo=None), CAT, hoy=HOY) == []  # rango sin tope


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"anuncio_id": "abc"}, "anuncio_id"),
        ({"actor": "actor_z"}, "actor"),
        ({"fecha_inicio": date(2026, 10, 30)}, "fechas"),
        ({"fecha_fin": date(2026, 9, 1)}, "fecha_fin"),
        ({"gasto_minimo": None}, "gasto"),
        ({"gasto_maximo": Decimal(50)}, "gasto"),
        ({"moneda": "pesos"}, "moneda"),
        ({"tema": "inventado"}, "tema"),
        ({"resumen": " "}, "resumen"),
        ({"url_biblioteca": "https://ejemplo.mx/ads/library/?id=1"}, "url_biblioteca"),
        ({"url_biblioteca": "http://www.facebook.com/ads/library/?id=1"}, "url_biblioteca"),
        ({"plataformas": ()}, "plataformas"),
        ({"plataformas": ("tiktok",)}, "plataformas"),
    ],
)
def test_lo_que_no_cuadra_se_dice_por_campo(cambio: dict[str, Any], campo: str) -> None:
    errores = validar(replace(BUENA, **cambio), CAT, hoy=HOY)
    assert any(e.startswith(f"{campo}:") for e in errores), errores


def _formulario(**cambios: Any) -> dict[str, Any]:
    return {
        "anuncio_id": "1234567890",
        "url_biblioteca": URL,
        "actor": "actor_b",
        "anunciante": "Página B",
        "fecha_inicio": "2026-10-01",
        "gasto_minimo": "100",
        "gasto_maximo": "199",
        "moneda": "MXN",
        "plataformas": ["facebook", "instagram"],
        "tema": "agua",
        "resumen": "Invita a un evento sobre el agua.",
        "capturado_en": "2026-10-20",
        **cambios,
    }


@pytest.mark.django_db(transaction=True)
def test_capturar_recapturar_y_retirar_desde_el_panel(cliente: Any, conjunto: Any, settings: Any) -> None:
    datos._importar(conjunto, settings)
    url = reverse("admin:entorno_anunciopolitico_capturar")
    assert cliente.get(url).status_code == 200
    r = cliente.post(url, _formulario())
    assert r.status_code == 302, r.content.decode()[-2000:]
    a = AnuncioPolitico.objects.get(anuncio_id="1234567890")
    assert a.version.conjunto.nombre == "Captura de anuncios" and a.vigente
    assert sorted(a.plataformas.values_list("plataforma_id", flat=True)) == ["facebook", "instagram"]
    primera = a.version_id

    r = cliente.post(url, _formulario(fecha_fin="2026-10-15", plataformas=["facebook"]))
    assert r.status_code == 302
    a.refresh_from_db()
    assert (
        AnuncioPolitico.objects.count() == 1 and a.version_id != primera and a.fecha_fin == date(2026, 10, 15)
    )
    assert list(a.plataformas.values_list("plataforma_id", flat=True)) == ["facebook"]

    leidos = LectorConversacionOrm().anuncios("actor_b", date(2026, 10, 10), date(2026, 10, 31))
    assert [x.anuncio_id for x in leidos] == ["1234567890"]
    assert LectorConversacionOrm().anuncios("actor_b", date(2026, 10, 16), None) == []  # ya no circulaba

    r = cliente.post(
        reverse("admin:entorno_anunciopolitico_changelist"),
        {"action": "retirar", "_selected_action": [a.pk]},
    )
    assert r.status_code == 302
    a.refresh_from_db()
    assert not a.vigente and LectorConversacionOrm().anuncios("actor_b", None, None) == []
    Bitacora = apps.get_model("plataforma", "BitacoraOrm")
    pasos = list(
        Bitacora.objects.filter(objeto_tipo="oro.anuncio_politico", objeto_id=a.pk)
        .order_by("id")
        .values_list("accion_id", flat=True)
    )
    assert pasos == ["alta", "cambio", "baja"]


@pytest.mark.django_db(transaction=True)
def test_un_anuncio_que_no_cuadra_no_se_guarda_y_muestra_el_error(
    cliente: Any, conjunto: Any, settings: Any
) -> None:
    datos._importar(conjunto, settings)
    r = cliente.post(
        reverse("admin:entorno_anunciopolitico_capturar"),
        _formulario(url_biblioteca="https://ejemplo.mx/anuncio"),
    )
    assert r.status_code == 200 and "url_biblioteca" in r.content.decode()
    assert not AnuncioPolitico.objects.exists()

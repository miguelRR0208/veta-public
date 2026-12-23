"""Transversal (PostGIS real): rediseño de la bandeja de hallazgos (8 dic 2026, decisiones del usuario).

- la API entrega los `datos` de la tarjeta de cada regla;
- lo que una corrida confirma conserva su revisión y se le ponen al día los datos;
- devolver a borradores (C-40), con bitácora;
- un hallazgo con marca de atención no es exportable y revisarlo la quita;
- la vigilancia marca un hallazgo del paquete con información nueva y después con evidencia retirada.
"""

from datetime import timedelta
from typing import Any

import pytest
from django.db import transaction
from django.test import Client
from django.utils import timezone

from tests.test_e5_revision import _correr, _en, _lista, _vigentes_de_regla, bandeja
from tests.test_hallazgos_importados import _en_campana, _importar, conjunto, v
from veta.hallazgos.adaptadores.orm.hallazgo import Hallazgo
from veta.hallazgos.adaptadores.orm.repositorio_vigilancia import RepositorioVigilanciaOrm
from veta.hallazgos.aplicacion.vigilancia import vigilar
from veta.hallazgos.dominio.vigilancia import EVIDENCIA_RETIRADA, INFORMACION_NUEVA
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm

pytestmark = pytest.mark.django_db(transaction=True)
__all__ = ["bandeja", "conjunto", "v"]  # fixtures reutilizados de otras pruebas transversales


def test_la_bandeja_entrega_los_datos_de_la_tarjeta(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, _, _ = bandeja
    salida = _lista(cliente)
    extremo = next(h for h in salida["hallazgos"] if h["regla"] == "extremo_estatal")
    municipios = extremo["datos"]["municipios"]
    assert municipios and {"cvegeo", "municipio", "valor", "lugar"} <= set(municipios[0])
    assert isinstance(municipios[0]["valor"], int | float)
    assert extremo["atencion"] is None and extremo["atencion_detalle"] == {}


def test_lo_confirmado_conserva_su_revision_y_recupera_sus_datos(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    clave, h = next(iter(_vigentes_de_regla(a.pk).items()))
    assert cliente.post(f"/api/hallazgos/{h.hallazgo_id}/revisar").status_code == 200
    with _en(a.pk):
        Hallazgo.objects.filter(pk=h.pk).update(datos={})
    _correr(a.pk)
    despues = _vigentes_de_regla(a.pk)[clave]
    assert despues.pk == h.pk and despues.estado_id == "revisado" and despues.datos


def test_devolver_a_borradores(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    h = next(iter(_vigentes_de_regla(a.pk).values()))
    assert cliente.post(f"/api/hallazgos/{h.hallazgo_id}/devolver").status_code == 422  # ya es borrador
    cliente.post(f"/api/hallazgos/{h.hallazgo_id}/revisar")
    r = cliente.post(f"/api/hallazgos/{h.hallazgo_id}/devolver")
    assert r.status_code == 200 and r.json()["estado"] == "borrador"
    with _en(a.pk):
        acciones = [(e.detalle or {}).get("accion") for e in BitacoraOrm.objects.filter(objeto_id=h.pk)]
    assert "devolver" in acciones


def test_con_marca_no_se_exporta_y_revisarlo_la_quita(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    h = next(iter(_vigentes_de_regla(a.pk).values()))
    cliente.post(f"/api/hallazgos/{h.hallazgo_id}/revisar")
    with _en(a.pk):
        Hallazgo.objects.filter(pk=h.pk).update(atencion="informacion_nueva", atencion_en=timezone.now())
    marcado = cliente.get(f"/api/hallazgos/{h.hallazgo_id}").json()
    assert marcado["atencion"] == "informacion_nueva" and marcado["exportable"] is False
    revisado = cliente.post(f"/api/hallazgos/{h.hallazgo_id}/revisar").json()
    assert revisado["atencion"] is None and revisado["exportable"] is True


def test_la_vigilancia_marca_informacion_nueva_y_evidencia_retirada(v: int, crear_campana: Any) -> None:
    """Un hallazgo del paquete (actores A y B, tema agua) se marca cuando llega una afirmación de su actor y
    tema, y la evidencia retirada pesa más; ninguna marca se repite."""
    from django.db.models import F

    from veta.entorno.adaptadores.orm.discurso import Afirmacion, CifraCitada

    a = crear_campana("Campaña A")
    _importar(a.pk)
    with _en_campana(a.pk):
        h = Hallazgo.objects.get(hallazgo_id="h-0001")
    # Llega «información nueva»: una afirmación de su actor y tema posterior a la importación.
    nueva = Afirmacion.objects.filter(vigente=True, tema__clave="agua", actor__clave="actor_a").first()
    assert nueva is not None
    Afirmacion.objects.filter(pk=nueva.pk).update(creado_en=F("creado_en") + timedelta(days=365))
    with _en_campana(a.pk), transaction.atomic():
        # h-0002 comparte actores y tema: los dos se marcan.
        marcas = {m.hallazgo_id: m.atencion for m in vigilar(a.pk, repo=RepositorioVigilanciaOrm())}
        assert marcas[h.pk] == INFORMACION_NUEVA
        assert vigilar(a.pk, repo=RepositorioVigilanciaOrm()) == []
    # Se retira la cifra que cita: la marca pasa a «evidencia retirada».
    CifraCitada.objects.filter(cifra_id="cif-001").update(vigente=False)
    with _en_campana(a.pk), transaction.atomic():
        marcas = {m.hallazgo_id: m.atencion for m in vigilar(a.pk, repo=RepositorioVigilanciaOrm())}
        assert marcas == {h.pk: EVIDENCIA_RETIRADA}  # h-0002 no cita esa cifra
        marcado = Hallazgo.objects.get(pk=h.pk)
        assert marcado.atencion == EVIDENCIA_RETIRADA
        assert {r["clave"] for r in marcado.atencion_detalle["referencias"]} == {"cif-001"}

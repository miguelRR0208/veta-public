"""Transversal (PostGIS real): «lo que destaca» y datos citables (E5, sesión 2; RF-M1-04, RF-M1-11).

Datos sintéticos de `datos_sinteticos` (tres municipios, dos indicadores). Cubre:

- `lectura.destacado` por campaña: lo que dicen la vista y los parámetros de la campaña, por la API, aislado
  por campaña (RT-05) y recalculado al cambiar la configuración;
- datos citables: marcar en el panel, revisar, la cifra titular que produce el motor en las campañas de quien
  revisó y, cuando llega un valor más reciente, el dato nuevo sin revisar, el aviso y la caducidad de la
  cifra titular anterior.
"""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection, transaction
from django.test import Client
from django.utils import timezone

from veta.hallazgos.adaptadores.orm.hallazgo import Hallazgo, HallazgoEvidencia
from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
from veta.hallazgos.aplicacion.motor import DATOS, correr_reglas
from veta.hallazgos.dominio.hallazgo import numeros_sin_sustento
from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.operacion import AvisoOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.plataforma.aplicacion import configuracion
from veta.territorial.adaptadores.orm.destacados import DatoCitable, Destacado
from veta.territorial.adaptadores.orm.indicadores import Indicador
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.repositorio_destacados import (
    RepositorioCitablesOrm,
    RepositorioDestacadosOrm,
)
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.aplicacion.datos_citables import (
    actualizar_datos_citables,
    marcar_dato_citable,
    revisar_dato_citable,
)
from veta.territorial.aplicacion.destacados import recalcular_destacados
from veta.territorial.tests.integracion.datos_sinteticos import INDICADORES, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)


def _en(campana_id: int, usuario: int | None = None) -> Any:
    return contexto_seguridad(usuario, [campana_id])


def _lectura() -> list[dict[str, Any]]:
    with connection.cursor() as c:
        c.execute(
            "SELECT it.valor_id, i.clave, it.cvegeo, it.lugar_estatal, it.total_lugares, it.marcas, it.cv "
            "FROM lectura.indicador_territorio it JOIN oro.indicador i ON i.id = it.indicador_id "
            "WHERE it.nivel = 'municipio' AND it.valor IS NOT NULL"
        )
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, fila, strict=True)) for fila in c.fetchall()]


def _extremos_esperados(lugares: int) -> set[tuple[str, int]]:
    """Desde la vista: (indicador, valor) en los primeros o últimos lugares, sin precisión baja."""
    filas = _lectura()
    esperados: set[tuple[str, int]] = set()
    for clave in INDICADORES:
        propias = [f for f in filas if f["clave"] == clave and "precision_baja" not in (f["marcas"] or [])]
        total = max((f["total_lugares"] for f in filas if f["clave"] == clave), default=0)
        esperados |= {
            (clave, f["valor_id"])
            for f in propias
            if f["lugar_estatal"] <= lugares or f["lugar_estatal"] > total - lugares
        }
    return esperados


def _destacados(campana_id: int) -> set[tuple[str, int]]:
    with _en(campana_id):
        return set(Destacado.objects.values_list("indicador__clave", "valor_id"))


@pytest.fixture
def campanas(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Callable[..., Any]
) -> tuple[Client, Any, Any, Any]:
    sembrar_lectura()
    a, b = crear_campana("Campaña A"), crear_campana("Campaña B", anio=2030)
    for campana in (a, b):
        with _en(campana.pk):
            Miembro.objects.create(campana=campana, usuario=operador[0], rol_id="operador")
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = a.pk
    sesion.save()
    return cliente_verificado, a, b, operador[0]


def _recalcular(campana_id: int) -> int | None:
    with _en(campana_id), transaction.atomic():
        return recalcular_destacados(campana_id, repo=RepositorioDestacadosOrm())


def test_destacados_por_campana_con_sus_parametros(campanas: tuple[Client, Any, Any, Any]) -> None:
    cliente, a, b, usuario = campanas
    assert _recalcular(a.pk) == len(_extremos_esperados(3))
    assert _destacados(a.pk) == _extremos_esperados(3)
    with _en(a.pk, usuario.pk):
        configuracion.cambiar_parametros(a.pk, {"lugares_extremos": 1}, usuario_id=usuario.pk)
    despachar_outbox()  # el suscriptor de la configuración rehace los destacados
    assert _destacados(a.pk) == _extremos_esperados(1)
    assert _destacados(b.pk) == set()  # RT-05: lo de A no se ve desde B, y B no se ha calculado

    respuesta = cliente.get("/api/destacados/32001")
    assert respuesta.status_code == 200
    with _en(a.pk):
        esperados = {
            (d.regla, d.explicacion)
            for d in Destacado.objects.filter(territorio__cvegeo="32001").select_related("territorio")
        }
    assert {(d["regla"], d["explicacion"]) for d in respuesta.json()} == esperados
    sesion = cliente.session
    sesion[CLAVE_SESION_CAMPANA] = b.pk
    sesion.save()
    assert cliente.get("/api/destacados/32001").json() == []


def test_un_dato_citable_revisado_produce_su_cifra_titular(campanas: tuple[Client, Any, Any, Any]) -> None:
    _, a, b, usuario = campanas
    indicador = INDICADORES[0]
    repo = RepositorioCitablesOrm()
    with transaction.atomic():
        dato_id = marcar_dato_citable(
            Indicador.objects.get(clave=indicador).pk, "32001", repo=repo, usuario_id=usuario.pk
        )
    dato = DatoCitable.objects.get(pk=dato_id)
    valor = IndicadorValor.objects.get(pk=dato.indicador_valor_id)
    assert valor.territorio.cvegeo == "32001" and dato.vigente and dato.revisado_en is None
    # Sin revisión, no hay cifra titular.
    with _en(a.pk), transaction.atomic():
        correr_reglas(a.pk, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DATOS,))
        assert not Hallazgo.objects.filter(tipo_id="cifra_titular").exists()

    with transaction.atomic():
        revisar_dato_citable(dato_id, repo=repo, usuario_id=usuario.pk)
    despachar_outbox()  # el motor corre en las campañas activas de quien revisó
    for campana in (a, b):
        with _en(campana.pk):
            [cifra] = Hallazgo.objects.filter(tipo_id="cifra_titular", caducado_en__isnull=True)
            assert cifra.oracion == DatoCitable.objects.get(pk=dato_id).frase
            assert numeros_sin_sustento(cifra.oracion, cifra.valores or {}) == []
            referencias = set(
                HallazgoEvidencia.objects.filter(hallazgo=cifra).values_list("referencia_id", flat=True)
            )
            assert referencias == {valor.pk}

    # Llega un valor más reciente: el dato pasa a no vigente, se propone uno nuevo y la cifra titular caduca.
    nuevo = IndicadorValor.objects.get(pk=valor.pk)
    nuevo.pk = None
    nuevo.periodo_inicio = nuevo.periodo_fin = date(2030, 10, 15)
    nuevo.periodo_etiqueta = "2030"
    nuevo.valor = (valor.valor or Decimal(0)) + Decimal("3.4")
    nuevo.save()
    refrescar_lectura()
    with transaction.atomic():
        assert actualizar_datos_citables(repo=repo) == 1
    propuesto = DatoCitable.objects.get(vigente=True)
    assert propuesto.indicador_valor_id == nuevo.pk and propuesto.revisado_en is None
    assert propuesto.indicador_valor_anterior_id == valor.pk and "2030" in propuesto.frase
    assert not DatoCitable.objects.get(pk=dato_id).vigente
    assert AvisoOrm.objects.filter(tipo_id="datos_citables_por_revisar").count() == 1
    with _en(a.pk), transaction.atomic():
        correr_reglas(a.pk, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DATOS,))
        assert Hallazgo.objects.get(tipo_id="cifra_titular").motivo_caducidad == "sin_sustento"

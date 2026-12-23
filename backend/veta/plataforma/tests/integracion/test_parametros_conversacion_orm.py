"""Integración: los parámetros de la conversación (E9, sesión 1) se guardan y se leen igual en
`campana.parametros`, y la base rechaza valores imposibles aunque no pasen por el dominio."""

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from veta.plataforma.adaptadores.orm.configuracion import ParametrosCampana, _columnas
from veta.plataforma.aplicacion import seguridad
from veta.plataforma.dominio.configuracion import Parametros, desde_valores

pytestmark = pytest.mark.django_db(transaction=True)


def test_ida_y_vuelta_con_valores_por_omision_y_cambiados(
    crear_campana: Any, operador: tuple[Any, Any]
) -> None:
    usuario = operador[0]
    campana = crear_campana("Campaña A", miembros=(usuario,))
    cambiados = desde_valores(
        Parametros(),
        {
            "umbral_alerta": "1.5",
            "minimo_alerta": 0,
            "temas_excluidos_vacio": ["seguridad"],
            "dias_ataque_nuevo": 30,
        },
    )
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        for p in (Parametros(), cambiados):
            fila = ParametrosCampana.objects.create(campana=campana, **_columnas(p))
            fila.refresh_from_db()
            assert fila.a_dominio() == p


@pytest.mark.parametrize(
    "malo",
    [
        {"umbral_alerta": Decimal(0)},
        {"minimo_medios_coordinados": 1},
        {"minimo_encuadre": 1},
        {"minimo_alerta": -1},
    ],
)
def test_la_base_rechaza_valores_imposibles(
    crear_campana: Any, operador: tuple[Any, Any], malo: dict[str, Any]
) -> None:
    usuario = operador[0]
    campana = crear_campana("Campaña A", miembros=(usuario,))
    with (
        seguridad.con_contexto(usuario.pk, [campana.pk]),
        pytest.raises(IntegrityError),
        transaction.atomic(),
    ):
        ParametrosCampana.objects.create(campana=campana, **{**_columnas(Parametros()), **malo})

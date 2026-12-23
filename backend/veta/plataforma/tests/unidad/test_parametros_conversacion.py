"""Unidad: parámetros de la conversación por campaña (E9, sesión 1; RF-G-05, ADR-019, ADR-024).

Umbral y ventana de la alerta, mínimo absoluto, bloque municipal, ventana de «ataque nuevo», actividad
coordinada, encuadres repetidos y temas excluidos de «tema vacío». Se editan en UI-02 sin programar.
"""

from decimal import Decimal

import pytest

from veta.plataforma.dominio.configuracion import Parametros, ParametrosInvalidos, desde_valores


def test_valores_por_omision() -> None:
    p = Parametros()
    assert (p.umbral_alerta, p.ventana_alerta_semanas) == (Decimal(2), 2)  # ADR-019
    assert (p.minimo_alerta, p.semanas_alerta_municipio, p.dias_ataque_nuevo) == (3, 4, 90)
    assert (p.minimo_medios_coordinados, p.dias_coordinacion, p.minimo_encuadre) == (3, 2, 2)
    assert p.temas_excluidos_vacio == ("alianza_politica", "critica_gobierno", "proceso_electoral")


def test_se_configuran_desde_texto() -> None:
    p = desde_valores(
        Parametros(),
        {
            "umbral_alerta": "1.5",
            "ventana_alerta_semanas": "3",
            "minimo_alerta": "0",
            "semanas_alerta_municipio": "2",
            "dias_ataque_nuevo": "30",
            "minimo_medios_coordinados": "4",
            "dias_coordinacion": "0",
            "minimo_encuadre": "3",
            "temas_excluidos_vacio": ["seguridad", " agua ", "seguridad"],
        },
    )
    assert p.umbral_alerta == Decimal("1.5") and p.ventana_alerta_semanas == 3 and p.minimo_alerta == 0
    assert (p.semanas_alerta_municipio, p.dias_ataque_nuevo) == (2, 30)
    assert (p.minimo_medios_coordinados, p.dias_coordinacion, p.minimo_encuadre) == (4, 0, 3)
    assert p.temas_excluidos_vacio == ("agua", "seguridad")  # sin repetidos, ordenados


def test_los_temas_excluidos_viajan_como_lista_en_la_bitacora() -> None:
    p = desde_valores(Parametros(), {"temas_excluidos_vacio": []})
    assert p.como_dict()["temas_excluidos_vacio"] == []
    cambio = Parametros().diferencias(p)["temas_excluidos_vacio"]
    assert cambio == {"antes": list(Parametros().temas_excluidos_vacio), "despues": []}


@pytest.mark.parametrize(
    "cambios",
    [
        {"umbral_alerta": 0},
        {"umbral_alerta": "-1"},
        {"ventana_alerta_semanas": 0},
        {"minimo_alerta": -1},
        {"semanas_alerta_municipio": 0},
        {"dias_ataque_nuevo": 0},
        {"minimo_medios_coordinados": 1},
        {"dias_coordinacion": -1},
        {"minimo_encuadre": 1},
        {"temas_excluidos_vacio": "agua"},
        {"temas_excluidos_vacio": ["agua", ""]},
    ],
)
def test_valores_invalidos(cambios: dict[str, object]) -> None:
    with pytest.raises(ParametrosInvalidos):
        desde_valores(Parametros(), cambios)

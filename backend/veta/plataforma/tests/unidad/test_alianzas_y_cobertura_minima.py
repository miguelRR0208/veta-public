"""Unidad: base mínima de la cobertura (decisión I) y coaliciones vigentes por fecha (decisiones B y C)."""

from datetime import date

import pytest

from veta.plataforma.aplicacion import alianzas
from veta.plataforma.dominio.configuracion import Parametros, ParametrosInvalidos, desde_valores


def test_el_minimo_de_documentos_es_20_y_se_configura() -> None:
    assert Parametros().minimo_documentos_cobertura == 20
    nuevos = desde_valores(Parametros(), {"minimo_documentos_cobertura": "5"})
    assert nuevos.minimo_documentos_cobertura == 5
    assert Parametros().diferencias(nuevos) == {"minimo_documentos_cobertura": {"antes": 20, "despues": 5}}


def test_el_minimo_no_puede_ser_negativo() -> None:
    with pytest.raises(ParametrosInvalidos, match="mínimo de documentos"):
        Parametros(minimo_documentos_cobertura=-1)


def test_coaliciones_vigentes_agrupan_integrantes() -> None:
    pedidas: list[date] = []

    def consulta(fecha: date) -> list[tuple[int, int]]:
        pedidas.append(fecha)
        return [(10, 1), (10, 2), (20, 3), (10, 2)]

    hoy = date(2026, 11, 4)
    assert alianzas.coaliciones_vigentes(hoy, consulta=consulta) == {
        10: frozenset({1, 2}),
        20: frozenset({3}),
    }
    assert pedidas == [hoy]


def test_sin_consulta_conectada_falla_claro() -> None:
    anterior = alianzas.consulta_actual()
    alianzas.configurar(None)
    try:
        with pytest.raises(RuntimeError, match="sin configurar"):
            alianzas.coaliciones_vigentes(date(2026, 11, 4))
    finally:
        alianzas.configurar(anterior)

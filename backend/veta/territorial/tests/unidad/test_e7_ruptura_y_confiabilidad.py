"""Unidad: rupturas metodológicas y confiabilidad baja (E7, Sesión 1, RT-15, R11).

La ruptura de ejemplo es 2026-01-01, la del SESNSP (la trae `revision_conjuntos.json`); los periodos
son sintéticos. El umbral de precisión baja es el de `dom_tipo_marca`: CV de 30% o más.
"""

from datetime import date
from decimal import Decimal

import pytest

from veta.territorial.dominio.ruptura import (
    advertencia_confiabilidad,
    comparables,
    cruza_ruptura,
    marcas_visibles,
)

RUPTURA_SESNSP = date(2026, 1, 1)
ANTES = (date(2025, 1, 1), date(2025, 12, 31))
DESPUES = (date(2026, 1, 1), date(2026, 12, 31))


def test_sesnsp_no_se_compara_a_traves_de_2026() -> None:
    assert cruza_ruptura(*ANTES, *DESPUES, (RUPTURA_SESNSP,))
    assert not cruza_ruptura(*ANTES, date(2025, 1, 1), date(2025, 6, 30), (RUPTURA_SESNSP,))
    assert not cruza_ruptura(*DESPUES, date(2026, 2, 1), date(2026, 2, 28), (RUPTURA_SESNSP,))


def test_un_periodo_que_cruza_la_ruptura_no_es_comparable_con_ninguno() -> None:
    cruza = (date(2025, 7, 1), date(2026, 6, 30))
    assert cruza_ruptura(*cruza, *ANTES, (RUPTURA_SESNSP,))
    assert cruza_ruptura(*cruza, *DESPUES, (RUPTURA_SESNSP,))


def test_comparables_exige_misma_metodologia_y_sin_ruptura() -> None:
    def comparar(version_b: str, inicio_b: date, fin_b: date, rupturas: tuple[date, ...]) -> bool:
        return comparables(
            version_a="2026",
            version_b=version_b,
            inicio_a=ANTES[0],
            fin_a=ANTES[1],
            inicio_b=inicio_b,
            fin_b=fin_b,
            rupturas=rupturas,
        )

    assert comparar("2026", date(2025, 1, 1), date(2025, 6, 30), (RUPTURA_SESNSP,))
    assert not comparar("2025", date(2025, 1, 1), date(2025, 6, 30), (RUPTURA_SESNSP,))
    assert not comparar("2026", DESPUES[0], DESPUES[1], (RUPTURA_SESNSP,))
    assert comparar("2026", DESPUES[0], DESPUES[1], ())


def test_cv_alto_marca_precision_baja_y_no_se_oculta() -> None:
    assert marcas_visibles(cv=Decimal("30"), confiabilidad="alta") == ("precision_baja",)
    assert marcas_visibles(cv=Decimal("29.9"), confiabilidad="alta") == ()
    assert marcas_visibles(cv=None, confiabilidad="alta") == ()
    assert marcas_visibles(cv=Decimal("45"), confiabilidad="alta", marcas=("dato_viejo",)) == (
        "dato_viejo",
        "precision_baja",
    )


def test_confiabilidad_baja_marca_cuestionado_y_avisa() -> None:
    assert marcas_visibles(cv=None, confiabilidad="baja") == ("cuestionado",)
    assert "reserva" in (advertencia_confiabilidad("baja") or "")
    assert advertencia_confiabilidad("media") is None
    assert advertencia_confiabilidad("alta") is None
    assert advertencia_confiabilidad(None) is None
    with pytest.raises(ValueError, match="confiabilidad"):
        advertencia_confiabilidad("dudosa")
    with pytest.raises(ValueError, match="confiabilidad"):
        marcas_visibles(cv=None, confiabilidad="dudosa")

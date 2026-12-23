"""Unidad: presentación de una cifra según su alcance territorial (E7, Sesión 1, Q10, R11).

- Solo estatal: se muestra como dato estatal, nunca como municipal.
- Con valor municipal: dato municipal.
- Sin valor municipal: «sin dato municipal» con su motivo; sin motivo no se presenta (sería un hueco).
"""

import pytest

from veta.territorial.dominio.contexto_estatal import clasificar

MOTIVO = "Portal de datos abiertos del IMSS en 503 (P-07)"


def test_solo_estatal_se_muestra_como_dato_estatal() -> None:
    presentacion = clasificar(solo_estatal=True, tiene_valor_municipal=False)
    assert presentacion.alcance == "estatal"
    assert presentacion.etiqueta == "Dato estatal"
    assert presentacion.motivo is None


def test_solo_estatal_manda_aunque_haya_valor_municipal() -> None:
    # Un indicador solo estatal nunca se disfraza de municipal (Q10).
    assert clasificar(solo_estatal=True, tiene_valor_municipal=True).alcance == "estatal"


def test_con_valor_municipal_es_dato_municipal() -> None:
    presentacion = clasificar(solo_estatal=False, tiene_valor_municipal=True)
    assert presentacion.alcance == "municipal"
    assert presentacion.etiqueta == "Dato municipal"


def test_sin_valor_municipal_exige_motivo() -> None:
    presentacion = clasificar(solo_estatal=False, tiene_valor_municipal=False, motivo_sin_dato=MOTIVO)
    assert presentacion.alcance == "sin_dato_municipal"
    assert presentacion.etiqueta == "Sin dato municipal"
    assert presentacion.motivo == MOTIVO
    with pytest.raises(ValueError, match="motivo"):
        clasificar(solo_estatal=False, tiene_valor_municipal=False)
    with pytest.raises(ValueError, match="motivo"):
        clasificar(solo_estatal=False, tiene_valor_municipal=False, motivo_sin_dato="   ")

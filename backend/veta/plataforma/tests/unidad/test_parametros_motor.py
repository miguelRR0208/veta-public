"""Unidad: umbrales del motor de hallazgos (E5, ADR-024), configurables por campaña sin programar."""

import pytest

from veta.plataforma.dominio.configuracion import Parametros, ParametrosInvalidos, desde_valores

POR_OMISION = {
    "ventana_discurso_dias": 90,
    "minimo_afirmaciones_tema": 3,
    "minimo_documentos_comparable": 20,
    "dias_caducidad_datos": 180,
    "dias_caducidad_discurso": 30,
}


def test_valores_por_omision_acordados_el_5_nov() -> None:
    p = Parametros()
    assert {k: getattr(p, k) for k in POR_OMISION} == POR_OMISION


@pytest.mark.parametrize("campo", sorted(POR_OMISION))
def test_cada_umbral_se_configura_y_queda_en_las_diferencias(campo: str) -> None:
    nuevo = POR_OMISION[campo] + 1
    p = desde_valores(Parametros(), {campo: str(nuevo)})
    assert getattr(p, campo) == nuevo
    assert Parametros().diferencias(p) == {campo: {"antes": POR_OMISION[campo], "despues": nuevo}}


@pytest.mark.parametrize(
    "cambio",
    [
        {"ventana_discurso_dias": 0},
        {"minimo_afirmaciones_tema": 0},
        {"minimo_documentos_comparable": -1},
        {"dias_caducidad_datos": 0},
        {"dias_caducidad_discurso": 0},
    ],
)
def test_umbrales_fuera_de_rango(cambio: dict[str, int]) -> None:
    with pytest.raises(ParametrosInvalidos):
        Parametros(**cambio)  # type: ignore[arg-type]

"""Entidad Hallazgo del motor (E5): invariantes, revisión, conciliación de corridas y caducidad. Sin base."""

from datetime import date
from typing import Any

import pytest

from veta.hallazgos.dominio.hallazgo import (
    BORRADOR,
    DESCARTADO,
    REEMPLAZADO,
    REVISADO,
    SIN_SUSTENTO,
    Evidencia,
    HallazgoInvalido,
    HallazgoPropuesto,
    SinEvidencia,
    Vigente,
    calcular_huella,
    conciliar,
    exportable,
    numeros,
    numeros_sin_sustento,
    revisar,
    vencidos,
)

HOY = date(2026, 11, 5)
EVIDENCIA = (Evidencia("indicador_valor", 7, "7"),)


def _propuesto(clave: str = "extremo_estatal:I-1:primeros", **cambios: Any) -> HallazgoPropuesto:
    datos: dict[str, object] = {
        "regla": clave.split(":")[0],
        "clave_regla": clave,
        "tipo": "extremo_estatal",
        "oracion": "Municipio 1 tiene 75.7 % (lugar 1 de 58).",
        "valores": {"valor": "75.7", "lugar": "1", "total": "58"},
        "evidencia": EVIDENCIA,
        "confianza": "alta",
        "fecha": HOY,
        "caducidad": date(2027, 5, 4),
        "evento_caducidad": "Llega un valor más reciente",
    }
    datos.update(cambios)
    return HallazgoPropuesto(**datos)  # type: ignore[arg-type]


# --- números de la oración (R11: ninguna regla agrega números)


def test_numeros_normaliza_miles_y_separa_fechas() -> None:
    assert numeros("De 1,234.5 a 40 el 2026-10-14.") == ["1234.5", "40", "2026", "10", "14"]


def test_un_numero_que_no_esta_en_los_valores_se_detecta() -> None:
    valores = {"a": "75.7", "b": "lugar 3 de 58"}
    assert numeros_sin_sustento("Tiene 75.7 y 3 de 58, no 12.", valores) == ["12"]


def test_un_hallazgo_con_un_numero_sin_sustento_no_se_crea() -> None:
    with pytest.raises(HallazgoInvalido, match="99"):
        _propuesto(oracion="Tiene 99 %.")


def test_un_hallazgo_de_regla_sin_evidencia_no_se_crea() -> None:
    with pytest.raises(SinEvidencia):
        _propuesto(evidencia=())


@pytest.mark.parametrize(
    "cambio",
    [
        {"tipo": "invento"},
        {"confianza": "total"},
        {"caducidad": HOY},
        {"clave_regla": "otra_regla:I-1"},
    ],
)
def test_valores_fuera_de_catalogo_o_incoherentes_se_rechazan(cambio: dict[str, Any]) -> None:
    with pytest.raises(HallazgoInvalido):
        _propuesto(**cambio)


def test_la_huella_cambia_con_la_oracion_y_no_con_la_evidencia() -> None:
    a = _propuesto()
    b = _propuesto(evidencia=(*EVIDENCIA, Evidencia("indicador_valor", 8, "8")))
    c = _propuesto(oracion="Municipio 1 tiene 75.7 % (lugar 58 de 58).")
    assert a.huella == b.huella != c.huella
    assert a.huella == calcular_huella(a.tipo, a.oracion, a.confianza, a.comparable, a.marcas)


# --- revisión (R7)


def test_no_pasa_a_revisado_sin_evidencia() -> None:
    with pytest.raises(SinEvidencia):
        revisar(BORRADOR, evidencias=0)
    assert revisar(BORRADOR, evidencias=1) == REVISADO


def test_solo_lo_revisado_y_vigente_se_exporta() -> None:
    assert exportable(REVISADO, caducado=False)
    assert not exportable(REVISADO, caducado=True)
    assert not exportable(BORRADOR, caducado=False)
    assert not exportable(DESCARTADO, caducado=False)


# --- conciliación de una corrida con lo que la campaña ya tiene


def test_lo_nuevo_se_crea_sin_reemplazar() -> None:
    p = _propuesto()
    plan = conciliar({}, [p], {"extremo_estatal"})
    assert plan.crear == ((p, None),) and plan.caducar == ()


def test_lo_mismo_no_se_toca_aunque_este_revisado_o_descartado() -> None:
    p = _propuesto()
    for estado in (BORRADOR, REVISADO, DESCARTADO):
        ultimos = {p.clave_regla: Vigente(5, p.huella, estado, caducado=False)}
        plan = conciliar(ultimos, [p], {"extremo_estatal"})
        assert plan.crear == () and plan.caducar == ()


def test_otros_valores_reemplazan_con_rastro() -> None:
    p = _propuesto()
    ultimos = {p.clave_regla: Vigente(5, "otra-huella", REVISADO, caducado=False)}
    plan = conciliar(ultimos, [p], {"extremo_estatal"})
    assert plan.crear == ((p, 5),)
    assert plan.caducar == ((5, REEMPLAZADO),)


def test_tras_caducar_vuelve_a_nacer_ligado_al_anterior() -> None:
    p = _propuesto()
    ultimos = {p.clave_regla: Vigente(5, p.huella, REVISADO, caducado=True)}
    plan = conciliar(ultimos, [p], {"extremo_estatal"})
    assert plan.crear == ((p, 5),) and plan.caducar == ()


def test_lo_que_ya_no_se_sostiene_caduca_solo_si_su_regla_corrio() -> None:
    ultimos = {
        "extremo_estatal:I-1:primeros": Vigente(5, "h", BORRADOR, caducado=False),
        "tema_vacio:agua": Vigente(6, "h", BORRADOR, caducado=False),
        "cambio_fuerte:I-1": Vigente(7, "h", BORRADOR, caducado=True),
    }
    plan = conciliar(ultimos, [], {"extremo_estatal", "cambio_fuerte"})
    assert plan.crear == ()
    assert plan.caducar == ((5, SIN_SUSTENTO),)


def test_una_clave_repetida_en_la_corrida_es_un_error_de_la_regla() -> None:
    with pytest.raises(HallazgoInvalido):
        conciliar({}, [_propuesto(), _propuesto()], {"extremo_estatal"})


# --- caducidad por fecha


def test_vence_el_dia_de_su_caducidad() -> None:
    caducidades = {1: date(2026, 11, 4), 2: HOY, 3: date(2026, 11, 6)}
    assert vencidos(caducidades, HOY) == [1, 2]

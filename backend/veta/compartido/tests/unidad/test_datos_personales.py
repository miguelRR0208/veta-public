"""Detector de datos personales (R9): lo usan la bitácora, el outbox y el registro técnico (ADR-029).

Todos los ejemplos son sintéticos: no corresponden a ninguna persona.
"""

from typing import Any

import pytest

from veta.compartido.datos_personales import (
    MARCA,
    contiene_dato_personal,
    limpiar_estructura,
    retirar_datos_personales,
)

CURP_SINTETICA = "XEXX010101HNEXXXA4"
RFC_SINTETICO = "XAXX010101000"


@pytest.mark.parametrize(
    "texto",
    [
        f"curp {CURP_SINTETICA} en el texto",
        f"rfc {RFC_SINTETICO}",
        "escribir a persona.ficticia@ejemplo.com",
        "tel 492 123 4567",
        "llamar al 4921234567",
        "+52 492-123-4567",
    ],
)
def test_detecta_curp_rfc_correo_y_telefono(texto: str) -> None:
    assert contiene_dato_personal(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "32010",  # clave de municipio (Fresnillo)
        "320100001",  # clave de localidad (9 dígitos)
        "2026-11-02T17:45:00Z",
        "sección 1234, casilla 0567",
        "sha256 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        "afirmación b07-012 del lote 2026-10",
        "",
    ],
)
def test_no_confunde_claves_fechas_ni_huellas(texto: str) -> None:
    assert not contiene_dato_personal(texto)


def test_retira_cada_dato_y_conserva_lo_demas() -> None:
    texto = f"alta de {CURP_SINTETICA} con correo a@b.mx y tel 4921234567 en 32010"
    limpio = retirar_datos_personales(texto)
    assert limpio == f"alta de {MARCA} con correo {MARCA} y tel {MARCA} en 32010"
    assert not contiene_dato_personal(limpio)


def test_limpia_estructuras_anidadas_sin_tocar_llaves_ni_no_textos() -> None:
    entrada: dict[str, Any] = {
        "antes": {"nombre": "Campaña A", "contacto": "a@b.mx"},
        "lista": ["4921234567", 7, None, True, 3.5],
        "a@b.mx": "la llave no se toca",
    }
    salida = limpiar_estructura(entrada)
    assert salida == {
        "antes": {"nombre": "Campaña A", "contacto": MARCA},
        "lista": [MARCA, 7, None, True, 3.5],
        "a@b.mx": "la llave no se toca",
    }
    assert entrada["antes"]["contacto"] == "a@b.mx"  # no modifica la entrada


def test_limpia_tuplas_como_listas() -> None:
    assert limpiar_estructura(("a@b.mx", 1)) == [MARCA, 1]

"""Carpeta privada para las pruebas con datos reales (cierre de E8).

Las semillas con datos reales de actores no están en el repositorio: las pruebas que comparan contra el
prototipo o el paquete reales las leen de `VETA_PRIVADO_DIR` (montada en `/privado` por `compose.yaml`).
Sin ella, la prueba se omite, igual que sin `VETA_PROTOTIPO`.
"""

import os
from pathlib import Path

import pytest


def raiz_privada() -> Path:
    valor = os.environ.get("VETA_PRIVADO_DIR", "")
    ruta = Path(valor) if valor else None
    if ruta is None or not (ruta / "semillas" / "discurso").is_dir():
        pytest.skip("sin la carpeta privada (VETA_PRIVADO_DIR)")
    return ruta


def semillas_reales() -> Path:
    return raiz_privada() / "semillas" / "discurso"

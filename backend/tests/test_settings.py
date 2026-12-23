"""Unidad: lectura de variables de entorno y validación de secretos de la configuración `demo`."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.settings.base import env, env_lista
from config.settings.validacion import validar_secretos

CLAVE_VALIDA = "x" * 40


def test_env_devuelve_el_valor_o_el_defecto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VETA_PRUEBA", "valor")
    assert env("VETA_PRUEBA", "otro") == "valor"
    monkeypatch.delenv("VETA_PRUEBA")
    assert env("VETA_PRUEBA", "otro") == "otro"
    assert env("VETA_PRUEBA") == ""


@pytest.mark.parametrize(
    ("crudo", "esperado"),
    [
        ("localhost,127.0.0.1", ["localhost", "127.0.0.1"]),
        (" a , b ,", ["a", "b"]),
        ("", []),
        (",,", []),
    ],
)
def test_env_lista_separa_por_comas_y_limpia(
    monkeypatch: pytest.MonkeyPatch, crudo: str, esperado: list[str]
) -> None:
    monkeypatch.setenv("VETA_PRUEBA", crudo)
    assert env_lista("VETA_PRUEBA") == esperado


def test_env_lista_usa_el_defecto_si_no_existe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VETA_PRUEBA", raising=False)
    assert env_lista("VETA_PRUEBA", "a,b") == ["a", "b"]


def test_secretos_validos_pasan() -> None:
    validar_secretos(CLAVE_VALIDA, "contrasena")


@pytest.mark.parametrize("clave", ["", "corta", "x" * 39])
def test_clave_de_django_faltante_o_corta_detiene(clave: str) -> None:
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        validar_secretos(clave, "contrasena")


def test_contrasena_de_base_faltante_detiene() -> None:
    with pytest.raises(ImproperlyConfigured, match="contraseña"):
        validar_secretos(CLAVE_VALIDA, "")

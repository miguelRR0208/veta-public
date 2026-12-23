"""Integración: Django sirve la SPA compilada (ADR-003) en cualquier ruta que no sea de la API, del panel,
de estáticos ni de salud. Sin segundo factor verificado, manda al inicio de sesión del panel."""

from pathlib import Path
from typing import Any

import pytest
from django.test import Client

INDEX = "<!doctype html><title>VETA</title><div id=raiz></div>"


@pytest.fixture
def spa(tmp_path: Path, settings: Any) -> Path:
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    settings.VETA_SPA_DIR = tmp_path
    return tmp_path


@pytest.mark.parametrize("ruta", ["/", "/territorial", "/encuestas/tendencia"])
def test_usuario_verificado_recibe_la_spa_en_cualquier_ruta(
    cliente_verificado: Client, spa: Path, ruta: str
) -> None:
    r = cliente_verificado.get(ruta)
    assert r.status_code == 200
    assert r.content.decode() == INDEX
    assert r["Content-Type"].startswith("text/html")
    assert r["Cache-Control"] == "no-store"


@pytest.mark.django_db
def test_sin_sesion_manda_al_inicio_de_sesion_del_panel(client: Client, spa: Path) -> None:
    r = client.get("/territorial")
    assert r.status_code == 302
    assert r["Location"] == "/admin/login/?next=/territorial"


def test_sesion_sin_segundo_factor_tambien_va_al_inicio_de_sesion(
    client: Client, operador: tuple[Any, Any], spa: Path
) -> None:
    client.force_login(operador[0])
    assert client.get("/").status_code == 302


def test_sin_spa_compilada_responde_503_con_instrucciones(
    cliente_verificado: Client, tmp_path: Path, settings: Any
) -> None:
    settings.VETA_SPA_DIR = tmp_path / "no-existe"
    r = cliente_verificado.get("/")
    assert r.status_code == 503
    assert "pnpm" in r.content.decode()


@pytest.mark.django_db
def test_no_intercepta_api_panel_ni_salud(client: Client, spa: Path) -> None:
    assert client.get("/api/sesion").status_code == 401
    assert client.get("/salud").status_code == 200
    assert client.get("/admin/").status_code == 302
    assert client.get("/admin/")["Location"].startswith("/admin/login/")

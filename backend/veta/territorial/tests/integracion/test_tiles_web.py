"""Integración: la web sirve el mapa base del volumen `tiles` por rangos, solo con sesión verificada."""

from pathlib import Path
from typing import Any

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db(transaction=True)
CONTENIDO = bytes(range(256)) * 4  # 1024 bytes


@pytest.fixture
def tiles(tmp_path: Path, settings: Any) -> Path:
    settings.VETA_TILES_DIR = tmp_path
    base = tmp_path / "base"
    (base / "recursos" / "fuentes" / "Noto Sans Regular").mkdir(parents=True)
    (base / "vectorial.pmtiles").write_bytes(CONTENIDO)
    (base / "manifiesto.json").write_text('{"version": 1}', encoding="utf-8")
    (base / "recursos" / "fuentes" / "Noto Sans Regular" / "0-255.pbf").write_bytes(b"glifos")
    (base / ".trabajo").mkdir()
    (base / ".trabajo" / "a_medias.pmtiles").write_bytes(b"x")
    (base / "otro.py").write_text("print('no')", encoding="utf-8")
    (tmp_path.parent / "fuera.json").write_text("{}", encoding="utf-8")
    return tmp_path


def test_sin_segundo_factor_no_se_sirve(client: Client, catalogos: None, tiles: Path) -> None:
    assert client.get("/tiles/base/vectorial.pmtiles").status_code == 401


def test_archivo_completo(cliente_verificado: Client, tiles: Path) -> None:
    respuesta = cliente_verificado.get("/tiles/base/vectorial.pmtiles")
    assert respuesta.status_code == 200
    assert b"".join(respuesta.streaming_content) == CONTENIDO  # type: ignore[attr-defined]
    assert respuesta["Accept-Ranges"] == "bytes" and respuesta["ETag"]
    assert respuesta["Cache-Control"].startswith("private")


def test_por_rangos(cliente_verificado: Client, tiles: Path) -> None:
    respuesta = cliente_verificado.get("/tiles/base/vectorial.pmtiles", HTTP_RANGE="bytes=10-19")
    assert respuesta.status_code == 206
    assert respuesta.content == CONTENIDO[10:20]
    assert respuesta["Content-Range"] == "bytes 10-19/1024"
    assert respuesta["Content-Length"] == "10"


def test_rango_imposible(cliente_verificado: Client, tiles: Path) -> None:
    respuesta = cliente_verificado.get("/tiles/base/vectorial.pmtiles", HTTP_RANGE="bytes=5000-")
    assert respuesta.status_code == 416
    assert respuesta["Content-Range"] == "bytes */1024"


def test_sin_cambios_responde_304(cliente_verificado: Client, tiles: Path) -> None:
    etiqueta = cliente_verificado.get("/tiles/base/manifiesto.json")["ETag"]
    assert (
        cliente_verificado.get("/tiles/base/manifiesto.json", HTTP_IF_NONE_MATCH=etiqueta).status_code == 304
    )


def test_tipografia_con_espacios_en_la_ruta(cliente_verificado: Client, tiles: Path) -> None:
    respuesta = cliente_verificado.get("/tiles/base/recursos/fuentes/Noto%20Sans%20Regular/0-255.pbf")
    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "application/x-protobuf"


@pytest.mark.parametrize(
    "ruta",
    [
        "/tiles/base/no_existe.pmtiles",
        "/tiles/base/.trabajo/a_medias.pmtiles",
        "/tiles/base/otro.py",
        "/tiles/../fuera.json",
        "/tiles/base/%2e%2e/%2e%2e/fuera.json",
        "/tiles/base/recursos",
    ],
)
def test_lo_que_no_se_sirve(cliente_verificado: Client, tiles: Path, ruta: str) -> None:
    assert cliente_verificado.get(ruta).status_code == 404


def test_solo_lectura(cliente_verificado: Client, tiles: Path) -> None:
    assert cliente_verificado.post("/tiles/base/vectorial.pmtiles").status_code == 405
    assert cliente_verificado.head("/tiles/base/vectorial.pmtiles").status_code == 200

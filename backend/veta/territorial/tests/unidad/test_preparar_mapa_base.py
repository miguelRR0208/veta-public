"""Unidad: preparar el mapa base con herramientas falsas (sin red, sin GDAL ni pmtiles)."""

import hashlib
import io
import json
import tarfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from veta.territorial.aplicacion.preparar_mapa_base import (
    FaltaElRelieve,
    OpcionesMapaBase,
    preparar_mapa_base,
)
from veta.territorial.dominio import mapa_base as mb

CAJA = mb.Caja(-104.42, 21.04, -100.74, 25.13)
AHORA = datetime(2026, 11, 3, 18, 0, tzinfo=UTC)
RAIZ = "basemaps-assets-028c18f713baecad011301ff7a69acc39bcc2ae7"


def _tar(miembros: dict[str, bytes]) -> bytes:
    contenido = io.BytesIO()
    with tarfile.open(fileobj=contenido, mode="w:gz") as tar:
        for nombre, datos in miembros.items():
            info = tarfile.TarInfo(nombre)
            info.size = len(datos)
            tar.addfile(info, io.BytesIO(datos))
    return contenido.getvalue()


PAQUETE = _tar(
    {
        f"{RAIZ}/fonts/Noto Sans Regular/0-255.pbf": b"glifos",
        f"{RAIZ}/fonts/Noto Sans Devanagari Regular v1/0-255.pbf": b"no",
        f"{RAIZ}/fonts/OFL.txt": b"licencia",
        f"{RAIZ}/sprites/v4/light.json": b"{}",
        f"{RAIZ}/sprites/v4/light@2x.png": b"png",
        f"{RAIZ}/sprites/v4/black.json": b"no",
        f"{RAIZ}/README.md": b"no",
    }
)


def _build(fecha: str) -> dict[str, object]:
    """Una entrada de la lista pública de builds de Protomaps (`builds.json`)."""
    return dict(key=f"{fecha}.pmtiles")


class HerramientasFalsas:
    def __init__(self, paquete: bytes = PAQUETE) -> None:
        self.ordenes: list[list[str]] = []
        self.descargas: list[tuple[str, str | None]] = []
        self.paquete = paquete

    def ejecutar(self, orden: Sequence[str]) -> None:
        self.ordenes.append(list(orden))
        if orden[0] == "gdaladdo":  # escribe dentro del MBTiles que recibe
            return
        if orden[0] == "gdalbuildvrt":  # gdalbuildvrt destino fuentes...
            destino = Path(orden[1])
        else:
            destino = Path(orden[3] if list(orden[:2]) == ["pmtiles", "extract"] else orden[-1])
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(f"salida de {orden[0]}".encode())

    def descargar(self, url: str, destino: Path, sha256: str | None = None) -> None:
        self.descargas.append((url, sha256))
        destino.write_bytes(self.paquete)

    def leer_json(self, url: str) -> Any:
        return [_build("20261102"), _build("20261103")]


def _preparar(salida: Path, herramientas: HerramientasFalsas, **opciones: Any) -> dict[str, Any]:
    return preparar_mapa_base(CAJA, salida, OpcionesMapaBase(**opciones), herramientas, AHORA)


def test_genera_las_cuatro_capas_y_el_manifiesto(tmp_path: Path) -> None:
    herramientas = HerramientasFalsas()
    manifiesto = _preparar(tmp_path, herramientas, dem="/vsizip//datos/entrada/mapa_base/cem.zip/z.bil")
    assert set(manifiesto["capas"]) == set(mb.CAPAS)
    assert json.loads((tmp_path / "manifiesto.json").read_text(encoding="utf-8")) == manifiesto
    vectorial = manifiesto["capas"]["vectorial"]
    assert vectorial["origen"] == "https://build.protomaps.com/20261103.pmtiles"
    assert vectorial["sha256"] == hashlib.sha256(b"salida de pmtiles").hexdigest()
    assert vectorial["zoom_maximo"] == 15 and vectorial["atribucion"] == mb.RECURSOS["vectorial"].atribucion
    # La caja del manifiesto es la cobertura del vectorial y del satélite: todo el país (C-01, C-03).
    assert manifiesto["caja"] == [-118.6, 14.3, -86.5, 32.9]
    extraer = next(o for o in herramientas.ordenes if o[:2] == ["pmtiles", "extract"])
    assert "--bbox=-118.600000,14.300000,-86.500000,32.900000" in extraer
    # El relieve, en cambio, solo cubre las entidades con un margen de 0.1°.
    warp_relieve = next(o for o in herramientas.ordenes if o[0] == "gdalwarp" and "relieve.tif" in o[-2])
    assert warp_relieve[warp_relieve.index("-te") + 1 : warp_relieve.index("-te") + 5] == [
        "-104.520000",
        "20.940000",
        "-100.640000",
        "25.230000",
    ]
    assert manifiesto["generado"] == "2026-11-03T18:00:00+00:00"
    assert (tmp_path / "vectorial.pmtiles").is_file() and (tmp_path / "relieve.pmtiles").is_file()
    assert not (tmp_path / ".trabajo").exists()


def test_los_recursos_solo_traen_lo_que_usa_el_estilo(tmp_path: Path) -> None:
    herramientas = HerramientasFalsas()
    _preparar(tmp_path, herramientas, capas=("recursos",))
    recursos = tmp_path / "recursos"
    archivos = sorted(str(p.relative_to(recursos)) for p in recursos.rglob("*") if p.is_file())
    assert archivos == [
        "fuentes/Noto Sans Regular/0-255.pbf",
        "fuentes/OFL.txt",
        "iconos/light.json",
        "iconos/light@2x.png",
    ]
    assert herramientas.descargas == [(mb.RECURSOS_ESTILO, mb.RECURSOS_ESTILO_SHA256)]


def test_un_paquete_con_rutas_peligrosas_no_escribe_fuera(tmp_path: Path) -> None:
    malicioso = _tar({f"{RAIZ}/fonts/Noto Sans Regular/../../../../fuera.pbf": b"x"})
    with pytest.raises(tarfile.TarError):
        _preparar(tmp_path / "salida", HerramientasFalsas(malicioso), capas=("recursos",))
    assert not (tmp_path / "fuera.pbf").exists()


def test_una_capa_suelta_conserva_las_demas_en_el_manifiesto(tmp_path: Path) -> None:
    herramientas = HerramientasFalsas()
    _preparar(tmp_path, herramientas, capas=("vectorial",), build="20261101")
    manifiesto = _preparar(tmp_path, herramientas, capas=("satelite",))
    assert set(manifiesto["capas"]) == {"vectorial", "satelite"}
    assert manifiesto["capas"]["vectorial"]["origen"].endswith("20261101.pmtiles")
    assert manifiesto["capas"]["satelite"]["origen"] == " + ".join(mb.SATELITE_PAIS)
    # Los dos cuadrantes de NASA se juntan en un VRT antes de recortar.
    vrt = str(tmp_path / ".trabajo" / "satelite.vrt")
    assert ["gdalbuildvrt", vrt, *mb.SATELITE_PAIS] in herramientas.ordenes


def test_el_relieve_necesita_el_cem(tmp_path: Path) -> None:
    with pytest.raises(FaltaElRelieve, match="CEM"):
        _preparar(tmp_path, HerramientasFalsas(), capas=("relieve",))


def test_capa_desconocida(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="calles"):
        _preparar(tmp_path, HerramientasFalsas(), capas=("calles",))


def test_si_una_orden_falla_no_queda_nada_a_medias(tmp_path: Path) -> None:
    class Falla(HerramientasFalsas):
        def ejecutar(self, orden: Sequence[str]) -> None:
            if orden[0] == "gdaladdo":
                raise RuntimeError("gdaladdo falló")
            super().ejecutar(orden)

    (tmp_path / "satelite.pmtiles").write_bytes(b"anterior")
    with pytest.raises(RuntimeError, match="gdaladdo"):
        _preparar(tmp_path, Falla(), capas=("satelite",))
    assert (tmp_path / "satelite.pmtiles").read_bytes() == b"anterior"
    assert not (tmp_path / ".trabajo").exists()
    assert not (tmp_path / "manifiesto.json").exists()


def test_sin_cobertura_todo_se_recorta_a_las_entidades(tmp_path: Path) -> None:
    herramientas = HerramientasFalsas()
    manifiesto = _preparar(tmp_path, herramientas, capas=("vectorial",), cobertura=None, margen=1.0)
    assert manifiesto["caja"] == [-105.42, 20.04, -99.74, 26.13]


def test_el_relieve_usa_la_silueta(tmp_path: Path) -> None:
    herramientas = HerramientasFalsas()
    _preparar(tmp_path, herramientas, capas=("relieve",), dem="/c.tif", silueta="/s/silueta.geojson")
    warp = next(o for o in herramientas.ordenes if o[0] == "gdalwarp")
    assert warp[warp.index("-cutline") + 1] == "/s/silueta.geojson"

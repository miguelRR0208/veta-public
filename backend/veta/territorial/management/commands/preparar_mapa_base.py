"""Prepara el mapa base local en el volumen `tiles` (ADR-004, ADR-042). Necesita internet mientras corre.

Se corre en el trabajador (tiene GDAL, `pmtiles` y el volumen con escritura):

    docker compose -f compose.yaml -f compose.dev.yaml run --rm worker python manage.py preparar_mapa_base

El CEM del INEGI de la entidad se deja en `~/veta-entrada/mapa_base/` (subcarpeta: M-08 no la revisa) o se
indica con `--cem`. Puede ser un zip con un mosaico o con varias cartas, o el archivo de elevación suelto.

Por omisión el vectorial y la imagen satelital cubren todo el país (unos 2.7 GB a zoom 15) y el relieve solo
la silueta de las entidades; `--cobertura entidades` vuelve a la caja de las entidades más `--margen`.
"""

import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from veta.territorial.adaptadores.mapa_base.herramientas import HerramientasSistema, OrdenFallida
from veta.territorial.adaptadores.orm.mapa_base import caja_de_entidades, silueta_de_entidades
from veta.territorial.aplicacion.preparar_mapa_base import (
    FaltaElRelieve,
    OpcionesMapaBase,
    preparar_mapa_base,
)
from veta.territorial.dominio import mapa_base as mb

CARPETA_CEM = "mapa_base"


def fuentes_del_cem(ruta: Path) -> list[str]:
    """Rutas que GDAL puede abrir: las de dentro del zip o el archivo mismo."""
    if ruta.suffix.lower() == ".zip":
        with zipfile.ZipFile(ruta) as archivo:
            return [mb.ruta_gdal_en_zip(str(ruta), n) for n in mb.rasters_dem(archivo.namelist())]
    return [str(ruta)] if mb.rasters_dem([ruta.name]) else []


def buscar_cem(carpeta: Path) -> Path | None:
    candidatos = sorted(
        p
        for p in carpeta.glob("*")
        if p.is_file() and (p.suffix.lower() == ".zip" or mb.rasters_dem([p.name]))
    )
    if len(candidatos) > 1:
        raise CommandError(f"Hay {len(candidatos)} archivos en {carpeta}; deja solo el CEM o usa --cem")
    return candidatos[0] if candidatos else None


class Command(BaseCommand):
    help = "Recorta y genera el mapa base local (vectorial, relieve, satélite y recursos del estilo)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--capas", default=",".join(mb.CAPAS), help=f"Separadas por comas: {', '.join(mb.CAPAS)}"
        )
        parser.add_argument("--build", help="Build de Protomaps AAAAMMDD (por omisión, el más reciente)")
        parser.add_argument("--cem", type=Path, help="Zip o archivo del CEM del INEGI de la entidad")
        parser.add_argument(
            "--cobertura",
            choices=("pais", "entidades"),
            default="pais",
            help="Hasta dónde llegan el vectorial y el satélite: todo el país o la caja de las entidades",
        )
        parser.add_argument("--margen", type=float, default=0.1, help="Grados alrededor de las entidades")
        parser.add_argument("--zoom-vectorial", type=int, default=mb.ZOOM_MAXIMO_VECTORIAL)
        parser.add_argument("--zoom-relieve", type=int, default=12)
        parser.add_argument("--zoom-satelite", type=int, default=9)
        parser.add_argument("--salida", type=Path, default=Path(settings.VETA_TILES_DIR) / "base")

    def handle(self, *args: Any, **o: Any) -> None:
        capas = tuple(c.strip() for c in o["capas"].split(",") if c.strip())
        caja = caja_de_entidades(settings.VETA_ENTIDADES)
        if caja is None:
            raise CommandError(
                "Ninguna entidad configurada tiene geometría: carga primero el Marco Geoestadístico"
            )
        herramientas = HerramientasSistema()
        with tempfile.TemporaryDirectory(prefix="cem-") as temporal:
            dem, dem_origen = self._dem(capas, o["cem"], Path(temporal), herramientas)
            silueta = None
            if "relieve" in capas and (contorno := silueta_de_entidades(settings.VETA_ENTIDADES)) is not None:
                silueta = Path(temporal) / "silueta.geojson"
                silueta.write_text(contorno, encoding="utf-8")
            opciones = OpcionesMapaBase(
                capas=capas,
                build=o["build"],
                dem=dem,
                dem_origen=dem_origen,
                margen=o["margen"],
                cobertura=mb.CAJA_PAIS if o["cobertura"] == "pais" else None,
                silueta=None if silueta is None else str(silueta),
                zoom_vectorial=o["zoom_vectorial"],
                zoom_relieve=o["zoom_relieve"],
                zoom_satelite=o["zoom_satelite"],
            )
            try:
                manifiesto = preparar_mapa_base(caja, o["salida"], opciones, herramientas, datetime.now(UTC))
            except (FaltaElRelieve, OrdenFallida, ValueError, OSError) as error:
                raise CommandError(str(error)) from error
        for capa, datos in sorted(manifiesto["capas"].items()):
            self.stdout.write(
                f"  {capa}: {datos['bytes'] / 1e6:.1f} MB · {datos['sha256'][:12]}… · {datos['origen']}"
            )
        self.stdout.write(self.style.SUCCESS(f"Mapa base listo en {o['salida']}"))

    def _dem(
        self, capas: tuple[str, ...], cem: Path | None, temporal: Path, herramientas: HerramientasSistema
    ) -> tuple[str | None, str | None]:
        """Ruta del CEM que abre GDAL y cómo anotarlo en el manifiesto (nombre y huella del archivo)."""
        if "relieve" not in capas:
            return None, None
        ruta = cem or buscar_cem(Path(settings.VETA_ENTRADA_DIR) / CARPETA_CEM)
        if ruta is None or not ruta.is_file():
            raise CommandError(
                "Falta el CEM del INEGI: descárgalo (Zacatecas, 15 m) y déjalo en ~/veta-entrada/mapa_base/ "
                "o indícalo con --cem"
            )
        fuentes = fuentes_del_cem(ruta)
        if not fuentes:
            raise CommandError(f"No encontré archivos de elevación en {ruta.name}")
        origen = f"{ruta.name} ({len(fuentes)} archivo(s) de elevación)"
        if len(fuentes) == 1:
            return fuentes[0], origen
        mosaico = temporal / "cem.vrt"
        herramientas.ejecutar(mb.orden_mosaico(fuentes, str(mosaico)))
        return str(mosaico), origen

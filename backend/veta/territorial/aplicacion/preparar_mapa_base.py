"""Preparar el mapa base local (ADR-004, ADR-042): recortar, generar y describir las capas en `tiles`.

Todo se genera primero en `<salida>/.trabajo` y solo al final reemplaza lo publicado, de un jalón: si algo
falla, el mapa que ya había sigue igual y el manifiesto no cambia. El manifiesto (`manifiesto.json`) dice de
cada capa su archivo, huella SHA-256, tamaño, origen, fuente, licencia, crédito y zoom máximo; la SPA lo lee
para armar el estilo y mostrar los créditos (RT-02). Necesita internet solo mientras corre.

Cobertura (C-01 y C-03, 12 nov 2026): el vectorial y la imagen satelital cubren `cobertura` (por omisión, todo
el país); el relieve cubre solo las entidades, recortado a su silueta si se da. La caja del manifiesto es la
cobertura: la SPA no deja mover el mapa fuera de ella.
"""

import hashlib
import json
import os
import shutil
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from veta.territorial.dominio import mapa_base as mb

MANIFIESTO = "manifiesto.json"
TRABAJO = ".trabajo"
VERSION_MANIFIESTO = 1


class FaltaElRelieve(ValueError):
    """Se pidió el relieve sin decir dónde está el CEM del INEGI."""


class Herramientas(Protocol):
    def ejecutar(self, orden: Sequence[str]) -> None:
        """Corre la orden (lista de argumentos) y falla con un error si termina mal."""
        ...

    def descargar(self, url: str, destino: Path, sha256: str | None = None) -> None:
        """Descarga a `destino`; si se da la huella y no coincide, falla sin dejar el archivo."""
        ...

    def leer_json(self, url: str) -> Any: ...


@dataclass(frozen=True)
class OpcionesMapaBase:
    capas: tuple[str, ...] = mb.CAPAS
    build: str | None = None  # AAAAMMDD; vacío = el más reciente
    dem: str | None = None  # ruta que GDAL pueda abrir (p. ej. /vsizip/...) con el CEM de las entidades
    dem_origen: str | None = None  # cómo se anota en el manifiesto (el archivo que dio el operador)
    satelite: tuple[str, ...] = mb.SATELITE_PAIS  # rutas que GDAL abre; si son varias, se juntan en un VRT
    cobertura: mb.Caja | None = mb.CAJA_PAIS  # vectorial y satélite; vacío = la caja de las entidades
    silueta: str | None = None  # GeoJSON (en grados) con el contorno de las entidades: recorta el relieve
    margen: float = 0.1  # grados alrededor de las entidades (relieve y, sin cobertura, todo lo demás)
    zoom_vectorial: int = mb.ZOOM_MAXIMO_VECTORIAL
    zoom_relieve: int = 12
    zoom_satelite: int = 9


def _huella(ruta: Path) -> tuple[str, int]:
    suma = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            suma.update(bloque)
    return suma.hexdigest(), ruta.stat().st_size


def _destino_de_recurso(partes: tuple[str, ...]) -> PurePosixPath | None:
    """Dónde va cada archivo del paquete de Protomaps; vacío si el estilo no lo usa."""
    if (
        len(partes) == 3
        and partes[0] == "fonts"
        and partes[1] in mb.TIPOGRAFIAS
        and partes[2].endswith(".pbf")
    ):
        return PurePosixPath("fuentes", partes[1], partes[2])
    if partes == ("fonts", "OFL.txt"):
        return PurePosixPath("fuentes", "OFL.txt")
    if len(partes) == 3 and partes[:2] == ("sprites", "v4"):
        nombre = partes[2]
        base = nombre.rsplit(".", 1)[0].removesuffix("@2x")
        if base in mb.ICONOS and nombre.endswith((".json", ".png")):
            return PurePosixPath("iconos", nombre)
    return None


def _extraer_recursos(paquete: Path, destino: Path) -> int:
    """Copia solo tipografías, licencia e íconos del estilo. Nunca usa `extract`: cada archivo se escribe
    bajo `destino` por una ruta armada aquí, y una ruta con «..» o absoluta detiene todo."""
    total = 0
    with tarfile.open(paquete, mode="r:gz") as tar:
        for miembro in tar.getmembers():
            ruta = PurePosixPath(miembro.name)
            if ruta.is_absolute() or ".." in ruta.parts:
                raise tarfile.TarError(f"Ruta peligrosa en el paquete: {miembro.name[:120]}")
            if not miembro.isfile() or len(ruta.parts) < 2:
                continue
            relativo = _destino_de_recurso(ruta.parts[1:])
            if relativo is None:
                continue
            origen = tar.extractfile(miembro)
            if origen is None:
                continue
            salida = destino.joinpath(*relativo.parts)
            salida.parent.mkdir(parents=True, exist_ok=True)
            datos = origen.read()
            salida.write_bytes(datos)
            total += len(datos)
    return total


def _capa(capa: str, archivo: Path, origen: str, zoom: int | None) -> dict[str, Any]:
    sha256, tamano = _huella(archivo)
    recurso = mb.RECURSOS[capa]
    return {
        "archivo": recurso.archivo,
        "sha256": sha256,
        "bytes": tamano,
        "origen": origen,
        "fuente": recurso.fuente,
        "licencia": recurso.licencia,
        "atribucion": recurso.atribucion,
        "zoom_maximo": zoom,
    }


def _leer_manifiesto(salida: Path) -> dict[str, Any]:
    try:
        datos = json.loads((salida / MANIFIESTO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def _publicar(origen: Path, destino: Path, trabajo: Path) -> None:
    """Reemplaza `destino` por `origen` (mismo volumen: `os.replace` es atómico para archivos)."""
    if origen.is_dir():
        if destino.exists():
            anterior = trabajo / f"{destino.name}.anterior"
            os.replace(destino, anterior)
        os.replace(origen, destino)
    else:
        os.replace(origen, destino)


def preparar_mapa_base(
    caja: mb.Caja, salida: Path, opciones: OpcionesMapaBase, herramientas: Herramientas, ahora: datetime
) -> dict[str, Any]:
    desconocidas = [c for c in opciones.capas if c not in mb.CAPAS]
    if desconocidas:
        raise ValueError(f"Capas desconocidas: {', '.join(desconocidas)} (se esperan {', '.join(mb.CAPAS)})")
    if "relieve" in opciones.capas and not opciones.dem:
        raise FaltaElRelieve(
            "Para el relieve hace falta el CEM del INEGI de la entidad (descárgalo y pásalo con --cem)"
        )
    recorte = caja.con_margen(opciones.margen)
    cobertura = recorte if opciones.cobertura is None else mb.unir([opciones.cobertura, recorte])
    salida.mkdir(parents=True, exist_ok=True)
    trabajo = salida / TRABAJO
    shutil.rmtree(trabajo, ignore_errors=True)
    trabajo.mkdir()
    try:
        generadas: dict[str, dict[str, Any]] = {}
        listos: list[tuple[Path, Path]] = []
        if "vectorial" in opciones.capas:
            build = opciones.build or mb.ultimo_build(herramientas.leer_json(mb.LISTA_BUILDS))
            origen = mb.url_build(build)
            archivo = trabajo / "vectorial.pmtiles"
            herramientas.ejecutar(
                mb.orden_extraer_vectorial(origen, str(archivo), cobertura, opciones.zoom_vectorial)
            )
            generadas["vectorial"] = _capa("vectorial", archivo, origen, opciones.zoom_vectorial)
            listos.append((archivo, salida / mb.RECURSOS["vectorial"].archivo))
        if "relieve" in opciones.capas and opciones.dem:
            archivo = trabajo / "relieve.pmtiles"
            for orden in mb.ordenes_relieve(
                opciones.dem, str(trabajo), str(archivo), recorte, opciones.zoom_relieve, opciones.silueta
            ):
                herramientas.ejecutar(orden)
            generadas["relieve"] = _capa(
                "relieve", archivo, opciones.dem_origen or opciones.dem, opciones.zoom_relieve
            )
            listos.append((archivo, salida / mb.RECURSOS["relieve"].archivo))
        if "satelite" in opciones.capas:
            archivo = trabajo / "satelite.pmtiles"
            imagen = opciones.satelite[0]
            if len(opciones.satelite) > 1:
                imagen = str(trabajo / "satelite.vrt")
                herramientas.ejecutar(mb.orden_mosaico(opciones.satelite, imagen))
            for orden in mb.ordenes_satelite(
                imagen, str(trabajo), str(archivo), cobertura, opciones.zoom_satelite
            ):
                herramientas.ejecutar(orden)
            origen_satelite = " + ".join(opciones.satelite)
            generadas["satelite"] = _capa("satelite", archivo, origen_satelite, opciones.zoom_satelite)
            listos.append((archivo, salida / mb.RECURSOS["satelite"].archivo))
        if "recursos" in opciones.capas:
            paquete = trabajo / "recursos.tar.gz"
            herramientas.descargar(mb.RECURSOS_ESTILO, paquete, mb.RECURSOS_ESTILO_SHA256)
            carpeta = trabajo / "recursos"
            tamano = _extraer_recursos(paquete, carpeta)
            recurso = mb.RECURSOS["recursos"]
            generadas["recursos"] = {
                **_capa("recursos", paquete, mb.RECURSOS_ESTILO, None),
                "archivo": recurso.archivo,
                "bytes": tamano,
            }
            listos.append((carpeta, salida / recurso.archivo))
        # Todo salió bien: se publica de un jalón y al final el manifiesto.
        for origen_listo, destino in listos:
            _publicar(origen_listo, destino, trabajo)
        anterior = _leer_manifiesto(salida)
        previas = anterior.get("capas")
        capas_previas: dict[str, Any] = previas if isinstance(previas, dict) else {}
        manifiesto = {
            "version": VERSION_MANIFIESTO,
            "generado": ahora.isoformat(),
            "caja": [cobertura.oeste, cobertura.sur, cobertura.este, cobertura.norte],
            "capas": {**capas_previas, **generadas},
        }
        temporal = trabajo / MANIFIESTO
        temporal.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, salida / MANIFIESTO)
        return manifiesto
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)

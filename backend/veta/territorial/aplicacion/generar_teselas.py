"""Caso de uso: generar las teselas PMTiles de E7 (E7, Sesión 3, ADR-004, RT-16).

Lee las geometrías de una versión, escribe un GeoJSON con solo las propiedades permitidas
de la capa, ejecuta Tippecanoe en el worker y publica la tesela en el directorio de teselas
con su huella en el manifiesto de capas. El linaje apunta a la versión de origen. Sin
geometrías no se publica una capa vacía: se detiene en voz alta. El GeoJSON queda en la
carpeta de trabajo para poder revisarlo después (igual que el mapa base deja su trabajo).
"""

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from veta.territorial.dominio.teselas import (
    MANIFIESTO_CAPAS,
    capa,
    filtrar_propiedades,
    manifiesto_capa,
    orden_tippecanoe,
)


@dataclass(frozen=True)
class CapaGenerada:
    capa: str
    archivo: str
    sha256: str
    tamano: int
    origen: str
    version_id: int


class TeselasImposibles(Exception):
    """Las teselas no se pueden generar (capa desconocida, sin geometrías, sin fuente)."""


class RepositorioTeselas(Protocol):
    def localidades_de_version(self, version_id: int) -> list[dict[str, Any]]: ...
    def cobertura_de_version(self, version_id: int) -> list[dict[str, Any]]: ...
    def red_carretera_de_version(self, version_id: int) -> list[dict[str, Any]]: ...


class HerramientasTeselas(Protocol):
    def ejecutar(self, orden: list[str]) -> None: ...


_LECTORES = {
    "localidades": "localidades_de_version",
    "cobertura_movil": "cobertura_de_version",
    "red_carretera": "red_carretera_de_version",
}

_ORIGENES = {
    "localidades": "ITER 2020 (versión {version_id})",
    "cobertura_movil": "CRT cobertura móvil (versión {version_id})",
    "red_carretera": "Red Nacional de Caminos 2025 (versión {version_id})",
}


def _huella(ruta: Path) -> tuple[str, int]:
    suma = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            suma.update(bloque)
    return suma.hexdigest(), ruta.stat().st_size


def generar_teselas(
    capa_nombre: str,
    version_id: int,
    *,
    repo: RepositorioTeselas,
    herramientas: HerramientasTeselas,
    salida: Path,
    trabajo: Path,
    registrar_linaje=None,
) -> CapaGenerada:
    """Genera la tesela de una capa para una versión y la publica en el directorio de teselas."""
    try:
        especificacion = capa(capa_nombre)
    except ValueError as error:
        raise TeselasImposibles(str(error)) from error
    lector = getattr(repo, _LECTORES[capa_nombre])
    geometrias = lector(version_id)
    if not geometrias:
        raise TeselasImposibles(
            f"la capa {capa_nombre} está sin geometrías en la versión {version_id}: "
            "sin fuente cargada no se publica una capa vacía"
        )
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(g["geojson"]),
                "properties": filtrar_propiedades(capa_nombre, g["propiedades"]),
            }
            for g in geometrias
        ],
    }
    trabajo.mkdir(parents=True, exist_ok=True)
    salida.mkdir(parents=True, exist_ok=True)
    temporal = trabajo / f"{capa_nombre}.geojson"
    destino = salida / especificacion.archivo
    temporal.write_text(json.dumps(geojson, ensure_ascii=False), encoding="utf-8")
    # Tippecanoe escribe en un archivo parcial junto al destino; solo si termina bien reemplaza al
    # anterior. Así una falla a medias no deja una tesela rota ni pisa la que estaba publicada.
    parcial = destino.with_name(f"{destino.stem}.parcial{destino.suffix}")
    try:
        herramientas.ejecutar(orden_tippecanoe(str(temporal), str(parcial), especificacion))
        sha256, tamano = _huella(parcial)
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)
    origen = _ORIGENES[capa_nombre].format(version_id=version_id)
    generada = CapaGenerada(
        capa=capa_nombre,
        archivo=especificacion.archivo,
        sha256=sha256,
        tamano=tamano,
        origen=origen,
        version_id=version_id,
    )
    actualizar_manifiesto_capas(salida, generada)
    if registrar_linaje is not None:
        registrar_linaje(f"tiles.{capa_nombre}", version_id, [version_id])
    return generada


def actualizar_manifiesto_capas(salida: Path, generada: CapaGenerada) -> dict:
    """Actualiza el manifiesto de capas con una tesela, sin borrar las demás."""
    ruta = salida / MANIFIESTO_CAPAS
    manifiesto: dict[str, Any] = {"version": 1, "capas": {}}
    if ruta.exists():
        manifiesto = json.loads(ruta.read_text(encoding="utf-8"))
    manifiesto.setdefault("capas", {})[generada.capa] = manifiesto_capa(
        capa(generada.capa),
        sha256=generada.sha256,
        tamano=generada.tamano,
        origen=generada.origen,
        version_id=generada.version_id,
    )
    _escribir_manifiesto(ruta, manifiesto)
    return manifiesto


def _escribir_manifiesto(ruta: Path, manifiesto: dict[str, Any]) -> None:
    """Escribe el manifiesto completo o no lo toca: archivo temporal y reemplazo."""
    temporal = ruta.with_name(f"{ruta.name}.parcial")
    temporal.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, ruta)


def retirar_tesela(
    capa_nombre: str,
    version_id: int,
    *,
    salida: Path,
    quitar_linaje=None,
) -> bool:
    """Borra la tesela de una capa y su entrada del manifiesto, si es de esa versión (RT-16).

    Devuelve False si no hay nada que retirar (otra versión o sin manifiesto): el retiro de la
    fuente no se detiene por una tesela que ya no está.
    """
    ruta = salida / MANIFIESTO_CAPAS
    if not ruta.exists():
        return False
    manifiesto: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
    entrada = manifiesto.get("capas", {}).get(capa_nombre)
    if entrada is None or entrada.get("version_id") != version_id:
        return False
    (salida / entrada["archivo"]).unlink(missing_ok=True)
    del manifiesto["capas"][capa_nombre]
    _escribir_manifiesto(ruta, manifiesto)
    if quitar_linaje is not None:
        quitar_linaje(f"tiles.{capa_nombre}", [version_id])
    return True

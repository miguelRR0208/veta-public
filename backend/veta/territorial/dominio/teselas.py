"""Dominio: teselas PMTiles de E7 (E7, Sesión 3, ADR-004, RT-16).

Las tres capas del plan: localidades, cobertura móvil y red carretera. Cada capa dice su
archivo, sus zooms y de qué fuente sale; la generación la hace Tippecanoe en el worker, con
una orden que es una lista de argumentos (igual que el mapa base: nunca una línea de shell).
Las propiedades de cada capa son solo agregados públicos: nunca un nombre, un domicilio ni
un contacto (R4). El manifiesto de capas registra cada tesela con su huella y su origen.
"""

from dataclasses import dataclass
from typing import Any

MANIFIESTO_CAPAS = "manifiesto_capas.json"
ZOOM_MAXIMO_PERMITIDO = 14  # el mismo tope del mapa base

PROPIEDADES_PERMITIDAS = {
    "localidades": ("cvegeo", "nombre", "municipio", "ambito", "poblacion_2020"),
    "cobertura_movil": ("clave_origen", "operador", "tecnologia"),
    "red_carretera": ("clave_origen", "nombre", "tipo"),
}


@dataclass(frozen=True)
class EspecificacionCapa:
    capa: str
    archivo: str
    zoom_minimo: int
    zoom_maximo: int
    fuente: str
    licencia: str


CAPAS = {
    "localidades": EspecificacionCapa(
        capa="localidades",
        archivo="localidades.pmtiles",
        zoom_minimo=5,
        zoom_maximo=12,
        fuente="INEGI, ITER 2020",
        licencia="Libre uso, citando la fuente (INEGI)",
    ),
    "cobertura_movil": EspecificacionCapa(
        capa="cobertura_movil",
        archivo="cobertura_movil.pmtiles",
        zoom_minimo=5,
        zoom_maximo=10,
        fuente="CRT, cobertura móvil",
        licencia="por_verificar",
    ),
    "red_carretera": EspecificacionCapa(
        capa="red_carretera",
        archivo="red_carretera.pmtiles",
        zoom_minimo=5,
        zoom_maximo=12,
        fuente="SICT, Red Nacional de Caminos 2025",
        licencia="por_verificar",
    ),
}


def capa(nombre: str) -> EspecificacionCapa:
    """La especificación de una capa, o se detiene si no existe."""
    try:
        return CAPAS[nombre]
    except KeyError:
        raise ValueError(f"capa de teselas desconocida: «{nombre}»") from None


def orden_tippecanoe(geojson: str, destino: str, especificacion: EspecificacionCapa) -> list[str]:
    """La orden de Tippecanoe para una capa, como lista de argumentos (nunca shell)."""
    if especificacion.zoom_maximo > ZOOM_MAXIMO_PERMITIDO:
        raise ValueError(
            f"la capa {especificacion.capa} pide zoom {especificacion.zoom_maximo}: "
            f"el máximo es {ZOOM_MAXIMO_PERMITIDO}"
        )
    return [
        "tippecanoe",
        "-o",
        destino,
        "--force",
        "-l",
        especificacion.capa,
        f"--minimum-zoom={especificacion.zoom_minimo}",
        f"--maximum-zoom={especificacion.zoom_maximo}",
        "--drop-densest-as-needed",
        geojson,
    ]


def filtrar_propiedades(capa_nombre: str, propiedades: dict[str, Any]) -> dict[str, Any]:
    """Solo las propiedades permitidas de la capa; el resto (R4) no sale en la tesela."""
    permitidas = PROPIEDADES_PERMITIDAS.get(capa_nombre)
    if permitidas is None:
        raise ValueError(f"capa de teselas desconocida: «{capa_nombre}»")
    return {k: v for k, v in propiedades.items() if k in permitidas}


def manifiesto_capa(
    especificacion: EspecificacionCapa,
    *,
    sha256: str,
    tamano: int,
    origen: str,
    version_id: int,
) -> dict[str, str | int]:
    """La entrada de una capa en el manifiesto, con su huella y su origen (RT-16)."""
    return {
        "archivo": especificacion.archivo,
        "sha256": sha256,
        "bytes": tamano,
        "origen": origen,
        "fuente": especificacion.fuente,
        "licencia": especificacion.licencia,
        "version_id": version_id,
    }

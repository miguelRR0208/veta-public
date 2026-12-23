"""Mapa base local (ADR-004, ADR-042): qué capas lleva, de dónde salen y con qué órdenes se generan.

Tres capas, guardadas en el volumen `tiles` para trabajar sin internet:

- `vectorial`: recorte del build diario de Protomaps (datos de OpenStreetMap) hasta el zoom 15, de todo el
  país (C-01 y C-03, 12 nov 2026: con solo la caja de las entidades quedaban franjas grises en pantallas
  anchas).
- `relieve`: sombreado calculado con GDAL desde el Continuo de Elevaciones Mexicano (CEM 3.0) del INEGI,
  recortado a la silueta de las entidades configuradas (no a una caja).
- `satelite`: Blue Marble Next Generation de NASA (500 m, julio de 2004), de todo el país (dos cuadrantes).

Más los `recursos` del estilo: tipografías Noto Sans e íconos de Protomaps. Aquí solo hay datos y órdenes
(listas de argumentos, nunca una línea de shell); ejecutarlas es trabajo de los adaptadores.
"""

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

LATITUD_MAXIMA = 85.0511  # límite de Web Mercator
DECIMALES = 6
ZOOM_MAXIMO_VECTORIAL = 15  # el build de Protomaps llega al 15
ZOOM_MINIMO_RASTER = 5  # vista nacional; de ahí para abajo no aporta
RADIO_TIERRA = 6378137.0
METROS_POR_GRADO = 111120  # escala de gdaldem para datos en grados

BUILDS = "https://build.protomaps.com"
LISTA_BUILDS = "https://build-metadata.protomaps.dev/builds.json"
_BMNG = "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-base/july/"
SATELITE_NASA = _BMNG + "world.200407.3x21600x21600.A1_geo.tif"  # de 180° a 90° oeste, de 0° a 90° norte
SATELITE_NASA_B1 = _BMNG + "world.200407.3x21600x21600.B1_geo.tif"  # de 90° oeste a 0°: Yucatán
SATELITE_PAIS = ("/vsicurl/" + SATELITE_NASA, "/vsicurl/" + SATELITE_NASA_B1)
RECURSOS_ESTILO = (
    "https://codeload.github.com/protomaps/basemaps-assets/tar.gz/028c18f713baecad011301ff7a69acc39bcc2ae7"
)
RECURSOS_ESTILO_SHA256 = "57e40e8c512bd8042d0a3a251f19d0d1c8523ad963c666c3c6643bada4dc92d0"
TIPOGRAFIAS = ("Noto Sans Regular", "Noto Sans Medium", "Noto Sans Italic")
ICONOS = ("light", "dark")


@dataclass(frozen=True)
class Caja:
    """Caja envolvente en grados (EPSG:4326)."""

    oeste: float
    sur: float
    este: float
    norte: float

    def __post_init__(self) -> None:
        if self.oeste >= self.este:
            raise ValueError(
                f"Caja inválida: el oeste ({self.oeste}) debe ser menor que el este ({self.este})"
            )
        if self.sur >= self.norte:
            raise ValueError(f"Caja inválida: el sur ({self.sur}) debe ser menor que el norte ({self.norte})")

    def con_margen(self, grados: float) -> "Caja":
        return Caja(
            oeste=round(max(self.oeste - grados, -180.0), DECIMALES),
            sur=round(max(self.sur - grados, -LATITUD_MAXIMA), DECIMALES),
            este=round(min(self.este + grados, 180.0), DECIMALES),
            norte=round(min(self.norte + grados, LATITUD_MAXIMA), DECIMALES),
        )

    def como_texto(self) -> str:
        return ",".join(f"{v:.{DECIMALES}f}" for v in (self.oeste, self.sur, self.este, self.norte))

    @property
    def latitud_central(self) -> float:
        return (self.sur + self.norte) / 2


# Todo México con algo de margen (incluye la franja fronteriza de los países vecinos): cobertura del mapa
# vectorial y de la imagen satelital, y límite hasta donde se puede mover el mapa en la SPA.
CAJA_PAIS = Caja(oeste=-118.6, sur=14.3, este=-86.5, norte=32.9)


def unir(cajas: Iterable[Caja]) -> Caja:
    lista = list(cajas)
    if not lista:
        raise ValueError("No hay ninguna caja que unir (¿están cargadas las geometrías de las entidades?)")
    return Caja(
        oeste=min(c.oeste for c in lista),
        sur=min(c.sur for c in lista),
        este=max(c.este for c in lista),
        norte=max(c.norte for c in lista),
    )


def _f(valor: float) -> str:
    return f"{valor:.{DECIMALES}f}"


def resolucion_mercator(zoom: int) -> float:
    """Metros por píxel de Web Mercator en el ecuador, con teselas de 256 píxeles."""
    if zoom < 0:
        raise ValueError(f"El zoom no puede ser negativo ({zoom})")
    return float(2 * math.pi * RADIO_TIERRA / (256 * 2**zoom))


def factores_vistas(zoom_maximo: int, zoom_minimo: int) -> list[str]:
    """Factores de gdaladdo para tener del zoom máximo al mínimo (uno por nivel)."""
    return [str(2**n) for n in range(1, zoom_maximo - zoom_minimo + 1)]


def _validar_zoom(zoom: int, minimo: int, maximo: int, capa: str) -> None:
    if not minimo <= zoom <= maximo:
        raise ValueError(f"El zoom máximo de {capa} debe estar entre {minimo} y {maximo} (llegó {zoom})")


def url_build(fecha: str) -> str:
    if not re.fullmatch(r"\d{8}", fecha):
        raise ValueError(f"El build de Protomaps se nombra AAAAMMDD (llegó «{fecha}»)")
    return f"{BUILDS}/{fecha}.pmtiles"


def ultimo_build(builds: Sequence[Mapping[str, object]]) -> str:
    """El build más reciente de la lista pública de Protomaps (`builds.json`)."""
    fechas = [
        clave[:8]
        for b in builds
        if isinstance(clave := b.get("key"), str) and re.fullmatch(r"\d{8}\.pmtiles", clave)
    ]
    if not fechas:
        raise ValueError("La lista de Protomaps no trae ningún build")
    return max(fechas)


EXTENSIONES_DEM = (".tif", ".tiff", ".bil", ".img", ".asc")


def rasters_dem(nombres: Iterable[str]) -> list[str]:
    """Los archivos de elevación dentro de lo que se descargó del INEGI (un mosaico o varias cartas)."""
    return sorted(n for n in nombres if n.lower().endswith(EXTENSIONES_DEM) and not n.endswith("/"))


def ruta_gdal_en_zip(zip_: str, interno: str) -> str:
    return f"/vsizip/{zip_}/{interno}"


def orden_mosaico(fuentes: Sequence[str], destino: str) -> list[str]:
    """Varias cartas del CEM en un mosaico virtual (un VRT: solo describe, no copia los datos)."""
    if not fuentes:
        raise ValueError("No hay ningún archivo de elevación que juntar")
    return ["gdalbuildvrt", destino, *fuentes]


# --------------------------------------------------------------------------------------------- órdenes


def orden_extraer_vectorial(origen: str, destino: str, caja: Caja, zoom_maximo: int) -> list[str]:
    _validar_zoom(zoom_maximo, 0, ZOOM_MAXIMO_VECTORIAL, "la capa vectorial")
    return ["pmtiles", "extract", origen, destino, f"--bbox={caja.como_texto()}", f"--maxzoom={zoom_maximo}"]


def _a_pmtiles(
    trabajo: str, nombre: str, destino: str, zoom_maximo: int, formato: list[str]
) -> list[list[str]]:
    mbtiles = f"{trabajo}/{nombre}.mbtiles"
    return [
        ["gdal_translate", "-of", "MBTILES", *formato, f"{trabajo}/{nombre}_3857.tif", mbtiles],
        ["gdaladdo", "-r", "average", mbtiles, *factores_vistas(zoom_maximo, ZOOM_MINIMO_RASTER)],
        ["pmtiles", "convert", mbtiles, destino],
    ]


def _warp(
    origen: str, destino: str, caja: Caja, zoom_maximo: int, remuestreo: str, silueta: str | None = None
) -> list[str]:
    """A Web Mercator dentro de la caja; con `silueta` (GeoJSON en grados), lo de fuera queda transparente."""
    resolucion = f"{resolucion_mercator(zoom_maximo):.10f}"
    recorte = [] if silueta is None else ["-cutline", silueta]
    return [
        "gdalwarp", "-overwrite", "-t_srs", "EPSG:3857", "-te_srs", "EPSG:4326",
        "-te", _f(caja.oeste), _f(caja.sur), _f(caja.este), _f(caja.norte),
        "-tr", resolucion, resolucion, "-r", remuestreo, *recorte, "-dstalpha", origen, destino,
    ]  # fmt: skip


def _recortar(origen: str, destino: str, caja: Caja) -> list[str]:
    """Solo la caja del raster, en su proyección (GDAL lee por bloques lo necesario)."""
    return [
        "gdal_translate", "-of", "GTiff", "-projwin_srs", "EPSG:4326",
        "-projwin", _f(caja.oeste), _f(caja.norte), _f(caja.este), _f(caja.sur), origen, destino,
    ]  # fmt: skip


def ordenes_relieve(
    dem: str, trabajo: str, destino: str, caja: Caja, zoom_maximo: int = 12, silueta: str | None = None
) -> list[list[str]]:
    """Recorte del CEM a la caja → sombreado multidireccional (en grados) → Web Mercator con transparencia,
    recortado a la silueta de las entidades si se da → MBTiles → PMTiles.

    El CEM nacional pesa 7 GB: se recorta antes de sombrear para no calcular el sombreado de todo el país."""
    _validar_zoom(zoom_maximo, ZOOM_MINIMO_RASTER, 14, "el relieve")
    cem = f"{trabajo}/cem_recorte.tif"
    sombra = f"{trabajo}/relieve.tif"
    return [
        _recortar(dem, cem, caja),
        [
            "gdaldem",
            "hillshade",
            "-multidirectional",
            "-compute_edges",
            "-s",
            str(METROS_POR_GRADO),
            cem,
            sombra,
        ],
        _warp(sombra, f"{trabajo}/relieve_3857.tif", caja, zoom_maximo, "bilinear", silueta),
        *_a_pmtiles(
            trabajo, "relieve", destino, zoom_maximo, ["-co", "TILE_FORMAT=WEBP", "-co", "QUALITY=80"]
        ),
    ]


def ordenes_satelite(
    origen: str, trabajo: str, destino: str, caja: Caja, zoom_maximo: int = 9
) -> list[list[str]]:
    """Recorte de la imagen (GDAL lee por rangos solo lo necesario) → Web Mercator → MBTiles → PMTiles."""
    _validar_zoom(zoom_maximo, ZOOM_MINIMO_RASTER, 10, "la imagen satelital")
    recorte = f"{trabajo}/satelite_4326.tif"
    return [
        _recortar(origen, recorte, caja),
        _warp(recorte, f"{trabajo}/satelite_3857.tif", caja, zoom_maximo, "cubic"),
        *_a_pmtiles(
            trabajo, "satelite", destino, zoom_maximo, ["-co", "TILE_FORMAT=JPEG", "-co", "QUALITY=85"]
        ),
    ]


# -------------------------------------------------------------------------------------- fuentes y créditos


@dataclass(frozen=True)
class Recurso:
    archivo: str
    fuente: str
    licencia: str
    atribucion: str


CAPAS = ("vectorial", "relieve", "satelite", "recursos")

RECURSOS: dict[str, Recurso] = {
    "vectorial": Recurso(
        archivo="vectorial.pmtiles",
        fuente="Protomaps, build diario del mapa base (datos de OpenStreetMap)",
        licencia="ODbL 1.0 (datos de OpenStreetMap); esquema de Protomaps",
        atribucion="© colaboradores de OpenStreetMap · Protomaps",
    ),
    "relieve": Recurso(
        archivo="relieve.pmtiles",
        fuente="INEGI, Continuo de Elevaciones Mexicano 3.0 (CEM)",
        licencia="Términos de libre uso de la información del INEGI",
        atribucion="Relieve: INEGI, Continuo de Elevaciones Mexicano",
    ),
    "satelite": Recurso(
        archivo="satelite.pmtiles",
        fuente="NASA Earth Observatory, Blue Marble: Next Generation (julio de 2004, 500 m)",
        licencia="Uso libre con crédito, según la página de NASA (sin licencia formal publicada)",
        atribucion="Imagen: NASA Earth Observatory (Blue Marble: Next Generation)",
    ),
    "recursos": Recurso(
        archivo="recursos",
        fuente="Protomaps basemaps-assets (tipografías Noto Sans e íconos)",
        licencia="SIL Open Font License 1.1 (tipografías); MIT (íconos)",
        atribucion="Tipografías Noto Sans (OFL)",
    ),
}

/**
 * Los dos estilos del mapa base (ADR-042), como en el mapa de la CRT, que se alternan con un botón:
 *
 * - «verde»: mapa vectorial de Protomaps en su versión clara (tierra y vegetación en verdes, agua turquesa),
 *   con el relieve sombreado del INEGI debajo del agua y de las calles.
 * - «real»: la imagen satelital de NASA con el relieve encima y solo los nombres de lugares y cuerpos de agua.
 *
 * Todo sale del volumen `tiles` por la misma web (sin internet). Las etiquetas van en español. Cada fuente
 * lleva su crédito, tomado del manifiesto y escapado (el manifiesto es un dato).
 */
import { layers, namedFlavor } from "@protomaps/basemaps"
import type { LayerSpecification, SourceSpecification, StyleSpecification } from "maplibre-gl"

import { type CapaMapaBase, type ManifiestoMapaBase, RUTA_MAPA_BASE } from "./manifiesto"

export type TipoMapaBase = "verde" | "real"

const IDIOMA = "es"
const FONDO_REAL = "#0B1E2D" // océano profundo, cercano al de la imagen de NASA
const OPACIDAD_RELIEVE: Record<TipoMapaBase, number> = { verde: 0.35, real: 0.25 }
const ETIQUETAS_SOBRE_SATELITE = /^(places_|water_label|earth_label)/

const CAPAS_REQUERIDAS: Record<TipoMapaBase, ("vectorial" | "satelite")[]> = {
  verde: ["vectorial"],
  real: ["satelite", "vectorial"],
}

export function tiposDisponibles(manifiesto: ManifiestoMapaBase): TipoMapaBase[] {
  return (["verde", "real"] as const).filter((tipo) =>
    CAPAS_REQUERIDAS[tipo].every((capa) => manifiesto.capas[capa] !== undefined),
  )
}

function escapar(texto: string): string {
  return texto.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)
}

function pmtiles(origen: string, capa: CapaMapaBase): string {
  return `pmtiles://${origen}${RUTA_MAPA_BASE}/${capa.archivo}`
}

function fuenteRaster(origen: string, capa: CapaMapaBase): SourceSpecification {
  return { type: "raster", url: pmtiles(origen, capa), tileSize: 256, attribution: escapar(capa.atribucion) }
}

function capaRelieve(tipo: TipoMapaBase): LayerSpecification {
  return {
    id: "relieve",
    type: "raster",
    source: "relieve",
    paint: { "raster-opacity": OPACIDAD_RELIEVE[tipo], "raster-resampling": "linear" },
  }
}

export function estiloMapaBase(tipo: TipoMapaBase, manifiesto: ManifiestoMapaBase, origen: string): StyleSpecification {
  const { vectorial, relieve, satelite } = manifiesto.capas
  if (vectorial === undefined) throw new Error("El mapa base no tiene la capa vectorial")
  if (tipo === "real" && satelite === undefined) throw new Error("El mapa base no tiene la capa satelite")

  const sources: Record<string, SourceSpecification> = {
    protomaps: { type: "vector", url: pmtiles(origen, vectorial), attribution: escapar(vectorial.atribucion) },
  }
  if (relieve !== undefined) sources.relieve = fuenteRaster(origen, relieve)

  let capas: LayerSpecification[]
  if (tipo === "verde") {
    // Fuera de las teselas extraídas MapLibre solo pinta el fondo, que en Protomaps es gris (C-03): se pinta
    // del color de la tierra para que no se noten franjas al explorar más allá de la cobertura.
    const sabor = namedFlavor("light")
    const base = layers("protomaps", { ...sabor, background: sabor.earth }, { lang: IDIOMA }) as LayerSpecification[]
    const agua = base.findIndex((c) => c.id === "water")
    capas = relieve === undefined || agua < 0 ? base : [...base.slice(0, agua), capaRelieve(tipo), ...base.slice(agua)]
  } else {
    sources.satelite = fuenteRaster(origen, satelite as CapaMapaBase)
    const etiquetas = (
      layers("protomaps", namedFlavor("dark"), { labelsOnly: true, lang: IDIOMA }) as LayerSpecification[]
    ).filter((c) => ETIQUETAS_SOBRE_SATELITE.test(c.id))
    capas = [
      { id: "fondo", type: "background", paint: { "background-color": FONDO_REAL } },
      { id: "satelite", type: "raster", source: "satelite", paint: { "raster-resampling": "linear" } },
      ...(relieve === undefined ? [] : [capaRelieve(tipo)]),
      ...etiquetas,
    ]
  }

  return {
    version: 8,
    glyphs: `${origen}${RUTA_MAPA_BASE}/recursos/fuentes/{fontstack}/{range}.pbf`,
    sprite: `${origen}${RUTA_MAPA_BASE}/recursos/iconos/${tipo === "verde" ? "light" : "dark"}`,
    sources,
    layers: capas,
  }
}

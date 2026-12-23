/**
 * Geometría del minimapa de «Mi estado»: pasa el GeoJSON de `/api/mapa/municipios` (EPSG:4326) a trazos SVG.
 * Proyección equirectangular corregida por la latitud media: suficiente a escala estatal y sin MapLibre
 * (no hace falta mapa base). Los quintiles no se calculan aquí: llegan en `clase` desde el servidor, con la
 * misma regla del mapa grande.
 */
import type { MapaPoblacion } from "./datos"

export interface Trazo {
  cvegeo: string
  nombre: string
  valor: number | null
  clase: number | null
  d: string
}

export interface Minimapa {
  ancho: number
  alto: number
  trazos: Trazo[]
}

type Anillo = number[][]

function anillos(geometria: { type?: unknown; coordinates?: unknown }): Anillo[] {
  if (geometria.type === "Polygon") return geometria.coordinates as Anillo[]
  if (geometria.type === "MultiPolygon") return (geometria.coordinates as Anillo[][]).flat()
  return []
}

export function proyectar(mapa: MapaPoblacion, ancho = 1000): Minimapa {
  const porMunicipio = mapa.features.map((f) => ({ f, anillos: anillos(f.geometry) }))
  const puntos = porMunicipio.flatMap((m) => m.anillos.flat())
  if (puntos.length === 0) return { ancho, alto: ancho, trazos: [] }
  const lons = puntos.map((p) => p[0] ?? 0)
  const lats = puntos.map((p) => p[1] ?? 0)
  const [oeste, este, sur, norte] = [Math.min(...lons), Math.max(...lons), Math.min(...lats), Math.max(...lats)]
  const k = Math.cos((((sur + norte) / 2) * Math.PI) / 180)
  const escala = ancho / ((este - oeste) * k || 1)
  const alto = Math.max(1, Math.round((norte - sur) * escala))
  const x = (lon: number) => Math.round((lon - oeste) * k * escala)
  const y = (lat: number) => Math.round((norte - lat) * escala)
  const trazos = porMunicipio.map(({ f, anillos: as }) => {
    const valor = f.properties.valor === null || f.properties.valor === undefined ? null : Number(f.properties.valor)
    return {
      cvegeo: f.properties.cvegeo,
      nombre: f.properties.nombre,
      valor: valor !== null && Number.isFinite(valor) ? valor : null,
      clase: f.properties.clase ?? null,
      d: as.map((a) => `M${a.map((p) => `${x(p[0] ?? 0)} ${y(p[1] ?? 0)}`).join("L")}Z`).join(""),
    }
  })
  return { ancho, alto, trazos }
}

/** De mayor a menor; los municipios sin dato, al final (para la tabla que leen los lectores de pantalla). */
export function porValor(trazos: Trazo[]): Trazo[] {
  return [...trazos].sort((a, b) => (b.valor ?? -1) - (a.valor ?? -1) || a.nombre.localeCompare(b.nombre, "es"))
}

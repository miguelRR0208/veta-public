/**
 * Manifiesto del mapa base local (ADR-042): lo escribe `preparar_mapa_base` en el volumen `tiles` y dice
 * qué capas hay, de qué fuente salen y qué crédito llevan. Se valida antes de usarlo: es un dato, no código.
 */

export const RUTA_MAPA_BASE = "/tiles/base"
export const CAPAS = ["vectorial", "relieve", "satelite", "recursos"] as const
export type NombreCapa = (typeof CAPAS)[number]

export interface CapaMapaBase {
  archivo: string
  sha256: string
  bytes: number
  origen: string
  fuente: string
  licencia: string
  atribucion: string
  zoom_maximo: number | null
}

export interface ManifiestoMapaBase {
  version: 1
  generado: string
  caja: [number, number, number, number]
  capas: Partial<Record<NombreCapa, CapaMapaBase>>
}

type Objeto = Record<string, unknown>

const esObjeto = (v: unknown): v is Objeto => typeof v === "object" && v !== null && !Array.isArray(v)
const TEXTOS = ["archivo", "sha256", "origen", "fuente", "licencia", "atribucion"] as const

function leerCapa(nombre: string, datos: unknown): CapaMapaBase {
  if (!esObjeto(datos)) throw new Error(`Capa «${nombre}» inválida`)
  for (const campo of TEXTOS) {
    if (typeof datos[campo] !== "string" || datos[campo] === "") throw new Error(`Capa «${nombre}» sin ${campo}`)
  }
  const archivo = datos.archivo as string
  if (archivo.includes("/") || archivo.includes("..")) throw new Error(`Capa «${nombre}»: archivo inválido`)
  const zoom = datos.zoom_maximo
  if (typeof datos.bytes !== "number" || !(zoom === null || typeof zoom === "number")) {
    throw new Error(`Capa «${nombre}» con números inválidos`)
  }
  return {
    archivo,
    sha256: datos.sha256 as string,
    bytes: datos.bytes,
    origen: datos.origen as string,
    fuente: datos.fuente as string,
    licencia: datos.licencia as string,
    atribucion: datos.atribucion as string,
    zoom_maximo: zoom,
  }
}

export function leerManifiesto(datos: unknown): ManifiestoMapaBase {
  if (!esObjeto(datos) || datos.version !== 1 || typeof datos.generado !== "string") {
    throw new Error("Manifiesto del mapa base inválido")
  }
  const caja = datos.caja
  if (!Array.isArray(caja) || caja.length !== 4 || !caja.every((v) => typeof v === "number" && Number.isFinite(v))) {
    throw new Error("Manifiesto del mapa base sin caja válida")
  }
  if (!esObjeto(datos.capas)) throw new Error("Manifiesto del mapa base sin capas")
  const capas: Partial<Record<NombreCapa, CapaMapaBase>> = {}
  for (const [nombre, valor] of Object.entries(datos.capas)) {
    if (valor === undefined) continue
    if (!(CAPAS as readonly string[]).includes(nombre)) throw new Error(`Capa desconocida: «${nombre}»`)
    capas[nombre as NombreCapa] = leerCapa(nombre, valor)
  }
  return { version: 1, generado: datos.generado, caja: caja as [number, number, number, number], capas }
}

/** El manifiesto publicado, o null si el mapa base aún no se ha preparado (404). */
export async function cargarManifiesto(pedir: typeof fetch = fetch): Promise<ManifiestoMapaBase | null> {
  const respuesta = await pedir(`${RUTA_MAPA_BASE}/manifiesto.json`, { credentials: "same-origin" })
  if (respuesta.status === 404) return null
  if (!respuesta.ok) throw new Error(`No se pudo leer el manifiesto del mapa base (${respuesta.status})`)
  return leerManifiesto(await respuesta.json())
}

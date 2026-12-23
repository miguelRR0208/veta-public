/**
 * Formato y colores de las capas de la campaña en el mapa (E4; RF-M1-07, RF-M1-13): segmentos, prioridad y
 * escenarios. Los colores son provisionales (decisión del 5 nov): se ajustan al verlos con el mapa real. El
 * color nunca va solo: cada categoría lleva su icono y su nombre en la leyenda, la ventana y las tablas.
 */
import type { Esquemas } from "../api/cliente"

export type Segmento = Esquemas["SegmentoSalida"]
export type Segmentos = Esquemas["SegmentosSalida"]
export type Prioridad = Esquemas["PrioridadSalida"]
export type Prioridades = Esquemas["PrioridadesSalida"]
export type Escenario = Esquemas["EscenarioSalida"]
export type ResultadoEscenario = Esquemas["ResultadoEscenarioSalida"]
export type FilaEscenario = Esquemas["FilaEscenarioSalida"]

export interface Categoria {
  clave: string
  nombre: string
  color: string
  icono: string
  descripcion: string
  /** Con trama diagonal en el mapa: distingue dos colores cercanos sin depender del tono. */
  trama?: boolean
}

/** D-25, en el orden de la leyenda; el índice es la clase del mapa. */
export const SEGMENTOS: readonly Categoria[] = [
  { clave: "base", nombre: "Base", color: "#005A36", icono: "●", descripcion: "Gana por más del margen de disputa" },
  { clave: "disputa", nombre: "Disputa", color: "#F28C28", icono: "◆", descripcion: "Gana o pierde por el margen o menos" },
  {
    clave: "recuperable",
    nombre: "Recuperable",
    color: "#C27A12",
    icono: "▲",
    descripcion: "Pierde por más del margen, pero los votos perdidos cubren la brecha",
    trama: true,
  },
  { clave: "perdida", nombre: "Perdida", color: "#64748B", icono: "■", descripcion: "Lo perdido no alcanza para cerrar la brecha" },
]

export const RESULTADOS_ESCENARIO: readonly Categoria[] = [
  { clave: "gana", nombre: "Gana", color: "#005A36", icono: "✓", descripcion: "La alianza supera al primer rival" },
  { clave: "no_gana", nombre: "No gana", color: "#64748B", icono: "✕", descripcion: "Pierde o empata con el primer rival" },
]

/** D-26 (E11, diseño del 12 nov): clases de cobertura con sus colores provisionales, icono y texto. */
export const COBERTURAS: readonly Categoria[] = [
  { clave: "atendido", nombre: "Atendido", color: "#005A36", icono: "●", descripcion: "Visita y mención publicadas" },
  { clave: "solo_de_paso", nombre: "Solo de paso", color: "#0E7490", icono: "◐", descripcion: "Visita sin mención" },
  { clave: "solo_de_palabra", nombre: "Solo de palabra", color: "#C27A12", icono: "◇", descripcion: "Mención sin visita" },
  { clave: "ignorado", nombre: "Ignorado", color: "#64748B", icono: "○", descripcion: "Ni visita ni mención" },
]
export const coberturaDe = (clave: string | null | undefined): Categoria | null => COBERTURAS.find((c) => c.clave === clave) ?? null
/** Índice de la clase de cobertura en la leyenda (la clase del mapa); null sin clase. */
export const claseCobertura = (clave: string | null | undefined): number | null => {
  const i = COBERTURAS.findIndex((c) => c.clave === clave)
  return i < 0 ? null : i
}

export const COMPONENTES = [
  { clave: "oportunidad", nombre: "Oportunidad electoral" },
  { clave: "peso_electoral", nombre: "Peso electoral" },
  { clave: "necesidad", nombre: "Necesidad" },
  { clave: "deficit_atencion", nombre: "Déficit de atención" },
  { clave: "quejas", nombre: "Quejas publicadas" },
] as const

export const NOMBRE_COMPONENTE: Record<string, string> = Object.fromEntries(COMPONENTES.map((c) => [c.clave, c.nombre]))

export const segmentoDe = (clave: string | null | undefined): Categoria | null => SEGMENTOS.find((s) => s.clave === clave) ?? null
export const claseSegmento = (clave: string | null | undefined): number | null => {
  const i = SEGMENTOS.findIndex((s) => s.clave === clave)
  return i < 0 ? null : i
}
export const coloresCategorias = (categorias: readonly Categoria[]) => categorias.map((c) => c.color)
export const tramasCategorias = (categorias: readonly Categoria[]) =>
  categorias.flatMap((c, i) => (c.trama ? [i] : []))

// ------------------------------------------------------------------------------------------- prioridad

const GRIS = [0xe2, 0xe8, 0xf0]
const ROJO = [0xc8, 0x10, 0x2e]
const hex = (canales: number[]) =>
  `#${canales.map((c) => Math.round(c).toString(16).padStart(2, "0")).join("").toUpperCase()}`

/** Rampa de un solo tono gris → rojo de la guía (prioridad). */
export function coloresPrioridad(clases: number): string[] {
  if (clases <= 0) return []
  if (clases === 1) return [hex(ROJO)]
  return Array.from({ length: clases }, (_, i) => hex(GRIS.map((g, k) => g + ((ROJO[k] ?? g) - g) * (i / (clases - 1)))))
}

/**
 * Quintiles: el límite superior de cada clase, sin repetidos (con pocos valores distintos hay menos clases).
 * Cada clase reúne a una quinta parte de los municipios con índice.
 */
export function cortesQuintiles(valores: number[]): { minimo: number | null; cortes: number[] } {
  const orden = [...valores].sort((a, b) => a - b)
  if (orden.length === 0) return { minimo: null, cortes: [] }
  const cortes: number[] = []
  for (let k = 1; k <= 5; k++) {
    const valor = orden[Math.ceil((k * orden.length) / 5) - 1]
    if (valor !== undefined && cortes.at(-1) !== valor) cortes.push(valor)
  }
  return { minimo: orden[0] ?? null, cortes }
}

export function clasePorCortes(valor: number | null, cortes: number[]): number | null {
  if (valor === null) return null
  const i = cortes.findIndex((c) => valor <= c)
  return i < 0 ? null : i
}

// ---------------------------------------------------------------------------------------------- números

const UN_DECIMAL = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const DOS_DECIMALES = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const ENTERO = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 0 })

const numero = (texto: string | null | undefined): number | null => {
  if (texto === null || texto === undefined || texto === "") return null
  const n = Number(texto)
  return Number.isFinite(n) ? n : null
}

/** El margen ya viene en puntos: «-3.25» → «−3.3 puntos». */
export function formatearPuntos(puntos: string | null | undefined): string {
  const n = numero(puntos)
  if (n === null) return "—"
  return `${n > 0 ? "+" : n < 0 ? "−" : ""}${UN_DECIMAL.format(Math.abs(n))} puntos`
}

/** Votos exactos (texto decimal) redondeados al entero. Vacío = sin lista nominal. */
export function formatearVotos(votos: string | null | undefined): string {
  const n = numero(votos)
  return n === null ? "Sin lista nominal" : ENTERO.format(Math.round(n))
}

/** Índice de 0 a 100 con un decimal; vacío = falta un componente. */
export function formatearIndice(indice: string | null | undefined): string {
  const n = numero(indice)
  return n === null ? "Sin índice" : UN_DECIMAL.format(n)
}

/** Componente de 0 a 1 con dos decimales. */
export function formatearComponente(valor: string | null | undefined): string {
  const n = numero(valor)
  return n === null ? "Falta" : DOS_DECIMALES.format(n)
}

export const aNumero = numero

/** Marcas que acompañan siempre al dato (R10, ADR-027, decisión F). */
export function marcas(fila: { estimado: boolean; incompleto: boolean }): string[] {
  return [fila.estimado ? "estimado" : null, fila.incompleto ? "incompleto" : null].filter((m): m is string => m !== null)
}

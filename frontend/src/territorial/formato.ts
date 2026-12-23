/**
 * Colores, cifras y textos del mapa territorial (UI-03). La rampa es la de la guía de diseño (3 nov):
 * gris #E2E8F0 → azul #2B6CB0, en tantas clases como cortes trae la leyenda de la API (quintiles).
 * Las cifras llegan como texto decimal exacto y solo se redondean al mostrarlas.
 */
import type { Esquemas } from "../api/cliente"

export type PropiedadesMunicipio = Esquemas["PropiedadesMunicipio"]
type Leyenda = Pick<Esquemas["LeyendaSalida"], "minimo" | "cortes">

const GRIS = [0xe2, 0xe8, 0xf0]
const AZUL = [0x2b, 0x6c, 0xb0]
export const COLOR_SIN_DATO = "#FFFFFF"

const hex = (canales: number[]) =>
  `#${canales.map((c) => Math.round(c).toString(16).padStart(2, "0")).join("").toUpperCase()}`

export function colores(clases: number): string[] {
  if (clases <= 0) return []
  if (clases === 1) return [hex(AZUL)]
  return Array.from({ length: clases }, (_, i) => {
    const t = i / (clases - 1)
    return hex(GRIS.map((g, k) => g + ((AZUL[k] ?? g) - g) * t))
  })
}

const numero = (decimales: number) =>
  new Intl.NumberFormat("es-MX", { minimumFractionDigits: decimales, maximumFractionDigits: decimales })

const FORMATOS: Record<string, (n: number) => string> = {
  porcentaje: (n) => `${numero(1).format(n)} %`,
  personas: (n) => numero(0).format(n),
  conteo: (n) => numero(0).format(n),
  hectareas: (n) => `${numero(0).format(n)} ha`,
  pesos: (n) => new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" }).format(n).replace("MX", ""),
  tasa_100mil: (n) => numero(1).format(n),
  anios: (n) => `${numero(0).format(n)} años`,
  promedio: (n) => numero(1).format(n),
}

export function formatearValor(valor: string | null | undefined, unidad: string): string {
  if (valor === null || valor === undefined || valor === "") return "Sin dato"
  const n = Number(valor)
  if (!Number.isFinite(n)) return "Sin dato"
  return (FORMATOS[unidad] ?? ((x: number) => numero(1).format(x)))(n)
}

export function etiquetasLeyenda(leyenda: Leyenda, unidad: string): string[] {
  if (leyenda.minimo === null || leyenda.minimo === undefined) return []
  return leyenda.cortes.map((corte, i) => {
    if (i > 0) return `más de ${formatearValor(leyenda.cortes[i - 1], unidad)} a ${formatearValor(corte, unidad)}`
    const desde = formatearValor(leyenda.minimo, unidad)
    const hasta = formatearValor(corte, unidad)
    return desde === hasta ? desde : `${desde} a ${hasta}`
  })
}

/** «Más alto es mejor/peor»; en los indicadores neutros no se dice nada (decisión del 3 nov). */
export function textoSentido(sentido: string): string | null {
  if (sentido === "mas_es_mejor") return "Más alto es mejor"
  if (sentido === "mas_es_peor") return "Más alto es peor"
  return null
}

export function filasTabla(municipios: PropiedadesMunicipio[]): PropiedadesMunicipio[] {
  return [...municipios].sort((a, b) => {
    const la = a.lugar_estatal ?? Number.POSITIVE_INFINITY
    const lb = b.lugar_estatal ?? Number.POSITIVE_INFINITY
    return la - lb || a.nombre.localeCompare(b.nombre, "es")
  })
}

const FECHA = new Intl.DateTimeFormat("es-MX", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })

/** Fecha AAAA-MM-DD de la API como «15 de octubre de 2025» (sin correrla por la zona horaria). */
export function formatearFecha(fecha: string | null | undefined): string {
  if (!fecha || !/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return "sin fecha"
  return FECHA.format(new Date(`${fecha}T00:00:00Z`))
}

/** Diferencia contra el estado: en porcentajes, en puntos; con signo siempre visible. */
export function formatearDiferencia(valor: string | null | undefined, unidad: string): string | null {
  if (valor === null || valor === undefined || valor === "") return null
  const n = Number(valor)
  if (!Number.isFinite(n)) return null
  const signo = n > 0 ? "+" : n < 0 ? "−" : "±"
  if (unidad === "porcentaje") return `${signo}${numero(1).format(Math.abs(n))} puntos`
  return `${signo}${formatearValor(String(Math.abs(n)), unidad)}`
}

export function formatearSuperficie(km2: string | null | undefined): string {
  if (km2 === null || km2 === undefined || km2 === "") return "sin dato"
  const n = Number(km2)
  return Number.isFinite(n) ? `${numero(1).format(n)} km²` : "sin dato"
}

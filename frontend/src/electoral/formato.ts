/**
 * Colores, porcentajes y nombres de la pantalla electoral (UI-06; guía de diseño, 4 nov). La rampa es de un
 * solo tono: gris #E2E8F0 → verde #005A36, en tantas clases como cortes trae la leyenda (quintiles). Los
 * porcentajes llegan como fracción decimal exacta (0 a 1) y solo se redondean al mostrarlos.
 */
import type { Esquemas } from "../api/cliente"

export type Eleccion = Esquemas["EleccionSalida"]
export type Resumen = Esquemas["ResumenSalida"]

const GRIS = [0xe2, 0xe8, 0xf0]
const VERDE = [0x00, 0x5a, 0x36]

const hex = (canales: number[]) =>
  `#${canales.map((c) => Math.round(c).toString(16).padStart(2, "0")).join("").toUpperCase()}`

export function coloresElectorales(clases: number): string[] {
  if (clases <= 0) return []
  if (clases === 1) return [hex(VERDE)]
  return Array.from({ length: clases }, (_, i) => {
    const t = i / (clases - 1)
    return hex(GRIS.map((g, k) => g + ((VERDE[k] ?? g) - g) * t))
  })
}

const UN_DECIMAL = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const ENTERO = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 0 })

/** «0.5» → «50.0 %»; vacío = la opción no compitió en ese territorio. */
export function formatearPorcentaje(fraccion: string | null | undefined): string {
  if (fraccion === null || fraccion === undefined || fraccion === "") return "No compitió"
  const n = Number(fraccion)
  return Number.isFinite(n) ? `${UN_DECIMAL.format(n * 100)} %` : "Sin dato"
}

/** Margen entre primero y segundo, en puntos porcentuales. */
export function formatearMargen(fraccion: string | null | undefined): string | null {
  if (fraccion === null || fraccion === undefined || fraccion === "") return null
  const n = Number(fraccion)
  return Number.isFinite(n) ? `${UN_DECIMAL.format(n * 100)} puntos` : null
}

export const formatearEntero = (n: number) => ENTERO.format(n)

const NULOS = new Set(["NULOS", "NUM_VOTOS_NULOS"])
const NO_REGISTRADOS = new Set(["NOREG", "NO_REGISTRADOS"])

/** Nombre de una columna: el del partido (editable en el panel), un independiente, nulos o no registrados. */
export function nombreColumna(clave: string, eleccion: Eleccion | null): string {
  if (NULOS.has(clave)) return "Votos nulos"
  if (NO_REGISTRADOS.has(clave)) return "Candidaturas no registradas"
  const independiente = /^CAND_IND_(\d+)$/.exec(clave)
  if (independiente) return `Candidatura independiente ${independiente[1]}`
  return eleccion?.partidos.find((p) => p.clave === clave)?.nombre ?? clave.toUpperCase()
}

/** Las columnas de votos que no son contendientes van al final de las tablas. */
export const esContendiente = (clave: string) => !NULOS.has(clave) && !NO_REGISTRADOS.has(clave)

export const etiquetaEleccion = (e: Pick<Eleccion, "cargo_nombre" | "anio">) => `${e.cargo_nombre} ${e.anio}`

export function etiquetasLeyenda(leyenda: { minimo?: string | null; cortes: string[] }): string[] {
  if (leyenda.minimo === null || leyenda.minimo === undefined) return []
  return leyenda.cortes.map((corte, i) => {
    if (i > 0) return `más de ${formatearPorcentaje(leyenda.cortes[i - 1])} a ${formatearPorcentaje(corte)}`
    const desde = formatearPorcentaje(leyenda.minimo)
    const hasta = formatearPorcentaje(corte)
    return desde === hasta ? desde : `${desde} a ${hasta}`
  })
}

/** Columnas de la matriz: contendientes de todas las elecciones, de más a menos votado en la más reciente. */
export function columnasMatriz(resumenes: (Resumen | null | undefined)[]): string[] {
  const vistas = new Map<string, number>()
  resumenes.forEach((r, i) => {
    for (const [clave, valor] of Object.entries(r?.porcentajes ?? {})) {
      if (!esContendiente(clave)) continue
      const peso = Number(valor) + i // la elección más reciente pesa más al ordenar
      vistas.set(clave, Math.max(vistas.get(clave) ?? 0, peso))
    }
  })
  return [...vistas.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([c]) => c)
}

/** Ordena filas por una columna numérica (texto decimal), con los vacíos al final. */
export function ordenarPor<T>(filas: T[], valor: (f: T) => string | null | undefined, descendente: boolean): T[] {
  return [...filas].sort((a, b) => {
    const va = valor(a)
    const vb = valor(b)
    if (va === null || va === undefined) return 1
    if (vb === null || vb === undefined) return -1
    return descendente ? Number(vb) - Number(va) : Number(va) - Number(vb)
  })
}

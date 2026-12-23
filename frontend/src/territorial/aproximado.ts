/**
 * Cuántas viviendas, hogares o personas hay detrás de un porcentaje (C-07, 13 nov 2026): el porcentaje por el
 * total del mismo territorio, ambos de la Intercensal 2025. Es una estimación de una muestra, así que se
 * redondea y se marca con «≈» (R11); nunca sustituye al porcentaje, va debajo.
 *
 * La base se elige por el denominador del indicador (texto del catálogo). Un denominador que no está aquí
 * (por ejemplo, la población económicamente activa, que la Intercensal no publica como total) no lleva cifra.
 */

export interface Base {
  /** Indicador con el total del territorio (catálogo, columna de la Intercensal). */
  clave: string
  /** Cómo se lee la cifra: «≈ 12,300 viviendas». */
  nombre: string
}

const VIVIENDAS: Base = { clave: "I-002.VIVPARHAB", nombre: "viviendas" }
const HOGARES: Base = { clave: "I-002.TOTHOG", nombre: "hogares" }
const PERSONAS: Base = { clave: "I-001.POBTOT", nombre: "personas" }

const sinAcentos = (texto: string) => texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim()

/** Denominador del catálogo (sin acentos ni mayúsculas) → total que le corresponde. */
export const BASES: Record<string, Base> = {
  viviendas: VIVIENDAS,
  hogares: HOGARES,
  "hogares que residen en viviendas particulares habitadas": HOGARES,
  personas: PERSONAS,
  "poblacion total": PERSONAS,
  "personas de 0 a 130 anos de edad": PERSONAS,
  "personas de 3 a 130 anos de edad": { clave: "I-001.P_3YMAS", nombre: "personas de 3 años y más" },
  "poblacion de 6 a 14 anos": { clave: "I-001.P_6A14", nombre: "personas de 6 a 14 años" },
  "personas de 12 a 130 anos de edad": { clave: "I-001.P_12YMAS", nombre: "personas de 12 años y más" },
  "poblacion de 15 anos y mas": { clave: "I-001.P_15YMAS", nombre: "personas de 15 años y más" },
  "poblacion afiliada a servicios de salud": { clave: "I-110.PDER_SS", nombre: "personas" },
}

/** La base de un indicador en porcentaje; null si no es porcentaje o su denominador no tiene total. */
export function baseDe(indicador: { unidad: string; denominador?: string | null } | null | undefined): Base | null {
  if (!indicador || indicador.unidad !== "porcentaje" || !indicador.denominador) return null
  return BASES[sinAcentos(indicador.denominador)] ?? null
}

/** Redondeo honesto para una estimación: a la unidad bajo 100, a la decena bajo 1,000 y a la centena arriba. */
export function redondear(n: number): number {
  const paso = n < 100 ? 1 : n < 1000 ? 10 : 100
  return Math.round(n / paso) * paso
}

const ENTERO = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 0 })

/** «≈ 12,300 viviendas», o null si falta el porcentaje o el total. */
export function textoAproximado(porcentaje: string | null | undefined, total: string | null | undefined, base: Base | null): string | null {
  if (!base || porcentaje === null || porcentaje === undefined || total === null || total === undefined) return null
  const p = Number(porcentaje)
  const t = Number(total)
  if (!Number.isFinite(p) || !Number.isFinite(t) || t <= 0) return null
  return `≈ ${ENTERO.format(redondear((p / 100) * t))} ${base.nombre}`
}

export const NOTA_APROXIMADO = "Estimado: el porcentaje por el total del territorio, ambos de la Intercensal 2025 (muestra)."

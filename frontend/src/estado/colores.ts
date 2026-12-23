/**
 * Color de las gráficas de «Mi estado» (maqueta v3, decisiones del 14 nov): un color por tema, un color por
 * concepto que se repite en toda la página, par fijo para sexo y acabado metálico. Los colores no se escriben
 * aquí: se leen de las variables CSS de la tarjeta (`estado.css`), así cambian solos con el modo oscuro.
 * Funciones puras, salvo `leerPaleta`.
 */
import { luminancia } from "../tema/contraste"

export const CLAVES_CONCEPTO = ["seg", "anti", "gob", "emp", "sal", "pob", "edu", "ley", "coord", "rend", "otro"] as const
export type ClaveConcepto = (typeof CLAVES_CONCEPTO)[number]

export interface Paleta {
  tinta: string
  tinta2: string
  rejilla: string
  eje: string
  tarjeta: string
  borde: string
  /** Color del tema (profundo en claro, medio en oscuro) y su segundo tono. */
  m1: string
  m2: string
  ref: string
  /** Paleta de gráficos aceptada, en orden fijo. */
  cat: string[]
  /** Hombres y mujeres, siempre en ese orden. */
  sexo: [string, string]
  metal: string
  k: Record<ClaveConcepto, string>
}

/** Valores del modo claro: lo que se usa si una variable no se puede leer (pruebas sin estilos). */
export const PALETA_BASE: Paleta = {
  tinta: "#1a222d",
  tinta2: "#475569",
  rejilla: "#eef2f6",
  eje: "#cbd5e1",
  tarjeta: "#ffffff",
  borde: "#e2e8f0",
  m1: "#44566c",
  m2: "#6f869f",
  ref: "#64748b",
  cat: ["#c8102e", "#2b6cb0", "#c27a12", "#00875a", "#7c3aed"],
  sexo: ["#00875a", "#7c3aed"],
  metal: "#dce2e9",
  k: {
    seg: "#a01b44",
    anti: "#3f4ba0",
    gob: "#1a6b3c",
    emp: "#9a4f08",
    sal: "#0b6f68",
    pob: "#6f3bb5",
    edu: "#1c5fa5",
    ley: "#8a6d1f",
    coord: "#4f7a8c",
    rend: "#9c4f7a",
    otro: "#44566c",
  },
}

const HEX = /^#[0-9a-f]{6}$/i

/** Lee la paleta de las variables CSS que llegan al elemento (la tarjeta hereda las del tema y del modo). */
export function leerPaleta(elemento: Element): Paleta {
  const estilo = getComputedStyle(elemento)
  const leer = (nombre: string, defecto: string) => {
    const valor = estilo.getPropertyValue(nombre).trim()
    return HEX.test(valor) ? valor : defecto
  }
  const B = PALETA_BASE
  return {
    tinta: leer("--tinta", B.tinta),
    tinta2: leer("--tinta2", B.tinta2),
    rejilla: leer("--rejilla", B.rejilla),
    eje: leer("--eje", B.eje),
    tarjeta: leer("--tarjeta", B.tarjeta),
    borde: leer("--borde", B.borde),
    m1: leer("--m1", B.m1),
    m2: leer("--m2", B.m2),
    ref: leer("--ref", B.ref),
    cat: B.cat.map((c, i) => leer(`--c${i + 1}`, c)),
    sexo: [leer("--sexo-h", B.sexo[0]), leer("--sexo-m", B.sexo[1])],
    metal: leer("--metal2", B.metal),
    k: Object.fromEntries(CLAVES_CONCEPTO.map((clave) => [clave, leer(`--k-${clave}`, B.k[clave])])) as Record<ClaveConcepto, string>,
  }
}

function rgb(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

/** Mezcla dos colores: `parte` de `a` y el resto de `b` (1 = solo `a`). */
export function mezcla(a: string, b: string, parte: number): string {
  const A = rgb(a)
  const B = rgb(b)
  return `#${A.map((v, i) => Math.round(v * parte + (B[i] ?? 0) * (1 - parte)).toString(16).padStart(2, "0")).join("")}`
}

export function alfa(hex: string, opacidad: number): string {
  const [r, g, b] = rgb(hex)
  return `rgba(${r},${g},${b},${opacidad})`
}

/** Tinta legible sobre un fondo: grafito sobre tonos claros, blanco sobre oscuros. */
export function tintaSobre(fondo: string): string {
  return luminancia(fondo) > 0.36 ? "#1A222D" : "#FFFFFF"
}

/** Intensidades de una escala ordinal o de periodos: el primero es el color pleno. */
export const PASOS = [1, 0.68, 0.42, 0.22] as const

/**
 * Concepto → clave de color de su ámbito, igual en toda la página (un mismo problema lleva el mismo color en
 * cualquier gráfica). Se compara sin mayúsculas ni espacios de más.
 */
const CONCEPTO: Record<string, ClaveConcepto> = {
  "inseguridad y delincuencia": "seg",
  corrupción: "anti",
  "actos de corrupción": "anti",
  "mal desempeño del gobierno": "gob",
  desempleo: "emp",
  "mala atención en salud": "sal",
  pobreza: "pob",
  "baja calidad de la educación": "edu",
  "mala aplicación de la ley": "ley",
  "falta de coordinación": "coord",
  "falta de rendición de cuentas": "rend",
  "pensión adultos mayores": "pob",
  "pensión discapacidad": "pob",
  "beca rita cetina (básica)": "edu",
  "beca benito juárez (media superior)": "edu",
  "la escuela es nuestra": "edu",
}

export function claveDeConcepto(categoria: string): ClaveConcepto | null {
  return CONCEPTO[categoria.trim().toLowerCase()] ?? null
}

/** Un color por categoría: el de su concepto; lo que no está en la lista toma un color que la gráfica no usa. */
export function porConcepto(categorias: readonly string[], paleta: Paleta): string[] {
  const usados = new Set(categorias.map(claveDeConcepto).filter((c) => c !== null))
  const libres = CLAVES_CONCEPTO.filter((c) => !usados.has(c))
  const reserva = libres.length > 0 ? libres : CLAVES_CONCEPTO
  let j = 0
  return categorias.map((categoria) => {
    const clave = claveDeConcepto(categoria) ?? reserva[j++ % reserva.length] ?? "otro"
    return paleta.k[clave]
  })
}

export type ColorGrafica = "tema" | "concepto" | "categorias" | "ordinal" | "sexo"

/** Los colores de las series de una gráfica, según cómo se colorea la tarjeta. */
export function coloresDeSerie(color: ColorGrafica, paleta: Paleta, series: number): string[] {
  const escala = (base: string) =>
    PASOS.slice(0, Math.max(1, Math.min(series, PASOS.length)))
      .reverse()
      .map((p) => mezcla(base, paleta.tarjeta, p))
  // Por concepto cada barra lleva su color; la leyenda (los periodos) va en gris, el más reciente más intenso.
  if (color === "concepto") return escala(paleta.tinta2)
  if (color === "categorias") return paleta.cat
  if (color === "sexo") return paleta.sexo
  if (color === "ordinal") return PASOS.map((p) => mezcla(paleta.m1, paleta.tarjeta, p))
  // Tema con varios periodos: el más reciente, el más intenso.
  return series <= 1 ? [paleta.m1] : escala(paleta.m1)
}

export interface Degradado {
  type: "linear"
  x: number
  y: number
  x2: number
  y2: number
  colorStops: { offset: number; color: string }[]
}

/** Acabado metálico: el color se aclara hacia plata en la punta de la barra. No codifica ningún valor. */
export function metalico(color: string, paleta: Paleta, horizontal: boolean, invertido = false): Degradado {
  return {
    type: "linear",
    x: invertido ? 1 : 0,
    y: horizontal ? 0 : 1,
    x2: horizontal ? (invertido ? 0 : 1) : 0,
    y2: 0,
    colorStops: [
      { offset: 0, color },
      { offset: 0.55, color: mezcla(color, paleta.metal, 0.82) },
      { offset: 1, color: mezcla(color, paleta.metal, 0.5) },
    ],
  }
}

/** Degradado en diagonal para los sectores de la dona. */
export function diagonal(color: string, paleta: Paleta): Degradado {
  return {
    type: "linear",
    x: 0,
    y: 0,
    x2: 1,
    y2: 1,
    colorStops: [
      { offset: 0, color },
      { offset: 1, color: mezcla(color, paleta.metal, 0.6) },
    ],
  }
}

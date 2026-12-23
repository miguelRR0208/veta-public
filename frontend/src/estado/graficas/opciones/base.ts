/**
 * Lo común de las gráficas de «Mi estado»: los datos ya en números, el contexto de dibujo (paleta, tamaño,
 * «Mostrar valores») y el globo. Las opciones son funciones puras: mismos datos y contexto, misma gráfica.
 */
import { alfa, type ColorGrafica, type Paleta } from "../../colores"
import { SIN_DATO } from "../../formato"

export type TipoGrafica =
  | "barras_h"
  | "barras_h_apiladas"
  | "barras"
  | "apiladas"
  | "apiladas_100"
  | "lineas"
  | "areas"
  | "multiples"
  | "piramide"
  | "dona"
  | "medidor"
  | "cuadricula"
  | "segmentos"

export interface SerieGrafica {
  nombre: string
  /** Un valor por categoría; `null` es un dato que falta (nunca cero). */
  datos: (number | null)[]
  /** La cifra nacional de cada dato (misma posición); vacía si la fuente no la publica. */
  referencia?: (number | null)[]
}

/** Nombre de la marca gris de la cifra nacional (E13, sesión 5). */
export const NACIONAL = "Nacional"

/** La referencia que se dibuja: solo con una serie (con varias, la marca gris se confundiría con ellas). */
export function referenciaDibujable(d: Pick<DatosGrafica, "series">): (number | null)[] | null {
  const ref = d.series.length === 1 ? d.series[0]?.referencia : undefined
  return ref && ref.some((v) => v !== null) ? ref : null
}

/** ¿Alguna serie trae cifra nacional? (para la nota de la tarjeta y la tabla) */
export const conReferencia = (d: Pick<DatosGrafica, "series">) =>
  d.series.some((s) => (s.referencia ?? []).some((v) => v !== null))

export interface DatosGrafica {
  tipo: TipoGrafica
  color: ColorGrafica
  titulo: string
  unidad: string
  categorias: string[]
  series: SerieGrafica[]
  centro: "mayor" | "total" | null
  maximo: number | null
  /** Múltiplos pequeños lado a lado (tarjeta de ancho completo) en lugar de apilados. */
  enColumnas: boolean
}

export interface Contexto {
  paleta: Paleta
  ancho: number
  alto: number
  /** «Mostrar valores»: etiqueta con la cifra en cada marca. */
  valores: boolean
  animar: boolean
}

/** Lo que ECharts entrega al globo y a las etiquetas (solo lo que se usa). */
export interface Punto {
  axisValueLabel?: string
  seriesName?: string
  seriesIndex?: number
  dataIndex: number
  name?: string
  value?: unknown
  data?: unknown
  percent?: number
}

const FORMATO = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 1 })
export const fmt = (n: number) => FORMATO.format(n)

const ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }
/** El globo de ECharts se escribe como HTML: los nombres se escapan. */
export const esc = (texto: string | undefined) => (texto ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c] ?? c)

export const MOVIL = 520
export const FUENTE = '"DM Sans", system-ui, sans-serif'
export const FUENTE_TITULO = "Manrope, sans-serif"

export const texto = (P: Paleta) => ({ fontFamily: FUENTE, fontSize: 13, color: P.tinta2 })

export const cuadro = (color: string) =>
  `<span style="display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;background:${color}"></span>`

export function base(c: Contexto) {
  return { animation: c.animar, animationDuration: 500, textStyle: texto(c.paleta) }
}

export function cajaGlobo(P: Paleta) {
  return { confine: true, backgroundColor: P.tarjeta, borderColor: P.borde, textStyle: { ...texto(P), color: P.tinta } }
}

/** El valor de un punto: número, o `null` si falta. Una barra al 100 % lleva además su valor original. */
export function valorDe(p: Punto): { valor: number | null; original: number | null } {
  const dato = p.data
  if (dato !== null && typeof dato === "object" && !Array.isArray(dato)) {
    const { value, original, nacional } = dato as { value?: unknown; original?: unknown; nacional?: unknown }
    if (typeof nacional === "number") return { valor: nacional, original: null }
    return { valor: typeof value === "number" ? value : null, original: typeof original === "number" ? original : null }
  }
  return { valor: typeof p.value === "number" ? p.value : null, original: null }
}

interface Globo {
  /** Línea para series de tiempo, sombra para barras. */
  puntero: "line" | "shadow"
  colorDe: (p: Punto) => string
  /** Unidad que acompaña a la cifra (las barras al 100 % dicen «%» y dan el valor original entre paréntesis). */
  unidad: string
  unidadOriginal?: string
}

/** Globo por categoría del eje: una línea por serie, con «Sin dato» donde no hay valor. */
export function globoDeEje(P: Paleta, g: Globo) {
  return {
    ...cajaGlobo(P),
    trigger: "axis",
    axisPointer: { type: g.puntero, lineStyle: { color: P.eje }, shadowStyle: { color: alfa(P.eje, 0.25) } },
    formatter: (puntos: Punto[]) =>
      [
        `<b>${esc(puntos[0]?.axisValueLabel)}</b>`,
        ...puntos.map((p) => {
          const { valor, original } = valorDe(p)
          const cifra = valor === null ? SIN_DATO : `<b>${fmt(Math.abs(valor))}</b> ${esc(g.unidad)}`
          const extra = original !== null && g.unidadOriginal ? ` (${fmt(original)} ${esc(g.unidadOriginal)})` : ""
          return `${cuadro(p.seriesName === NACIONAL ? P.ref : g.colorDe(p))}${esc(p.seriesName)}: ${cifra}${extra}`
        }),
      ].join("<br>"),
  }
}

export function leyenda(P: Paleta, icono: string | undefined) {
  const T = texto(P)
  return { top: 0, left: 0, type: "scroll", textStyle: T, itemWidth: 12, itemHeight: 10, itemGap: 14, icon: icono, pageIconColor: P.tinta2, pageTextStyle: T }
}

export const ejeDeValor = (P: Paleta, divisiones: number) => ({
  type: "value",
  splitNumber: divisiones,
  axisLabel: { ...texto(P), formatter: (v: number) => fmt(Math.abs(v)) },
  splitLine: { lineStyle: { color: P.rejilla } },
})

/** El último valor que sí existe de una serie y su posición; `null` si toda la serie está vacía. */
export function ultimoValor(datos: readonly (number | null)[]): { valor: number; indice: number } | null {
  for (let i = datos.length - 1; i >= 0; i--) {
    const valor = datos[i]
    if (valor !== null && valor !== undefined) return { valor, indice: i }
  }
  return null
}

/**
 * Un tope redondo para un eje que debe ser simétrico: el paso es 1, 2 o 5 por una potencia de diez (unas tres
 * marcas por lado) y el tope, el primer múltiplo del paso que cubre el valor mayor.
 */
export function topeRedondo(mayor: number): { tope: number; paso: number } | null {
  if (!(mayor > 0)) return null
  const bruto = mayor / 3
  const potencia = 10 ** Math.floor(Math.log10(bruto))
  const fraccion = bruto / potencia
  const paso = (fraccion <= 1 ? 1 : fraccion <= 2 ? 2 : fraccion <= 5 ? 5 : 10) * potencia
  // Se redondea para no arrastrar el error de coma flotante (0.1 + 0.2).
  const limpio = (n: number) => Number(n.toPrecision(12))
  return { tope: limpio(Math.ceil(limpio(mayor / paso)) * paso), paso: limpio(paso) }
}

/** Línea gris punteada de la cifra nacional (series de tiempo y múltiplos). */
export function lineaNacional(P: Paleta, datos: (number | null)[], extra: Record<string, unknown> = {}) {
  return {
    name: NACIONAL,
    type: "line",
    data: datos,
    connectNulls: false,
    symbol: "none",
    lineStyle: { type: [4, 4], width: 1.5, color: P.ref },
    itemStyle: { color: P.ref },
    emphasis: { disabled: true },
    z: 1,
    ...extra,
  }
}

/** Sin ningún valor no hay nada que dibujar. */
export const sinValores = (d: Pick<DatosGrafica, "series">) => d.series.every((s) => s.datos.every((v) => v === null))

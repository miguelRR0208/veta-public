/**
 * De la tarjeta de la API a la gráfica: convierte las cifras (texto decimal exacto) a números solo para dibujar
 * y elige la función de opción según el tipo. Medidor, cuadrícula y segmentos no usan ECharts (son HTML).
 */
import type { EChartsCoreOption } from "echarts/core"

import type { TarjetaDatos, Variante } from "../../datos"
import { opcionBarras } from "./barras"
import { conReferencia, type Contexto, type DatosGrafica, referenciaDibujable, type TipoGrafica } from "./base"
import { opcionDona } from "./dona"
import { opcionLineas } from "./lineas"
import { opcionMultiples } from "./multiples"
import { opcionPiramide } from "./piramide"

export type { Contexto, DatosGrafica, SerieGrafica, TipoGrafica } from "./base"
export { conReferencia, NACIONAL, sinValores } from "./base"

const EN_HTML: ReadonlySet<TipoGrafica> = new Set(["medidor", "cuadricula", "segmentos"])
export const esGraficaHtml = (tipo: TipoGrafica) => EN_HTML.has(tipo)

/** Texto decimal → número; vacío o no numérico → `null` (sin dato, nunca cero). */
export function numero(valor: string | null | undefined): number | null {
  if (valor === null || valor === undefined || valor === "") return null
  const n = Number(valor)
  return Number.isFinite(n) ? n : null
}

export function aDatos(tarjeta: TarjetaDatos, variante: Variante): DatosGrafica {
  return {
    tipo: tarjeta.tipo,
    color: tarjeta.color,
    titulo: tarjeta.titulo,
    unidad: tarjeta.unidad,
    categorias: tarjeta.categorias,
    series: variante.series.map((s) => ({
      nombre: s.nombre,
      datos: tarjeta.categorias.map((_, i) => numero(s.datos[i])),
      referencia: s.referencia?.length ? tarjeta.categorias.map((_, i) => numero(s.referencia?.[i])) : [],
    })),
    centro: tarjeta.centro,
    maximo: numero(tarjeta.maximo),
    enColumnas: tarjeta.ancho === 12,
  }
}

/**
 * La nota de la cifra nacional (E13, sesión 5): se dibuja como marca gris en las líneas, áreas y barras sin
 * apilar de una sola serie, en cada rejilla de los múltiplos y como texto en la cuadrícula; en las demás
 * solo está en «Ver tabla». `null` si la tarjeta no trae cifra nacional.
 */
export function notaNacional(d: DatosGrafica): string | null {
  if (!conReferencia(d)) return null
  const dibujada =
    d.tipo === "multiples" ||
    d.tipo === "cuadricula" ||
    (["lineas", "areas", "barras", "barras_h"].includes(d.tipo) && referenciaDibujable(d) !== null)
  return dibujada ? "La marca gris es la cifra nacional." : "La cifra nacional está en «Ver tabla»."
}

export function opcion(d: DatosGrafica, c: Contexto): EChartsCoreOption {
  switch (d.tipo) {
    case "lineas":
    case "areas":
      return opcionLineas(d, c)
    case "multiples":
      return opcionMultiples(d, c)
    case "piramide":
      return opcionPiramide(d, c)
    case "dona":
      return opcionDona(d, c)
    default:
      return opcionBarras(d, c)
  }
}

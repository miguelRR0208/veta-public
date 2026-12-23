/**
 * Líneas y áreas de «Mi estado» (series de tiempo). Cada serie lleva además una forma distinta, para que el
 * color no sea lo único que las separa. Un periodo sin dato corta la línea: no se une ni se pinta como cero.
 */
import type { EChartsCoreOption } from "echarts/core"

import { alfa, coloresDeSerie } from "../../colores"
import { base, type Contexto, type DatosGrafica, ejeDeValor, fmt, globoDeEje, leyenda, lineaNacional, MOVIL, NACIONAL, type Punto, referenciaDibujable, texto, valorDe } from "./base"

const FORMAS = ["circle", "rect", "triangle", "diamond", "roundRect"] as const

export function opcionLineas(d: DatosGrafica, c: Contexto): EChartsCoreOption {
  const { paleta: P, ancho, valores } = c
  const n = d.series.length
  const movil = ancho < MOVIL
  const area = d.tipo === "areas"
  const T = texto(P)
  const colores = area ? [P.m1, P.ref, ...P.cat] : coloresDeSerie(d.color, P, n)
  const color = (i: number) => colores[i % colores.length] ?? P.m1
  // Con pocas series y espacio, el nombre va al final de cada línea (además de la leyenda).
  const nombreAlFinal = !area && n > 1 && n <= 4 && !movil

  const series = d.series.map((serie, i) => {
    const c0 = color(i)
    return {
      name: serie.nombre,
      type: "line",
      data: serie.datos,
      connectNulls: false,
      symbol: FORMAS[i % FORMAS.length],
      symbolSize: 8,
      lineStyle: { width: i === 0 || !area ? 2.5 : 2, color: c0 },
      itemStyle: { color: c0, borderColor: P.tarjeta, borderWidth: 1.5 },
      emphasis: { focus: "series" },
      areaStyle:
        area && i === 0
          ? {
              color: {
                type: "linear",
                x: 0,
                y: 0,
                x2: 0,
                y2: 1,
                colorStops: [
                  { offset: 0, color: alfa(P.m1, 0.38) },
                  { offset: 1, color: alfa(P.m1, 0.03) },
                ],
              },
            }
          : undefined,
      endLabel: { show: nombreAlFinal, formatter: "{a}", ...T, color: P.tinta },
      labelLayout: { moveOverlap: "shiftY" },
      label: {
        show: valores,
        position: "top",
        formatter: (p: Punto) => {
          const v = valorDe(p).valor
          return v === null ? "" : fmt(v)
        },
        ...T,
        fontSize: 12,
        color: P.tinta,
      },
    }
  })

  // La cifra nacional, gris y punteada, con su nombre al final de la línea (E13, sesión 5).
  const ref = referenciaDibujable(d)
  const nacional = ref
    ? [lineaNacional(P, ref, { endLabel: { show: !movil, formatter: NACIONAL, ...T, fontSize: 12, color: P.ref } })]
    : []

  const conLeyenda = n > 1
  return {
    ...base(c),
    color: colores,
    tooltip: globoDeEje(P, { puntero: "line", colorDe: (p) => color(p.seriesIndex ?? 0), unidad: d.unidad }),
    grid: { left: 4, right: nombreAlFinal ? 124 : ref && !movil ? 76 : 16, top: conLeyenda ? 40 : 18, bottom: 4 },
    legend: conLeyenda ? leyenda(P, undefined) : undefined,
    xAxis: {
      type: "category",
      data: d.categorias,
      boundaryGap: false,
      axisTick: { show: false },
      axisLine: { lineStyle: { color: P.eje } },
      axisLabel: {
        ...T,
        hideOverlap: true,
        ...(movil && d.categorias.length > 6 ? { rotate: 45 } : { alignMinLabel: "left", alignMaxLabel: "right" }),
      },
    },
    // Las áreas parten de cero: su superficie se lee como magnitud.
    yAxis: { ...ejeDeValor(P, 5), max: d.maximo ?? undefined, min: area ? 0 : undefined },
    series: [...series, ...nacional],
  }
}

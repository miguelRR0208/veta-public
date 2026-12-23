/**
 * Pirámide de población: la primera serie (hombres) a la izquierda y la segunda (mujeres) a la derecha, con el
 * par fijo de color para sexo. El eje es simétrico, para que los dos lados se comparen a la misma escala, y
 * las cifras se muestran siempre en positivo.
 */
import type { EChartsCoreOption } from "echarts/core"

import { coloresDeSerie, metalico } from "../../colores"
import { base, type Contexto, type DatosGrafica, ejeDeValor, fmt, globoDeEje, leyenda, MOVIL, type Punto, texto, topeRedondo, valorDe } from "./base"

export function opcionPiramide(d: DatosGrafica, c: Contexto): EChartsCoreOption {
  const { paleta: P, ancho, valores } = c
  const movil = ancho < MOVIL
  const T = texto(P)
  const colores = coloresDeSerie(d.color, P, d.series.length)
  const color = (i: number) => colores[i % colores.length] ?? P.m1
  const mayor = Math.max(0, ...d.series.flatMap((s) => s.datos.map((v) => Math.abs(v ?? 0))))
  const redondo = topeRedondo(mayor)
  const tope = d.maximo ?? redondo?.tope

  return {
    ...base(c),
    color: colores,
    tooltip: globoDeEje(P, { puntero: "shadow", colorDe: (p) => color(p.seriesIndex ?? 0), unidad: d.unidad }),
    grid: { left: 4, right: 20, top: 40, bottom: 4 },
    legend: leyenda(P, "roundRect"),
    xAxis: {
      ...ejeDeValor(P, movil ? 3 : 5),
      min: tope === undefined ? undefined : -tope,
      max: tope,
      interval: d.maximo === null ? redondo?.paso : undefined,
    },
    yAxis: {
      type: "category",
      data: d.categorias,
      axisTick: { show: false },
      axisLine: { lineStyle: { color: P.eje } },
      axisLabel: { ...T, interval: 0, hideOverlap: true },
    },
    series: d.series.map((serie, i) => ({
      name: serie.nombre,
      type: "bar",
      stack: "total",
      // El lado izquierdo se dibuja con valores negativos; el globo y las etiquetas los muestran en positivo.
      data: i === 0 ? serie.datos.map((v) => (v === null ? null : -v)) : serie.datos,
      barMaxWidth: 26,
      barCategoryGap: "14%",
      emphasis: { focus: "series" },
      itemStyle: { color: metalico(color(i), P, true, i === 0), borderColor: P.tarjeta, borderWidth: 1 },
      label: {
        show: valores,
        position: i === 0 ? "left" : "right",
        formatter: (p: Punto) => {
          const v = valorDe(p).valor
          return v === null ? "" : fmt(Math.abs(v))
        },
        ...T,
        fontSize: 12,
        fontWeight: 700,
        color: P.tinta,
      },
    })),
  }
}

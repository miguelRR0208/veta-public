/**
 * Múltiplos pequeños: una rejilla por serie, cada una con su propia escala (las series no se comparan entre sí
 * en magnitud). Los ejes no empiezan en cero: muestran el cambio, y la tarjeta lo dice en su nota. Bajo cada
 * título va el último valor que sí existe, con su periodo.
 */
import type { EChartsCoreOption } from "echarts/core"

import { base, type Contexto, type DatosGrafica, fmt, FUENTE_TITULO, globoDeEje, lineaNacional, texto, ultimoValor } from "./base"

const SEPARACION = 24

export function opcionMultiples(d: DatosGrafica, c: Contexto): EChartsCoreOption {
  const { paleta: P, ancho, alto } = c
  const n = Math.max(1, d.series.length)
  const T = texto(P)
  const enColumnas = d.enColumnas && ancho >= 640
  const anchoRejilla = (ancho - SEPARACION * (n - 1)) / n
  const altoRejilla = alto / n

  const titulos = d.series.map((serie, i) => {
    const ultimo = ultimoValor(serie.datos)
    return {
      // Apilados: cada título se separa del eje de la rejilla de arriba.
      ...(enColumnas ? { left: i * (anchoRejilla + SEPARACION), top: 0 } : { left: 0, top: i * altoRejilla + (i === 0 ? 2 : 12) }),
      text: serie.nombre,
      subtext: ultimo ? `${fmt(ultimo.valor)} ${d.unidad} en ${d.categorias[ultimo.indice] ?? ""}` : "Sin dato",
      itemGap: 2,
      textStyle: { fontFamily: FUENTE_TITULO, fontSize: 14, fontWeight: 700, color: P.tinta },
      subtextStyle: T,
    }
  })
  const rejillas = d.series.map((_, i) =>
    enColumnas
      ? { left: i * (anchoRejilla + SEPARACION) + 2, width: anchoRejilla - 26, top: 56, bottom: 4 }
      : { left: 2, right: 30, top: i * altoRejilla + (i === 0 ? 54 : 64), height: altoRejilla - 76 },
  )

  return {
    ...base(c),
    tooltip: globoDeEje(P, { puntero: "line", colorDe: () => P.m1, unidad: d.unidad }),
    title: titulos,
    grid: rejillas,
    xAxis: d.series.map((_, i) => ({
      gridIndex: i,
      type: "category",
      data: d.categorias,
      boundaryGap: false,
      axisTick: { show: false },
      axisLine: { lineStyle: { color: P.eje } },
      axisLabel: { ...T, hideOverlap: true, alignMinLabel: "left", alignMaxLabel: "right" },
    })),
    yAxis: d.series.map((_, i) => ({
      gridIndex: i,
      type: "value",
      scale: true,
      splitNumber: 3,
      axisLabel: { ...T, formatter: (v: number) => fmt(v) },
      splitLine: { lineStyle: { color: P.rejilla } },
    })),
    series: [
      ...d.series.map((serie, i) => ({
      name: serie.nombre,
      type: "line",
      xAxisIndex: i,
      yAxisIndex: i,
      data: serie.datos,
      connectNulls: false,
      symbol: "circle",
      symbolSize: 7,
      lineStyle: { width: 2.5, color: P.m1 },
      itemStyle: { color: P.m1, borderColor: P.tarjeta, borderWidth: 2 },
    })),
      // Cada rejilla con su cifra nacional, gris y punteada (E13, sesión 5).
      ...d.series.flatMap((serie, i) =>
        (serie.referencia ?? []).some((v) => v !== null)
          ? [lineaNacional(P, serie.referencia ?? [], { xAxisIndex: i, yAxisIndex: i })]
          : [],
      ),
    ],
    axisPointer: { link: [{ xAxisIndex: "all" }] },
  }
}

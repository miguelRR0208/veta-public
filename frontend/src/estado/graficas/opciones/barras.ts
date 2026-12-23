/**
 * Barras de «Mi estado»: horizontales (agrupadas o apiladas), verticales, apiladas por periodo y apiladas al
 * 100 %. Por concepto cada barra lleva el color de su ámbito; el resto, el acabado metálico del color de la
 * serie. Un dato que falta no dibuja barra y el globo dice «Sin dato».
 */
import type { EChartsCoreOption } from "echarts/core"

import { coloresDeSerie, metalico, mezcla, PASOS, porConcepto, tintaSobre } from "../../colores"
import { base, type Contexto, type DatosGrafica, ejeDeValor, fmt, FUENTE, globoDeEje, leyenda, MOVIL, NACIONAL, type Punto, referenciaDibujable, texto, valorDe } from "./base"

export function opcionBarras(d: DatosGrafica, c: Contexto): EChartsCoreOption {
  const { paleta: P, ancho, valores } = c
  const n = d.series.length
  const movil = ancho < MOVIL
  const cien = d.tipo === "apiladas_100"
  const horizontal = d.tipo === "barras_h" || d.tipo === "barras_h_apiladas" || cien
  const apila = d.tipo !== "barras_h" && d.tipo !== "barras"
  const colores = coloresDeSerie(d.color, P, n)
  const color = (i: number) => colores[i % colores.length] ?? P.m1
  const porCategoria = d.color === "concepto" ? porConcepto(d.categorias, P) : null
  const T = texto(P)
  // Al 100 %: cada categoría suma lo que sí tiene dato; el valor original viaja para el globo.
  const totales = cien ? d.categorias.map((_, j) => d.series.reduce((suma, s) => suma + (s.datos[j] ?? 0), 0)) : []

  const categorias = {
    type: "category",
    data: d.categorias,
    inverse: horizontal,
    axisTick: { show: false },
    axisLine: { lineStyle: { color: P.eje } },
    axisLabel: {
      ...T,
      interval: horizontal ? 0 : "auto",
      hideOverlap: true,
      ...(horizontal ? { width: movil ? 108 : Math.min(210, ancho * 0.3), overflow: "break" } : {}),
      rotate: !horizontal && movil && d.categorias.length > 6 ? 45 : 0,
    },
  }
  const valor = { ...ejeDeValor(P, movil && horizontal ? 3 : 5), max: cien ? 100 : (d.maximo ?? undefined), interval: cien ? 25 : undefined }

  const series = d.series.map((serie, i) => {
    const c0 = color(i)
    const intensidad = PASOS[n - 1 - i] ?? 1
    const datos = serie.datos.map((v, j) => {
      if (cien) {
        const total = totales[j] ?? 0
        return { value: v === null || total === 0 ? null : Math.round((v / total) * 1000) / 10, original: v }
      }
      if (!porCategoria) return v
      // Periodos anteriores, más claros; el más reciente, el color pleno del concepto.
      const delConcepto = porCategoria[j] ?? P.m1
      const tono = intensidad === 1 ? delConcepto : mezcla(delConcepto, P.tarjeta, intensidad)
      return { value: v, itemStyle: { color: metalico(tono, P, horizontal) } }
    })
    const unaSerie = d.color === "tema" && n === 1 ? P.m1 : c0
    const etiqueta = cien
      ? {
          show: true,
          position: "inside",
          fontFamily: FUENTE,
          fontSize: 12,
          fontWeight: 700,
          color: tintaSobre(c0),
          formatter: (p: Punto) => {
            const v = valorDe(p).valor
            return v !== null && (v >= 13 || valores) ? `${fmt(v)} %` : ""
          },
        }
      : {
          show: valores || (n === 1 && d.categorias.length <= 10),
          position: apila ? "inside" : horizontal ? "right" : "top",
          formatter: (p: Punto) => {
            const v = valorDe(p).valor
            return v === null ? "" : fmt(Math.abs(v))
          },
          ...T,
          fontSize: 12,
          fontWeight: 700,
          color: apila ? tintaSobre(c0) : P.tinta,
        }
    return {
      name: serie.nombre,
      type: "bar",
      data: datos,
      stack: apila ? "total" : undefined,
      barMaxWidth: horizontal ? (apila ? 26 : n > 1 ? 14 : 20) : 48,
      barGap: "12%",
      emphasis: { focus: "series" },
      itemStyle: {
        color: apila ? c0 : metalico(unaSerie, P, horizontal),
        borderColor: P.tarjeta,
        borderWidth: apila ? 1 : 0,
        borderRadius: apila ? 0 : horizontal ? [0, 5, 5, 0] : [5, 5, 0, 0],
      },
      label: etiqueta,
    }
  })

  // La cifra nacional: una marca gris corta sobre cada barra (solo barras de una serie, sin apilar).
  const ref = apila ? null : referenciaDibujable(d)
  const nacional = ref
    ? [
        {
          name: NACIONAL,
          type: "scatter",
          data: ref.flatMap((v, j) => (v === null ? [] : [{ value: horizontal ? [v, j] : [j, v], nacional: v }])),
          symbol: "rect",
          symbolSize: horizontal ? [3, 18] : [18, 3],
          itemStyle: { color: P.ref },
          emphasis: { disabled: true },
          z: 3,
        },
      ]
    : []

  const conLeyenda = n > 1
  return {
    ...base(c),
    color: colores,
    tooltip: globoDeEje(P, {
      puntero: "shadow",
      colorDe: (p) => porCategoria?.[p.dataIndex] ?? color(p.seriesIndex ?? 0),
      unidad: cien ? "%" : d.unidad,
      unidadOriginal: cien && d.unidad !== "%" ? d.unidad : undefined,
    }),
    grid: { left: 4, right: horizontal ? (n === 1 ? 48 : 20) : 16, top: conLeyenda ? 40 : 18, bottom: 4 },
    legend: conLeyenda ? leyenda(P, "roundRect") : undefined,
    xAxis: horizontal ? valor : categorias,
    yAxis: horizontal ? categorias : valor,
    series: [...series, ...nacional],
  }
}

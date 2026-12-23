/**
 * Dona con cifra al centro: el total con su unidad, o la parte mayor en porcentaje. Las categorías sin dato no
 * entran al anillo (no son cero) y los porcentajes se calculan sobre lo que sí tiene dato. La leyenda lleva el
 * nombre y el porcentaje de cada parte, así el color no es lo único que las distingue.
 */
import type { EChartsCoreOption } from "echarts/core"

import { diagonal, mezcla, PASOS } from "../../colores"
import { base, cajaGlobo, type Contexto, cuadro, type DatosGrafica, esc, fmt, FUENTE, FUENTE_TITULO, MOVIL, type Punto, texto } from "./base"

const pct = (parte: number, total: number) => (total === 0 ? 0 : Math.round((parte / total) * 1000) / 10)

export function opcionDona(d: DatosGrafica, c: Contexto): EChartsCoreOption {
  const { paleta: P, ancho, alto, valores } = c
  const T = texto(P)
  const serie = d.series[0]
  const partes = d.categorias
    .map((nombre, i) => ({ nombre, valor: serie?.datos[i] ?? null }))
    .filter((p): p is { nombre: string; valor: number } => p.valor !== null)
  const total = partes.reduce((suma, p) => suma + p.valor, 0)
  const colores = d.color === "ordinal" ? PASOS.map((p) => mezcla(P.m1, P.tarjeta, p)) : P.cat
  const color = (i: number) => colores[i % colores.length] ?? P.m1

  const deLado = ancho >= MOVIL && ancho >= 440
  const cx = deLado ? ancho * 0.32 : ancho / 2
  const cy = deLado ? alto / 2 : alto * 0.42
  const radio = Math.max(0, Math.min(deLado ? ancho * 0.28 : ancho * 0.36, deLado ? alto * 0.44 : alto * 0.34))
  const mayor = partes.reduce<{ nombre: string; valor: number } | null>((m, p) => (m === null || p.valor > m.valor ? p : m), null)
  const [grande, chico] =
    d.centro === "total" ? [fmt(total), d.unidad] : mayor ? [`${fmt(pct(mayor.valor, total))} %`, mayor.nombre.toLowerCase()] : ["", ""]

  return {
    ...base(c),
    tooltip: {
      ...cajaGlobo(P),
      trigger: "item",
      formatter: (p: Punto) =>
        `${cuadro(color(p.dataIndex))}<b>${esc(p.name)}</b><br>${typeof p.value === "number" ? fmt(p.value) : ""} ${esc(d.unidad)} · ${fmt(p.percent ?? 0)} %` +
        (serie ? `<br><span style="opacity:.75">${esc(serie.nombre)}</span>` : ""),
    },
    legend: {
      orient: deLado ? "vertical" : "horizontal",
      ...(deLado ? { right: 0, top: "middle" } : { bottom: 0, left: "center" }),
      icon: "roundRect",
      itemWidth: 12,
      itemHeight: 10,
      itemGap: deLado ? 12 : 10,
      textStyle: { ...T, color: P.tinta },
      formatter: (nombre: string) => {
        const parte = partes.find((p) => p.nombre === nombre)
        return parte ? `${nombre}  ${fmt(pct(parte.valor, total))} %` : nombre
      },
    },
    graphic: [
      {
        type: "text",
        x: cx,
        y: cy,
        style: {
          text: `{a|${grande}}\n{b|${chico}}`,
          align: "center",
          verticalAlign: "middle",
          rich: {
            a: {
              fontFamily: FUENTE_TITULO,
              fontSize: Math.max(20, Math.min(34, radio * 0.36)),
              fontWeight: 800,
              fill: P.tinta,
              lineHeight: Math.max(24, Math.min(38, radio * 0.4)),
            },
            b: { fontFamily: FUENTE, fontSize: 12, fill: P.tinta2, width: radio * 1.1, overflow: "break", align: "center" },
          },
        },
      },
    ],
    series: [
      {
        type: "pie",
        name: d.titulo,
        center: [cx, cy],
        radius: [radio * 0.62, radio],
        avoidLabelOverlap: true,
        padAngle: 1.5,
        itemStyle: { borderRadius: 6, borderColor: P.tarjeta, borderWidth: 2 },
        label: { show: valores, position: "outside", formatter: (p: Punto) => (typeof p.value === "number" ? fmt(p.value) : ""), ...T, fontWeight: 700, color: P.tinta },
        labelLine: { show: valores, length: 8, length2: 8 },
        emphasis: { scale: true, scaleSize: 6 },
        data: partes.map((p, i) => ({ name: p.nombre, value: p.valor, itemStyle: { color: diagonal(color(i), P) } })),
      },
    ],
  }
}

/**
 * Opciones de ECharts del tablero y el trazo SVG del mosaico. Los colores se leen de las variables CSS del
 * tablero (`leerColores`), así que la gráfica sigue a la hoja de estilos. Solo se describe: «más alto», «más
 * bajo», nunca «mejor» o «peor» (el sentido del dato no viaja aquí).
 */
import type { EChartsCoreOption } from "echarts/core"

import { formatearValor } from "../territorial/formato"

export interface Colores {
  c1: string
  c2: string
  c3: string
  c4: string
  ref: string
  punto: string
  tinta: string
  tinta2: string
  eje: string
  rejilla: string
  tarjeta: string
  borde: string
}

const VARIABLES: Record<keyof Colores, string> = {
  c1: "--tab-c1",
  c2: "--tab-c2",
  c3: "--tab-c3",
  c4: "--tab-c4",
  ref: "--tab-ref",
  punto: "--tab-punto",
  tinta: "--tab-tinta",
  tinta2: "--tab-tinta2",
  eje: "--tab-eje",
  rejilla: "--tab-rejilla",
  tarjeta: "--tab-tarjeta",
  borde: "--tab-borde",
}

/** Colores por omisión (los de la guía) si la hoja de estilos aún no se aplicó (pruebas de unidad). */
const POR_OMISION: Colores = {
  c1: "#C8102E",
  c2: "#2B6CB0",
  c3: "#C27A12",
  c4: "#00875A",
  ref: "#64748B",
  punto: "#7A8AA0",
  tinta: "#1A222D",
  tinta2: "#475569",
  eje: "#CBD5E1",
  rejilla: "#EEF2F6",
  tarjeta: "#FFFFFF",
  borde: "#E2E8F0",
}

export function leerColores(elemento: Element): Colores {
  const estilo = getComputedStyle(elemento)
  const salida = { ...POR_OMISION }
  for (const [clave, variable] of Object.entries(VARIABLES) as [keyof Colores, string][]) {
    const valor = estilo.getPropertyValue(variable).trim()
    if (valor) salida[clave] = valor
  }
  return salida
}

const valor = (n: number, unidad: string) => formatearValor(String(n), unidad)

function base(c: Colores, animar: boolean): EChartsCoreOption {
  return {
    animation: animar,
    animationDuration: 650,
    animationEasing: "cubicOut",
    animationDurationUpdate: animar ? 450 : 0,
    textStyle: { fontFamily: "DM Sans, system-ui, sans-serif", fontSize: 12, color: c.tinta2 },
  }
}

const tooltip = (c: Colores) => ({
  confine: true,
  backgroundColor: c.tarjeta,
  borderColor: c.borde,
  textStyle: { color: c.tinta, fontSize: 13 },
})

const escapar = (texto: string) => texto.replace(/[&<>"]/g, (x) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[x] ?? x)

export interface PuntoSerie {
  periodo: string
  valor: number | null
  estatal: number | null
}

/** Evolución de un municipio (línea roja) contra el estado (línea punteada gris), si el dato no es un total. */
export function opcionEvolucion(
  puntos: PuntoSerie[],
  { nombre, unidad, conEstado }: { nombre: string; unidad: string; conEstado: boolean },
  c: Colores,
  animar: boolean,
): EChartsCoreOption {
  const series: Record<string, unknown>[] = [
    {
      id: "municipio",
      name: nombre,
      type: "line",
      data: puntos.map((p) => p.valor),
      symbol: "circle",
      symbolSize: 9,
      connectNulls: false,
      lineStyle: { width: 3, color: c.c1 },
      itemStyle: { color: c.c1, borderColor: c.tarjeta, borderWidth: 2 },
      z: 3,
    },
  ]
  if (conEstado)
    series.push({
      id: "estado",
      name: "Zacatecas",
      type: "line",
      data: puntos.map((p) => p.estatal),
      symbol: "none",
      lineStyle: { width: 2, type: "dashed", color: c.ref },
      itemStyle: { color: c.ref },
      z: 2,
    })
  return {
    ...base(c, animar),
    grid: { left: 8, right: 16, top: 14, bottom: 6, containLabel: true },
    xAxis: {
      type: "category",
      data: puntos.map((p) => p.periodo),
      axisLine: { lineStyle: { color: c.eje } },
      axisTick: { show: false },
      axisLabel: { color: c.tinta2, fontSize: 12 },
    },
    yAxis: {
      type: "value",
      scale: true,
      splitNumber: 3,
      axisLabel: { color: c.tinta2, fontSize: 12, formatter: (v: number) => valor(v, unidad) },
      splitLine: { lineStyle: { color: c.rejilla } },
    },
    tooltip: { ...tooltip(c), trigger: "axis", valueFormatter: (v: number | null) => (v === null ? "Sin dato" : valor(v, unidad)) },
    series,
  }
}

export interface TerritorioBarra {
  letra: string
  nombre: string
  valor: number | null
  color: string
}

/** Comparar: una barra por territorio con su letra (A a D; el estado, «Estado» en gris). */
export function opcionComparar(territorios: TerritorioBarra[], unidad: string, c: Colores, animar: boolean): EChartsCoreOption {
  return {
    ...base(c, animar),
    grid: { left: 6, right: 10, top: 26, bottom: 4, containLabel: true },
    xAxis: {
      type: "category",
      data: territorios.map((t) => t.letra),
      axisTick: { show: false },
      axisLine: { lineStyle: { color: c.eje } },
      axisLabel: { color: c.tinta, fontSize: 14, fontWeight: 700, interval: 0 },
    },
    yAxis: {
      type: "value",
      min: 0,
      splitNumber: 3,
      axisLabel: { color: c.tinta2, fontSize: 12, formatter: (v: number) => valor(v, unidad) },
      splitLine: { lineStyle: { color: c.rejilla } },
    },
    tooltip: {
      ...tooltip(c),
      trigger: "item",
      formatter: (p: { dataIndex: number; value: number | null }) => {
        const t = territorios[p.dataIndex]
        return t ? `<b>${escapar(`${t.letra}. ${t.nombre}`)}</b><br>${p.value === null ? "Sin dato" : valor(p.value, unidad)}` : ""
      },
    },
    series: [
      {
        id: "barras",
        type: "bar",
        barMaxWidth: 56,
        data: territorios.map((t) => ({ value: t.valor, itemStyle: { color: t.color, borderRadius: [4, 4, 0, 0] } })),
        label: {
          show: true,
          position: "top",
          fontSize: 13,
          fontWeight: 700,
          color: c.tinta,
          formatter: (p: { value: number | null }) => (p.value === null ? "" : valor(p.value, unidad)),
        },
      },
    ],
  }
}

export interface BarraMunicipio {
  nombre: string
  valor: number | null
  elegido: boolean
  lugar: string | null
}

/** Alto de cada renglón de las barras de los 58 (más alto en el teléfono, para tocar y leer). */
export const altoRenglon = (ancho: number) => (ancho <= 600 ? 28 : 25)

/** Los municipios en barras horizontales, en el orden recibido; el elegido en rojo y el estado como línea. */
export function opcionBarras58(
  municipios: BarraMunicipio[],
  { unidad, estatal }: { unidad: string; estatal: number | null },
  c: Colores,
  ancho: number,
  animar: boolean,
): EChartsCoreOption {
  const angosto = ancho <= 600
  const serie: Record<string, unknown> = {
    id: "barras",
    type: "bar",
    barWidth: Math.round(altoRenglon(ancho) * 0.62),
    data: municipios.map((m) => ({
      value: m.valor,
      itemStyle: { color: m.elegido ? c.c1 : c.c2, borderRadius: [0, 4, 4, 0] },
      label: m.elegido ? { fontWeight: 700, color: c.tinta } : {},
    })),
    label: {
      show: true,
      position: "right",
      fontSize: 12,
      color: c.tinta2,
      formatter: (p: { value: number | null }) => (p.value === null ? "Sin dato" : valor(p.value, unidad)),
    },
  }
  if (estatal !== null)
    serie.markLine = { silent: true, symbol: "none", animation: false, lineStyle: { type: "dashed", color: c.ref, width: 2 }, label: { show: false }, data: [{ xAxis: estatal }] }
  return {
    ...base(c, animar),
    grid: { left: 4, right: angosto ? 64 : 76, top: 34, bottom: 6, containLabel: true },
    xAxis: {
      type: "value",
      position: "top",
      axisLabel: { color: c.tinta2, fontSize: 12, formatter: (v: number) => valor(v, unidad) },
      splitLine: { lineStyle: { color: c.rejilla } },
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: municipios.map((m) => m.nombre),
      axisTick: { show: false },
      axisLine: { lineStyle: { color: c.eje } },
      axisLabel: { color: c.tinta, fontSize: 12, interval: 0, width: angosto ? 118 : 170, overflow: "truncate" },
    },
    tooltip: {
      ...tooltip(c),
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (ps: { dataIndex: number }[]) => {
        const m = municipios[ps[0]?.dataIndex ?? -1]
        if (!m) return ""
        return `<b>${escapar(m.nombre)}</b><br>${m.valor === null ? "Sin dato" : valor(m.valor, unidad)}${m.lugar ? `<br>${m.lugar}` : ""}`
      },
    },
    series: [serie],
  }
}

/** Medidas del recuadro del mosaico (las del SVG; se estira al ancho de su celda). */
export const MINI = { ancho: 150, alto: 52, margenX: 5, margenY: 7 } as const

/**
 * El trazo de una serie en el recuadro del mosaico, con una **escala compartida** por todos (decisión del 7 dic
 * 2026): las alturas se comparan entre recuadros. Un hueco (sin dato) corta la línea.
 */
export function trazoMini(valores: (number | null)[], minimo: number, maximo: number): string {
  const n = valores.length
  if (n === 0) return ""
  const tramo = maximo - minimo || 1
  const x = (i: number) => (n === 1 ? MINI.ancho / 2 : MINI.margenX + (i * (MINI.ancho - 2 * MINI.margenX)) / (n - 1))
  const y = (v: number) => MINI.alto - MINI.margenY - ((v - minimo) / tramo) * (MINI.alto - 2 * MINI.margenY)
  let trazo = ""
  let abierto = false
  valores.forEach((v, i) => {
    if (v === null) {
      abierto = false
      return
    }
    trazo += `${abierto ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`
    abierto = true
  })
  return trazo
}

/** Mínimo y máximo de todas las series (con un margen), para la escala compartida del mosaico. */
export function escalaCompartida(series: (number | null)[][]): { minimo: number; maximo: number } {
  const todos = series.flat().filter((v): v is number => v !== null)
  if (todos.length === 0) return { minimo: 0, maximo: 1 }
  const minimo = Math.min(...todos)
  const maximo = Math.max(...todos)
  const margen = (maximo - minimo || Math.abs(maximo) || 1) * 0.08
  return { minimo: minimo - margen, maximo: maximo + margen }
}

/**
 * Gráficas de UI-09 como funciones puras (guía de diseño, 10 nov): tendencia con color = actor y forma = casa,
 * la línea une solo puntos de la misma casa y no hay promedio (decisión (e) del 10 nov; R10, R11); barra vertical
 * de margen de error y punto hueco donde la casa no publicó margen («sin margen publicado»: no se inventa);
 * saldo contra conocimiento en dispersión; candidato contra partido en barras pareadas.
 */
import type { EChartsCoreOption } from "echarts/core"

import { formatearFecha } from "../territorial/formato"
import type { CandidatoPartido, Ficha, Serie } from "./datos"

/** Paleta de gráficos en orden fijo (guía de diseño, 2 nov). Hasta cinco actores a la vez. */
export const COLORES = ["#C8102E", "#2B6CB0", "#C27A12", "#00875A", "#7C3AED"] as const
export const COLOR_BASE = "#64748B"
export const MAX_ACTORES = COLORES.length

/** Una forma por casa. El texto es el mismo símbolo para la leyenda en HTML. */
export const SIMBOLOS = [
  { simbolo: "circle", rotar: 0, texto: "●" },
  { simbolo: "diamond", rotar: 0, texto: "◆" },
  { simbolo: "triangle", rotar: 0, texto: "▲" },
  { simbolo: "rect", rotar: 0, texto: "■" },
  { simbolo: "triangle", rotar: 180, texto: "▼" },
  { simbolo: "path://M50,0 L61,35 L98,35 L68,57 L79,91 L50,70 L21,91 L32,57 L2,35 L39,35 Z", rotar: 0, texto: "★" },
  { simbolo: "path://M35,0 H65 V35 H100 V65 H65 V100 H35 V65 H0 V35 H35 Z", rotar: 0, texto: "✚" },
  { simbolo: "arrow", rotar: 0, texto: "➤" },
] as const
export type Simbolo = (typeof SIMBOLOS)[number]

export const SALDO = "saldo"
export const CONOCIMIENTO = "conocimiento"
/** Línea vertical de referencia del cuadrante: la mitad de la población que conoce al actor. */
export const CORTE_CONOCIMIENTO = 50

export interface PuntoGrafica {
  encuesta: string
  casa: string
  actor: string
  actorNombre: string
  escenario: string
  fecha: string
  tipoFecha: string
  valor: number
  margen: number | null
  inferior: number | null
  superior: number | null
  origen: string
}

export interface Leyendas {
  actores: { clave: string; nombre: string; color: string }[]
  casas: { clave: string; simbolo: Simbolo }[]
}

const num = (v: string | number | null | undefined): number | null => (v === null || v === undefined || v === "" ? null : Number(v))

export function formatoPct(v: number | null): string {
  if (v === null) return "—"
  return `${v.toLocaleString("es-MX", { maximumFractionDigits: 1 })} %`
}

const NOMBRE_MES = new Intl.DateTimeFormat("es-MX", { month: "long", year: "numeric", timeZone: "UTC" })
/** «2026-10» como «octubre de 2026»; lo que no es un mes, «Sin fecha». */
export const nombreMes = (m: string) => (/^\d{4}-\d{2}$/.test(m) ? NOMBRE_MES.format(new Date(`${m}-01T00:00:00Z`)) : "Sin fecha")

/** Deja en cada serie solo los puntos del mes dado («AAAA-MM»); con mes vacío, todo. */
export function seriesDelMes<T extends Serie>(series: readonly T[], mes: string): T[] {
  if (mes === "") return [...series]
  return series.map((s) => ({ ...s, puntos: s.puntos.filter((p) => p.fecha.slice(0, 7) === mes) })).filter((s) => s.puntos.length > 0)
}

export function formatoPuntos(v: number): string {
  const signo = v > 0 ? "+" : v < 0 ? "−" : ""
  return `${signo}${Math.abs(v).toLocaleString("es-MX", { maximumFractionDigits: 1 })}`
}

/** Colores por actor en el orden en que se eligieron; formas por casa en orden alfabético (estables). */
export function leyendas(actores: readonly { clave: string; nombre: string }[], casas: readonly string[]): Leyendas {
  return {
    actores: actores.slice(0, MAX_ACTORES).map((a, i) => ({ ...a, color: COLORES[i] ?? COLOR_BASE })),
    casas: [...new Set(casas)].sort((a, b) => a.localeCompare(b, "es")).map((clave, i) => ({ clave, simbolo: SIMBOLOS[i % SIMBOLOS.length] ?? SIMBOLOS[0] })),
  }
}

export function puntosDe(series: readonly Serie[], filtro: { escenario?: string; metrica: string; actores?: readonly string[] }): PuntoGrafica[] {
  return series
    .filter((s) => s.metrica === filtro.metrica && (filtro.escenario === undefined || s.escenario === filtro.escenario))
    .filter((s) => !filtro.actores || filtro.actores.includes(s.actor))
    .flatMap((s) =>
      s.puntos.map((p) => ({
        encuesta: p.encuesta_id,
        casa: p.casa,
        actor: s.actor,
        actorNombre: s.actor_nombre,
        escenario: s.escenario,
        fecha: p.fecha,
        tipoFecha: p.tipo_fecha,
        valor: Number(p.valor),
        margen: num(p.margen),
        inferior: num(p.inferior),
        superior: num(p.superior),
        origen: p.origen,
      })),
    )
    .sort((a, b) => a.fecha.localeCompare(b.fecha) || a.actor.localeCompare(b.actor))
}

const ROTULO_FECHA: Record<string, string> = {
  levantamiento: "fin del levantamiento",
  publicacion: "fecha de publicación de la nota",
}

export function textoPunto(p: PuntoGrafica, nombreCasa: string): string {
  const margen = p.margen === null ? "sin margen publicado" : `margen ± ${formatoPct(p.margen)}`
  return `${p.actorNombre} · ${nombreCasa} · ${formatearFecha(p.fecha)} (${ROTULO_FECHA[p.tipoFecha] ?? p.tipoFecha}): ${formatoPct(p.valor)}, ${margen}`
}

const SIN_LINEA_ACTOR = { color: COLOR_BASE, simbolo: SIMBOLOS[0] }

function estiloPunto(p: PuntoGrafica, color: string) {
  // Hueco donde no hay margen: el lector ve que falta la barra porque la casa no la publicó.
  return p.margen === null ? { color: "#FFFFFF", borderColor: color, borderWidth: 2 } : { color, borderColor: color, borderWidth: 1 }
}

/** Tendencia: una línea por actor y casa (nunca entre casas). */
export function opcionTendencia(
  puntos: readonly PuntoGrafica[],
  ley: Leyendas,
  nombreCasa: (clave: string) => string,
): { opcion: EChartsCoreOption; descripcion: string } {
  const color = new Map(ley.actores.map((a) => [a.clave, a.color]))
  const forma = new Map(ley.casas.map((c) => [c.clave, c.simbolo]))
  const grupos = new Map<string, { p0: PuntoGrafica; ps: PuntoGrafica[] }>()
  for (const p of puntos) {
    const g = grupos.get(`${p.actor}|${p.casa}`)
    if (g) g.ps.push(p)
    else grupos.set(`${p.actor}|${p.casa}`, { p0: p, ps: [p] })
  }
  const lineas = [...grupos.values()].map(({ p0, ps }) => {
    const c = color.get(p0.actor) ?? SIN_LINEA_ACTOR.color
    const s = forma.get(p0.casa) ?? SIN_LINEA_ACTOR.simbolo
    return {
      type: "line",
      name: `${p0.actorNombre} · ${nombreCasa(p0.casa)}`,
      symbol: s.simbolo,
      symbolRotate: s.rotar,
      symbolSize: 12,
      lineStyle: { color: c, width: 3 },
      color: c,
      z: 3,
      endLabel: {
        show: true,
        fontSize: 13,
        fontWeight: 700,
        color: c,
        formatter: (p: { value?: unknown }) => (Array.isArray(p.value) ? formatoPct(Number(p.value[1])) : ""),
      },
      data: ps.map((p) => ({ value: [p.fecha, p.valor], itemStyle: estiloPunto(p, c), texto: textoPunto(p, nombreCasa(p.casa)) })),
    }
  })
  const conMargen = puntos.filter((p) => p.inferior !== null && p.superior !== null)
  const barras = {
    type: "custom",
    name: "Margen de error",
    z: 2,
    silent: true,
    data: conMargen.map((p) => [p.fecha, p.inferior, p.superior, color.get(p.actor) ?? COLOR_BASE]),
    renderItem: (_params: unknown, api: { value: (i: number) => number | string; coord: (v: unknown[]) => number[] }) => {
      const arriba = api.coord([api.value(0), api.value(2)])
      const abajo = api.coord([api.value(0), api.value(1)])
      const stroke = String(api.value(3))
      const [x, y1] = arriba as [number, number]
      const y2 = (abajo as [number, number])[1]
      const linea = (x1: number, ya: number, x2: number, yb: number) => ({
        type: "line",
        shape: { x1, y1: ya, x2, y2: yb },
        style: { stroke, lineWidth: 1.5, opacity: 0.6 },
      })
      return { type: "group", children: [linea(x, y1, x, y2), linea(x - 4, y1, x + 4, y1), linea(x - 4, y2, x + 4, y2)] }
    },
  }
  const maximo = Math.max(10, ...puntos.map((p) => p.superior ?? p.valor))
  const opcion: EChartsCoreOption = {
    animation: false,
    grid: { left: 8, right: 56, top: 44, bottom: 8, containLabel: true },
    legend: { top: 0, type: "scroll", data: lineas.map((l) => l.name), textStyle: { fontSize: 12 } },
    xAxis: { type: "time", axisLabel: { fontSize: 12 } },
    yAxis: { type: "value", min: 0, max: Math.min(100, Math.ceil((maximo + 5) / 5) * 5), axisLabel: { fontSize: 12, formatter: "{value} %" } },
    tooltip: { trigger: "item", formatter: (p: { data?: { texto?: string } }) => p.data?.texto ?? "" },
    series: [barras, ...lineas],
  }
  const casas = new Set(puntos.map((p) => p.casa)).size
  const sinMargen = puntos.filter((p) => p.margen === null).length
  const descripcion =
    puntos.length === 0
      ? "Sin puntos para esta selección."
      : `Tendencia con ${puntos.length} puntos de ${casas} casas. Cada línea une solo encuestas de la misma casa; no hay promedio. ` +
        `${sinMargen} puntos sin margen publicado. La tabla de abajo trae cada valor.`
  return { opcion, descripcion }
}

// --------------------------------------------------------------------------------- saldo y conocimiento

export interface FilaSaldo {
  encuesta: string
  casa: string
  fecha: string
  escenario: string
  actor: string
  actorNombre: string
  saldo: number
  origen: string
  conocimiento: number | null
}

export function filasSaldo(series: readonly Serie[], actores?: readonly string[]): FilaSaldo[] {
  const conocimiento = new Map(
    puntosDe(series, { metrica: CONOCIMIENTO, actores }).map((p) => [`${p.encuesta}|${p.escenario}|${p.actor}`, p.valor]),
  )
  return puntosDe(series, { metrica: SALDO, actores }).map((p) => ({
    encuesta: p.encuesta,
    casa: p.casa,
    fecha: p.fecha,
    escenario: p.escenario,
    actor: p.actor,
    actorNombre: p.actorNombre,
    saldo: p.valor,
    origen: p.origen,
    conocimiento: conocimiento.get(`${p.encuesta}|${p.escenario}|${p.actor}`) ?? null,
  }))
}

export function opcionSaldo(
  filas: readonly FilaSaldo[],
  ley: Leyendas,
  nombreCasa: (clave: string) => string,
): { opcion: EChartsCoreOption; descripcion: string } {
  const color = new Map(ley.actores.map((a) => [a.clave, a.color]))
  const dibujables = filas.filter((f) => f.conocimiento !== null)
  const series = ley.casas
    .map((c) => ({
      type: "scatter",
      name: nombreCasa(c.clave),
      symbol: c.simbolo.simbolo,
      symbolRotate: c.simbolo.rotar,
      symbolSize: 12,
      data: dibujables
        .filter((f) => f.casa === c.clave)
        .map((f) => ({
          value: [f.conocimiento, f.saldo],
          itemStyle: { color: color.get(f.actor) ?? COLOR_BASE },
          label: { show: true, formatter: f.actorNombre, position: "right", fontSize: 12, color: "#1A222D" },
          texto: `${f.actorNombre} · ${nombreCasa(f.casa)} · ${formatearFecha(f.fecha)}: conocimiento ${formatoPct(f.conocimiento)}, saldo ${formatoPuntos(f.saldo)} (${f.origen === "publicado" ? "publicado por la casa" : "calculado: buena − mala"})`,
        })),
    }))
    .filter((s) => s.data.length > 0)
  const tope = Math.max(10, Math.ceil((Math.max(0, ...dibujables.map((f) => Math.abs(f.saldo))) + 5) / 10) * 10)
  const rotulo = (x: number, y: number, texto: string) => ({
    value: [x, y],
    label: { show: true, formatter: texto, color: "#475569", fontSize: 12, position: "inside" },
  })
  const opcion: EChartsCoreOption = {
    animation: false,
    grid: { left: 8, right: 48, top: 36, bottom: 32, containLabel: true },
    xAxis: { type: "value", name: "Conocimiento (%)", nameLocation: "middle", nameGap: 28, min: 0, max: 100, axisLabel: { fontSize: 12 }, splitLine: { show: false } },
    yAxis: {
      type: "value",
      name: "Saldo (puntos)",
      nameLocation: "end",
      nameTextStyle: { align: "left", fontSize: 12, color: "#475569" },
      min: -tope,
      max: tope,
      axisLabel: { fontSize: 12 },
      splitLine: { show: false },
    },
    tooltip: { trigger: "item", formatter: (p: { data?: { texto?: string } }) => p.data?.texto ?? "" },
    series: [
      ...series,
      {
        type: "scatter",
        silent: true,
        tooltip: { show: false },
        symbolSize: 0,
        z: 1,
        data: [
          rotulo(75, tope * 0.85, "Muy conocido\nsaldo positivo"),
          rotulo(25, tope * 0.85, "Poco conocido\nsaldo positivo"),
          rotulo(75, -tope * 0.85, "Muy conocido\nsaldo negativo"),
          rotulo(25, -tope * 0.85, "Poco conocido\nsaldo negativo"),
        ],
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          lineStyle: { color: COLOR_BASE, type: "dashed", width: 1.5 },
          data: [{ yAxis: 0 }, { xAxis: CORTE_CONOCIMIENTO }],
        },
      },
    ],
  }
  const sin = filas.length - dibujables.length
  const descripcion = `Saldo de opinión contra conocimiento: ${dibujables.length} puntos. ${sin} saldos sin conocimiento publicado no se dibujan; están en la tabla.`
  return { opcion, descripcion }
}

// ----------------------------------------------------------------------------- candidato contra partido

export interface FilaCandidatoPartido extends CandidatoPartido {
  casa: string
  fecha: string | null
  etiqueta: string
}

export function filasCandidatoPartido(
  diferencias: readonly CandidatoPartido[],
  fichas: readonly Ficha[],
  nombreCasa: (clave: string) => string,
): FilaCandidatoPartido[] {
  const porId = new Map(fichas.map((f) => [f.encuesta_id, f]))
  return diferencias
    .map((d) => {
      const f = porId.get(d.encuesta_id)
      const casa = f?.casa ?? ""
      const fecha = f?.fecha_serie ?? null
      return { ...d, casa, fecha, etiqueta: `${nombreCasa(casa)} · ${fecha ? formatearFecha(fecha) : "sin fecha"}` }
    })
    .sort((a, b) => (a.fecha ?? "").localeCompare(b.fecha ?? ""))
}

/** Diferencia grande de una fila compacta, como «+7 pts». */
export function textoPuntos(v: number): string {
  return `${formatoPuntos(v)} pts`
}

/** Veredicto en palabras de una diferencia contra el margen publicado. */
export function veredictoDiferencia(f: CandidatoPartido): string {
  if (f.supera_margen === null) return "Sin margen publicado"
  const margen = `±${Number(f.margen).toLocaleString("es-MX", { maximumFractionDigits: 1 })}`
  return f.supera_margen ? `Supera el margen (${margen})` : `No supera el margen (${margen})`
}

// ------------------------------------------------------------------------------ la última de cada casa

export interface FilaUltima {
  actor: string
  nombre: string
  valor: number
  margen: number | null
  inferior: number | null
  superior: number | null
}

export type TipoVeredicto = "empate" | "ventaja" | "sin_margen" | "unico"

/** Un escenario de una encuesta: sus actores de mayor a menor y el veredicto entre los dos primeros. */
export interface VistaEscenario {
  escenario: string
  escenarioNombre: string
  metrica: string
  filas: FilaUltima[]
  /** Margen publicado de la encuesta (el del primer actor que lo trae), o null. */
  margen: number | null
  veredicto: TipoVeredicto
  diferencia: number | null
}

export interface UltimaCasa extends VistaEscenario {
  casa: string
  encuesta: string
  fecha: string
  tipoFecha: string
}

/** Una encuesta de una casa con todos sus escenarios de candidato; el primero es el que se muestra de entrada. */
export interface EncuestaCasa {
  casa: string
  encuesta: string
  fecha: string
  tipoFecha: string
  vistas: VistaEscenario[]
}

function armarVista(g: { metrica: string; escenario: string; escenarioNombre: string; filas: FilaUltima[] }): VistaEscenario {
  const filas = [...g.filas].sort((a, b) => b.valor - a.valor || a.nombre.localeCompare(b.nombre, "es"))
  const margen = filas.find((f) => f.margen !== null)?.margen ?? null
  const [primero, segundo] = filas
  let veredicto: TipoVeredicto = "unico"
  let diferencia: number | null = null
  if (primero && segundo) {
    diferencia = Math.round((primero.valor - segundo.valor) * 10) / 10
    veredicto = margen === null ? "sin_margen" : diferencia <= margen ? "empate" : "ventaja"
  }
  return { escenario: g.escenario, escenarioNombre: g.escenarioNombre, metrica: g.metrica, filas, margen, veredicto, diferencia }
}

/**
 * Todas las encuestas de candidato agrupadas por casa, de la más reciente a la más vieja. Cada encuesta trae sus
 * escenarios ordenados: intención bruta primero, luego el que tiene más actores. Nunca promedia ni combina (R10, R11).
 */
export function encuestasPorCasa(series: readonly Serie[]): Map<string, EncuestaCasa[]> {
  type Grupo = { metrica: string; escenario: string; escenarioNombre: string; filas: FilaUltima[] }
  const candidatas = series.filter((s) => s.grupo === "candidato")
  const encuestas = new Map<string, { casa: string; encuesta: string; fecha: string; tipoFecha: string; grupos: Map<string, Grupo> }>()
  for (const s of candidatas) {
    for (const p of s.puntos) {
      const clave = `${p.casa}|${p.encuesta_id}`
      const e = encuestas.get(clave) ?? { casa: p.casa, encuesta: p.encuesta_id, fecha: p.fecha, tipoFecha: p.tipo_fecha, grupos: new Map<string, Grupo>() }
      const cg = `${s.metrica}|${s.escenario}`
      const g: Grupo = e.grupos.get(cg) ?? { metrica: s.metrica, escenario: s.escenario, escenarioNombre: s.escenario_nombre, filas: [] }
      if (!g.filas.some((f) => f.actor === s.actor)) {
        g.filas.push({ actor: s.actor, nombre: s.actor_nombre, valor: Number(p.valor), margen: num(p.margen), inferior: num(p.inferior), superior: num(p.superior) })
      }
      e.grupos.set(cg, g)
      encuestas.set(clave, e)
    }
  }
  const porCasa = new Map<string, EncuestaCasa[]>()
  for (const e of encuestas.values()) {
    const vistas = [...e.grupos.values()]
      .sort(
        (a, b) =>
          Number(b.metrica === "intencion_bruta") - Number(a.metrica === "intencion_bruta") ||
          b.filas.length - a.filas.length ||
          a.escenario.localeCompare(b.escenario, "es"),
      )
      .map(armarVista)
    const lista = porCasa.get(e.casa) ?? []
    lista.push({ casa: e.casa, encuesta: e.encuesta, fecha: e.fecha, tipoFecha: e.tipoFecha, vistas })
    porCasa.set(e.casa, lista)
  }
  for (const lista of porCasa.values()) lista.sort((a, b) => b.fecha.localeCompare(a.fecha) || b.encuesta.localeCompare(a.encuesta))
  return porCasa
}

/**
 * La encuesta más reciente de cada casa (preferencia por candidato), con un solo escenario y una sola métrica
 * (intención bruta si existe; si no, el escenario con más actores). Nunca promedia ni combina casas (R10, R11).
 */
export function ultimasPorCasa(series: readonly Serie[]): UltimaCasa[] {
  const salida: UltimaCasa[] = []
  for (const [casa, lista] of encuestasPorCasa(series)) {
    const u = lista[0]
    const vista = u?.vistas[0]
    if (!u || !vista) continue
    salida.push({ casa, encuesta: u.encuesta, fecha: u.fecha, tipoFecha: u.tipoFecha, ...vista })
  }
  return salida.sort((a, b) => b.fecha.localeCompare(a.fecha) || a.casa.localeCompare(b.casa, "es"))
}

/**
 * Franja de empate técnico con el primero: de (valor del primero − margen) al valor del primero. Quien cae dentro
 * está a una diferencia no mayor que el margen publicado, la misma regla de la insignia. Null si no hay margen o
 * hay un solo actor.
 */
export function franjaEmpate(v: VistaEscenario): { desde: number; hasta: number; empatados: string[] } | null {
  const [primero, ...resto] = v.filas
  if (!primero || resto.length === 0 || v.margen === null) return null
  const desde = Math.max(0, primero.valor - v.margen)
  return {
    desde,
    hasta: primero.valor,
    empatados: resto.filter((f) => Math.round((primero.valor - f.valor) * 10) / 10 <= (v.margen ?? 0)).map((f) => f.actor),
  }
}

/** Insignia de texto de la franja: empate técnico, ventaja que supera el margen o falta de margen. */
export function textoVeredictoUltima(u: VistaEscenario): string | null {
  const margen = u.margen === null ? "" : `±${u.margen.toLocaleString("es-MX", { maximumFractionDigits: 1 })}`
  const dif = u.diferencia === null ? "" : u.diferencia.toLocaleString("es-MX", { maximumFractionDigits: 1 })
  switch (u.veredicto) {
    case "empate":
      return `Empate técnico dentro del margen ${margen}`
    case "ventaja":
      return `${u.filas[0]?.nombre ?? ""} adelante por ${dif} pts: supera el margen ${margen}`
    case "sin_margen":
      return "Sin margen publicado: no se puede decir si la diferencia cuenta"
    default:
      return null
  }
}

/** Si cuenta: supera el margen publicado; si no, por qué. */
export function cuentaDiferencia(f: CandidatoPartido): string {
  if (f.supera_margen === null) return "No: sin margen publicado"
  const margen = `± ${Number(f.margen).toLocaleString("es-MX", { maximumFractionDigits: 1 })}`
  return f.supera_margen ? `Sí: supera el margen (${margen})` : `No: dentro del margen (${margen})`
}

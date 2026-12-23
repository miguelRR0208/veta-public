/**
 * Lecturas y funciones puras de «Gira y cobertura» (UI-07, E11, sesión 4) y de la capa «Cobertura» del mapa.
 *
 * - `/api/gira/cobertura`: cobertura de un actor de la campaña contra el índice de prioridad (el candidato por
 *   omisión; 403 sin campaña activa).
 * - `/api/gira/visitas`: visitas públicas de todo el estado con filtros de actor y periodo (sin campaña).
 *
 * Es lo que publica la prensa, no la agenda de nadie: la fecha de una nota se rotula (R11) y el medio propio se
 * marca aparte (R8). VETA informa; no sugiere a dónde ir (decisión 19).
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Categoria, COBERTURAS, coberturaDe } from "../campana/formato"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type Cobertura = Esquemas["CoberturaSalida"]
export type FilaCobertura = Esquemas["FilaCoberturaSalida"]
export type Prioritario = Esquemas["PrioritarioSalida"]
export type VisitasEstado = Esquemas["VisitasEstadoSalida"]
export type VisitaEstado = Esquemas["VisitaEstadoSalida"]

/** `actor` nulo = el candidato de la campaña. `activa` falso = no se lee nada. */
export function useCobertura(api: Api, activa: boolean, actor: string | null): Lectura<Cobertura> | null {
  const clave = activa ? `cobertura|${actor ?? ""}` : null
  const lectura = usePorClave(clave, () =>
    clave === null
      ? null
      : api.GET("/api/gira/cobertura", { params: { query: actor ? { actor } : {} } }).then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

/** Periodos de la línea de tiempo en meses hacia atrás; 0 es todo el historial. */
export const PERIODOS_VISITAS = [3, 6, 12, 0] as const
export type PeriodoVisitas = (typeof PERIODOS_VISITAS)[number]
export const NOMBRE_PERIODO: Record<PeriodoVisitas, string> = { 3: "3 meses", 6: "6 meses", 12: "12 meses", 0: "Todo" }

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`

/** Inicio del periodo: la misma regla que la demanda (`compartido/periodos.desde_meses`); null = todo. */
export function desdeMeses(meses: number, hoy: Date): string | null {
  if (meses === 0) return null
  const total = hoy.getFullYear() * 12 + hoy.getMonth() - meses
  const anio = Math.floor(total / 12)
  const mes = total - anio * 12
  // Mismo día; si no existe en el mes de destino (31 de marzo − 1 mes), el último día de ese mes.
  const ultimo = new Date(anio, mes + 1, 0).getDate()
  return iso(new Date(anio, mes, Math.min(hoy.getDate(), ultimo)))
}

export function useVisitasEstado(api: Api, actor: string | null, desde: string | null): Lectura<VisitasEstado> | null {
  const clave = actor === null ? null : `visitas|${actor}|${desde ?? ""}`
  const lectura = usePorClave(clave, () =>
    actor === null
      ? null
      : api.GET("/api/gira/visitas", { params: { query: { actor, ...(desde ? { desde } : {}) } } }).then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

// ------------------------------------------------------------------------------------------- funciones puras

/** «hace 1 día», «hace 12 días», «hoy»; null = sin visita registrada. */
export function textoDias(dias: number | null | undefined): string {
  if (dias === null || dias === undefined) return "sin visita registrada"
  if (dias <= 0) return "hoy"
  return dias === 1 ? "hace 1 día" : `hace ${new Intl.NumberFormat("es-MX").format(dias)} días`
}

/** Cuántos municipios hay en cada clase, en el orden de la leyenda; los que no tienen clase, aparte. */
export function conteoPorClase(filas: readonly FilaCobertura[]): { categoria: Categoria; municipios: number }[] {
  return COBERTURAS.map((categoria) => ({
    categoria,
    municipios: filas.filter((f) => f.clasificacion === categoria.clave).length,
  }))
}

export type FiltroClase = "todas" | (typeof COBERTURAS)[number]["clave"]

/** Las filas de la clase elegida, en el orden de la API (por índice; sin índice al final). */
export function filtrarPorClase(filas: readonly FilaCobertura[], clase: FiltroClase): FilaCobertura[] {
  return clase === "todas" ? [...filas] : filas.filter((f) => f.clasificacion === clase)
}

/** Los temas de más a menos menciones (empate: por nombre), con su nombre del catálogo. */
export function temasOrdenados(temas: Record<string, number>, nombre: (clave: string) => string): { clave: string; nombre: string; n: number }[] {
  return Object.entries(temas)
    .map(([clave, n]) => ({ clave, nombre: nombre(clave), n }))
    .sort((a, b) => b.n - a.n || a.nombre.localeCompare(b.nombre, "es"))
}

/** Línea de tiempo: las visitas por mes (AAAA-MM), del más reciente al más antiguo y, dentro, de la más reciente. */
export function porMes(visitas: readonly VisitaEstado[]): { mes: string; visitas: VisitaEstado[] }[] {
  const grupos = new Map<string, VisitaEstado[]>()
  for (const v of visitas) {
    const mes = v.fecha.slice(0, 7)
    grupos.set(mes, [...(grupos.get(mes) ?? []), v])
  }
  return [...grupos.entries()]
    .sort(([a], [b]) => b.localeCompare(a))
    .map(([mes, lista]) => ({ mes, visitas: [...lista].sort((a, b) => b.fecha.localeCompare(a.fecha) || a.evento_id.localeCompare(b.evento_id)) }))
}

export function nombreMes(mes: string): string {
  const [anio, numero] = mes.split("-").map(Number)
  const texto = new Intl.DateTimeFormat("es-MX", { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(Date.UTC(anio ?? 2000, (numero ?? 1) - 1, 1)),
  )
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}

/** Dirección del mapa en la capa «Cobertura», con el actor elegido (el candidato no hace falta decirlo). */
export function rutaMapaCobertura(actor: string | null, candidato: string | null): string {
  const q = new URLSearchParams({ capa: "cobertura" })
  if (actor && actor !== candidato) q.set("actor", actor)
  return `/territorial?${q.toString()}`
}

export const rutaFicha = (cvegeo: string) => `/territorial?ficha=${encodeURIComponent(cvegeo)}`

export { coberturaDe }

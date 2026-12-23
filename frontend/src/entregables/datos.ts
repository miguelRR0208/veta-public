/**
 * Datos de la exportación (UI-12; RF-G-08, RT-08; E5, sesión 4). Los formatos de cada entregable son los
 * acordados en la sesión 3 (decisión AM): PNG vertical solo para el resumen municipal y los hallazgos
 * revisados; diagnóstico y escenario en PDF, con sus tablas en CSV o Excel. E9 (sesión 4): reporte semanal y ficha
 * de rival en PDF y PNG. El backend vuelve a validar todo.
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import type { DatosImpresion } from "../impresion/tipos"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type Exportacion = Esquemas["ExportacionSalida"]
export type TipoEntregable = Esquemas["SolicitudEntrada"]["tipo"]
export type Formato = Esquemas["SolicitudEntrada"]["formato"]
export type Solicitud = Esquemas["SolicitudEntrada"]
export type Opciones = Esquemas["OpcionesSalida"]

export const TIPOS_ENTREGABLE: readonly TipoEntregable[] = [
  "resumen_municipal",
  "hallazgos",
  "diagnostico",
  "escenarios",
  "reporte_semanal",
  "ficha_rival",
  "resumen_informativo",
]

/** Qué contiene cada entregable, según lo que dibuja la vista de impresión (`impresion/Impresion.tsx`). */
export const DESCRIPCION_ENTREGABLE: Record<TipoEntregable, string> = {
  resumen_municipal: "Población, superficie, lo que destaca, datos para citar, hallazgos revisados y elecciones del municipio.",
  hallazgos: "Los hallazgos revisados y vigentes, agrupados por tipo, con su confianza, su fecha de revisión y su evidencia.",
  diagnostico: "Municipios por segmento, los de mayor prioridad y la tabla de todos con su índice y su cobertura.",
  escenarios: "Cuántos municipios gana un escenario de alianza, sus supuestos y el resultado municipio por municipio.",
  reporte_semanal: "Lo que se dijo en la semana del candidato y sus rivales, alertas, propuestas nuevas y encuestas publicadas.",
  ficha_rival: "Fuerza electoral de un rival, lo que dice, sus giras y anuncios, sus propuestas y el tema por tema.",
  resumen_informativo: "Datos del municipio, prioridad y cobertura, lo que se dice y se pide ahí, y las visitas hechas.",
}

/** Los entregables de un municipio (E11: también el resumen informativo). */
export const MUNICIPALES: readonly TipoEntregable[] = ["resumen_municipal", "resumen_informativo"]

export const FORMATOS: Record<TipoEntregable, Formato[]> = {
  resumen_municipal: ["pdf", "png"],
  hallazgos: ["pdf", "png"],
  diagnostico: ["pdf", "csv", "xlsx"],
  escenarios: ["pdf", "csv", "xlsx"],
  reporte_semanal: ["pdf", "png"],
  ficha_rival: ["pdf", "png"],
  resumen_informativo: ["pdf", "png"],
}

export const NOMBRE_FORMATO: Record<Formato, string> = {
  pdf: "PDF (carta)",
  png: "PNG vertical (mensajería)",
  csv: "CSV (tabla)",
  xlsx: "Excel (tabla)",
}

export const NOMBRE_ESTADO: Record<Exportacion["estado"], string> = {
  encolada: "En cola",
  lista: "Lista",
  fallida: "Falló",
}

/** Lo que llega prellenado desde un acceso directo (ficha, capas o bandeja). */
export interface Prellenado {
  tipo: TipoEntregable
  cvegeo?: string | null
  nombre?: string | null
  escenario?: number | null
  hallazgos?: readonly string[]
  actor?: string | null
}

/** La ruta de UI-12 con lo que debe llegar prellenado. */
export function rutaEntregable(p: Prellenado): string {
  const q = new URLSearchParams({ tipo: p.tipo })
  if (p.cvegeo) q.set("cvegeo", p.cvegeo)
  if (p.nombre) q.set("nombre", p.nombre)
  if (p.escenario) q.set("escenario", String(p.escenario))
  if (p.hallazgos && p.hallazgos.length > 0) q.set("hallazgos", p.hallazgos.join(","))
  if (p.actor) q.set("actor", p.actor)
  return `/entregables?${q.toString()}`
}

/** Lee el prellenado de la dirección; lo que no tenga forma válida se ignora. */
export function leerPrellenado(busqueda: string): Prellenado {
  const q = new URLSearchParams(busqueda)
  const tipo = q.get("tipo")
  const escenario = Number(q.get("escenario"))
  return {
    tipo: TIPOS_ENTREGABLE.includes(tipo as TipoEntregable) ? (tipo as TipoEntregable) : "resumen_municipal",
    cvegeo: /^\d{5}$/.test(q.get("cvegeo") ?? "") ? q.get("cvegeo") : null,
    nombre: q.get("nombre"),
    escenario: Number.isInteger(escenario) && escenario > 0 ? escenario : null,
    hallazgos: (q.get("hallazgos") ?? "").split(",").filter((h) => /^[a-z]-\d+$/.test(h)),
    actor: /^[a-z][a-z0-9_]{0,59}$/.test(q.get("actor") ?? "") ? q.get("actor") : null,
  }
}

/** `vuelta` cambia al exportar o al consultar de nuevo el estado: obliga a leer el registro otra vez. */
export function useRegistro(api: Api, activa: boolean, vuelta: number): Lectura<Exportacion[]> | null {
  const lectura = usePorClave(activa ? vuelta : null, (clave) =>
    clave === null ? null : api.GET("/api/exportaciones", { params: { query: { limite: 50 } } }).then(({ data }) => data),
  )
  return activa ? lectura : null
}

/** Semanas cerradas y rivales de la campaña para el reporte semanal y la ficha de rival (E9). */
export function useOpciones(api: Api, activa: boolean): Lectura<Opciones> | null {
  const lectura = usePorClave(activa ? "opciones" : null, (clave) =>
    clave === null ? null : api.GET("/api/exportaciones/opciones").then(({ data }) => data),
  )
  return activa ? lectura : null
}

function mensaje(error: unknown, estado: number, porDefecto: string): string {
  const detalle = (error as { detail?: unknown } | undefined)?.detail
  if (typeof detalle === "string") return detalle
  if (estado === 403) return "Elige una campaña activa para exportar."
  return porDefecto
}

export async function pedirVistaPrevia(api: Api, s: Solicitud): Promise<{ datos: DatosImpresion } | { error: string }> {
  try {
    const { data, error, response } = await api.POST("/api/exportaciones/vista-previa", { body: s })
    if (data) return { datos: data as unknown as DatosImpresion }
    return { error: mensaje(error, response.status, "No se pudo armar la vista previa.") }
  } catch {
    return { error: "No se pudo armar la vista previa." }
  }
}

export async function exportar(api: Api, s: Solicitud): Promise<{ exportacion: Exportacion } | { error: string }> {
  try {
    const { data, error, response } = await api.POST("/api/exportaciones", { body: s })
    if (data) return { exportacion: data }
    return { error: mensaje(error, response.status, "No se pudo pedir la exportación.") }
  } catch {
    return { error: "No se pudo pedir la exportación." }
  }
}

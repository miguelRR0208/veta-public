/**
 * Lecturas de la conversación en UI-08 (E9, sesión 5; guía de diseño, 11 nov): lo que dice un actor y lo que
 * dicen de él, propuestas, ficha del rival, alertas, temas y narrativas, más sus funciones puras (periodo, filas
 * de la tabla de narrativas, filtro de la matriz). Todo es señal de quien publica, nunca opinión (R10).
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type Menciones = Esquemas["MencionesSalida"]
export type Conteo = Esquemas["ConteoSalida"]
export type Base = Esquemas["BaseSalida"]
export type Cita = Esquemas["CitaSalida"]
export type Narrativas = Esquemas["NarrativasSalida"]
export type Serie = Esquemas["SerieSalida"]
export type Alertas = Esquemas["AlertasSalida"]
export type Alerta = Esquemas["AlertaSalida"]
export type Temas = Esquemas["TemasSalida"]
export type FilaTema = Esquemas["FilaTemaSalida"]
export type PropuestasActor = Esquemas["PropuestasActorSalida"]
export type Rival = Esquemas["RivalSalida"]
export type Actividad = Esquemas["ActividadSalida"]
export type Catalogo = Esquemas["OpcionesCapturaSalida"]
export type Percepcion = Esquemas["PercepcionSalida"]
export type CitaPercepcion = Esquemas["PercepcionCitaSalida"]
export type Marca = Esquemas["MarcaRevisionSalida"]
export type ResumenLectura = Esquemas["LecturaSalida"]

// --- periodo (selector simple: ventana de la campaña, últimos 30 días, todo o personalizado)

export type EleccionPeriodo =
  | { tipo: "ventana" }
  | { tipo: "dias30" }
  | { tipo: "todo" }
  | { tipo: "personalizado"; desde: string; hasta: string }

export interface ConsultaPeriodo {
  desde?: string
  hasta?: string
  todo?: boolean
}

/** AAAA-MM-DD en la hora de Zacatecas (no en UTC: de noche, UTC ya es mañana). */
export const iso = (d: Date) => new Intl.DateTimeFormat("en-CA", { timeZone: "America/Mexico_City" }).format(d)

/** Lo que se manda a la API; null si el periodo personalizado está incompleto o al revés. */
export function consultaPeriodo(e: EleccionPeriodo, hoy: Date): ConsultaPeriodo | null {
  if (e.tipo === "ventana") return {}
  if (e.tipo === "todo") return { todo: true }
  if (e.tipo === "dias30") return { desde: iso(new Date(hoy.getTime() - 30 * 86_400_000)), hasta: iso(hoy) }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(e.desde) || !/^\d{4}-\d{2}-\d{2}$/.test(e.hasta) || e.desde > e.hasta) return null
  return { desde: e.desde, hasta: e.hasta }
}

const claveDe = (partes: Record<string, unknown>) => JSON.stringify(partes)

/** Los tipos de las respuestas traen las tuplas como arreglos sueltos; se leen con el tipo del esquema. */
function useLeida<T>(clave: string | null, pedir: () => Promise<{ data?: unknown }>): Lectura<T> | null {
  const lectura = usePorClave(clave, (c) => (c === null ? null : pedir().then(({ data }) => data as T | undefined)))
  return clave === null ? null : lectura
}

export function useCatalogo(api: Api): Lectura<Catalogo> {
  return usePorClave("catalogo", () => api.GET("/api/captura/opciones").then(({ data }) => data))
}

/** Citas que se piden de cada lado: lo bastante para leer y filtrar por tema todo el periodo (tope de la API: 500). */
export const CITAS_POR_LADO = 300

export function useMenciones(api: Api, actor: string | null, periodo: ConsultaPeriodo | null, municipio: string | null, limite = CITAS_POR_LADO) {
  const query = { ...periodo, actor: actor ?? "", limite, ...(municipio ? { municipio } : {}) }
  const clave = actor === null || periodo === null ? null : claveDe({ m: query })
  return useLeida<Menciones>(clave, () => api.GET("/api/entorno/menciones", { params: { query } }))
}

/** Lo que se dice de un sujeto (o de todos, con `sobre` null): tono, quién lo dice y citas (contrato 1.3). */
export function usePercepcion(
  api: Api,
  activa: boolean,
  sobre: string | null,
  periodo: ConsultaPeriodo | null,
  municipio: string | null,
  /** Citas recientes que se piden; 0 cuando solo hacen falta los conteos (portada y tarjetas). */
  limite = 50,
) {
  const query = { ...periodo, limite, ...(sobre ? { sobre } : {}), ...(municipio ? { municipio } : {}) }
  const clave = !activa || periodo === null ? null : claveDe({ pe: query })
  return useLeida<Percepcion>(clave, () => api.GET("/api/entorno/percepcion", { params: { query } }))
}

/** Modo lectura: todo lo que lee el candidato en una sola petición. */
export function useLectura(api: Api, activa: boolean, periodo: ConsultaPeriodo | null) {
  const query = { ...periodo }
  const clave = !activa || periodo === null ? null : claveDe({ lec: query })
  return useLeida<ResumenLectura>(clave, () => api.GET("/api/entorno/lectura", { params: { query } }))
}

export function useNarrativas(api: Api, activa: boolean, periodo: ConsultaPeriodo | null, municipio: string | null) {
  const query = { ...periodo, ...(municipio ? { municipio } : {}) }
  const clave = !activa || periodo === null ? null : claveDe({ n: query })
  return useLeida<Narrativas>(clave, () => api.GET("/api/entorno/narrativas", { params: { query } }))
}

/** Alertas de la última semana cerrada; con `conCitas`, también sus frases más recientes (portada de Entorno). */
export function useAlertas(api: Api, activa: boolean, conCitas = false) {
  return useLeida<Alertas>(activa ? `alertas:${conCitas}` : null, () =>
    api.GET("/api/entorno/alertas", { params: { query: conCitas ? { citas: true } : {} } }),
  )
}

export function useTemas(api: Api, activa: boolean, periodo: ConsultaPeriodo | null) {
  const query = { ...periodo }
  const clave = !activa || periodo === null ? null : claveDe({ t: query })
  return useLeida<Temas>(clave, () => api.GET("/api/entorno/temas", { params: { query } }))
}

export function usePropuestas(api: Api, actor: string | null) {
  return useLeida<PropuestasActor>(actor === null ? null : `p:${actor}`, () =>
    api.GET("/api/entorno/propuestas/{actor}", { params: { path: { actor: actor ?? "" } } }),
  )
}

export function useRival(api: Api, actor: string | null, periodo: ConsultaPeriodo | null) {
  const clave = actor === null || periodo === null ? null : claveDe({ r: actor, ...periodo })
  return useLeida<Rival>(clave, () =>
    api.GET("/api/entorno/rivales/{actor}", { params: { path: { actor: actor ?? "" }, query: { ...periodo } } }),
  )
}

export function useActividad(api: Api, actor: string | null, periodo: ConsultaPeriodo | null) {
  const clave = actor === null || periodo === null ? null : claveDe({ a: actor, ...periodo })
  return useLeida<Actividad>(clave, () =>
    api.GET("/api/entorno/actividad/{actor}", { params: { path: { actor: actor ?? "" }, query: { ...periodo } } }),
  )
}

// --- funciones puras

/** Nombre legible de una clave de un catálogo de la captura; si no está, la clave. */
export function nombreEn(lista: readonly { clave: string; nombre: string }[] | undefined, clave: string): string {
  return lista?.find((x) => x.clave === clave)?.nombre ?? clave
}

export interface FilaNarrativa {
  actor: string
  tema: string
  total: number
  /** Una celda por mes de `meses`, en orden: conteo absoluto, medio propio y cambio contra el mes anterior. */
  celdas: { mes: string; afirmaciones: number; medioPropio: number; cambio: number | null }[]
}

/** Tabla de narrativas: filas actor–tema (de más a menos afirmaciones) y una columna por mes del periodo. */
export function tablaNarrativas(series: readonly Serie[]): { meses: string[]; filas: FilaNarrativa[] } {
  const meses = [...new Set(series.flatMap((s) => s.puntos.map((p) => p.mes)))].sort()
  const filas = series.map((s) => {
    const porMes = new Map(s.puntos.map((p) => [p.mes, p]))
    return {
      actor: s.actor,
      tema: s.tema,
      total: s.total.afirmaciones,
      celdas: meses.map((mes) => {
        const p = porMes.get(mes)
        return {
          mes,
          afirmaciones: p?.conteo.afirmaciones ?? 0,
          medioPropio: p?.conteo.afirmaciones_medio_propio ?? 0,
          cambio: p?.cambio ?? null,
        }
      }),
    }
  })
  return { meses, filas }
}

export type EtiquetaTema = "exclusivo" | "disputado" | "vacio"

/** Filas de la matriz con una etiqueta (o todas). */
export function filtrarTemas(filas: readonly FilaTema[], etiqueta: EtiquetaTema | "todas"): FilaTema[] {
  return etiqueta === "todas" ? [...filas] : filas.filter((f) => f.etiquetas.includes(etiqueta))
}

/** Mes «2026-10» como «oct 2026». */
export function nombreMes(mes: string): string {
  const [a, m] = mes.split("-").map(Number)
  if (!a || !m) return mes
  return new Intl.DateTimeFormat("es-MX", { month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(Date.UTC(a, m - 1, 1)))
}

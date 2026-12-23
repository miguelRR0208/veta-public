/**
 * Lecturas y acciones de la bandeja de hallazgos (UI-10; ADR-011, ADR-031). La API trabaja solo con la
 * campaña activa (RT-05): sin campaña responde 403 y la pantalla ni siquiera pregunta. Las acciones devuelven
 * el hallazgo que queda vigente (una corrección o un reemplazo traen otro id).
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type Bandeja = Esquemas["BandejaSalida"]
export type HallazgoResumen = Esquemas["HallazgoResumen"]
export type HallazgoDetalle = Esquemas["HallazgoDetalle"]
export type EstadoBandeja = "borrador" | "revisado" | "descartado"
export type Confianza = "alta" | "media" | "baja"

export interface Consulta {
  /** null = todos los estados (por ejemplo, para elegir el sustituto de un reemplazo). */
  estado: EstadoBandeja | null
  caducados: boolean
}

/** `vuelta` cambia tras cada acción: obliga a leer otra vez. null = no se lee. */
export function useBandeja(api: Api, consulta: Consulta | null, vuelta: number): Lectura<Bandeja> | null {
  const clave = consulta === null ? null : `${consulta.estado ?? "todos"}|${consulta.caducados ? "todos" : "vigentes"}|${vuelta}`
  const lectura = usePorClave(clave, () =>
    consulta === null
      ? null
      : api
          .GET("/api/hallazgos", {
            params: {
              query: { ...(consulta.estado ? { estado: consulta.estado } : {}), vigencia: consulta.caducados ? "todos" : "vigentes" },
            },
          })
          .then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

export function useHallazgo(api: Api, id: string | null, vuelta: number): Lectura<HallazgoDetalle> | null {
  const clave = id === null ? null : `${id}|${vuelta}`
  const lectura = usePorClave(clave, () =>
    id === null ? null : api.GET("/api/hallazgos/{hallazgo_id}", { params: { path: { hallazgo_id: id } } }).then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

export type Accion =
  | { accion: "revisar" }
  | { accion: "descartar" }
  | { accion: "devolver" }
  | { accion: "corregir"; oracion: string; tipo: string | null; confianza: Confianza | null }
  | { accion: "reemplazar"; por: string }

const POR_ESTADO: Record<number, string> = {
  403: "Elige una campaña activa para revisar hallazgos.",
  404: "Este hallazgo ya no existe en la campaña.",
  409: "Este hallazgo ya caducó: queda como rastro y no se cambia.",
}

export async function ejecutar(api: Api, id: string, a: Accion): Promise<{ hallazgo: HallazgoDetalle } | { error: string }> {
  const ruta = { params: { path: { hallazgo_id: id } } }
  try {
    const r =
      a.accion === "revisar"
        ? await api.POST("/api/hallazgos/{hallazgo_id}/revisar", ruta)
        : a.accion === "descartar"
          ? await api.POST("/api/hallazgos/{hallazgo_id}/descartar", ruta)
          : a.accion === "devolver"
            ? await api.POST("/api/hallazgos/{hallazgo_id}/devolver", ruta)
            : a.accion === "corregir"
            ? await api.POST("/api/hallazgos/{hallazgo_id}/corregir", {
                ...ruta,
                body: { oracion: a.oracion, tipo: a.tipo, confianza: a.confianza },
              })
            : await api.POST("/api/hallazgos/{hallazgo_id}/reemplazar", { ...ruta, body: { por: a.por } })
    if (r.data) return { hallazgo: r.data }
    const detalle = (r.error as { detail?: unknown } | undefined)?.detail
    if (typeof detalle === "string") return { error: detalle }
    return { error: POR_ESTADO[r.response.status] ?? "No se pudo completar la acción." }
  } catch {
    return { error: "No se pudo completar la acción. Revisa la conexión y vuelve a intentar." }
  }
}

/**
 * Lecturas de las capas de la campaña (E4): segmentos, prioridad, escenarios y su resultado. Solo se piden
 * con la capa abierta (clave nula = no se lee). Sin campaña activa la API responde 403: la lectura queda en
 * error y la vista lo dice.
 */
import type { crearCliente } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"
import type { Escenario, Prioridades, ResultadoEscenario, Segmentos } from "./formato"

type Api = ReturnType<typeof crearCliente>

export function useSegmentos(api: Api, activa: boolean, municipio: string | null): Lectura<Segmentos> | null {
  const clave = activa ? `segmentos|${municipio ?? ""}` : null
  const lectura = usePorClave(clave, () =>
    clave === null
      ? null
      : api
          .GET("/api/electoral/segmentos", {
            params: { query: municipio ? { nivel: "seccion", municipio } : { nivel: "municipio" } },
          })
          .then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

export function usePrioridad(api: Api, activa: boolean): Lectura<Prioridades> | null {
  const lectura = usePorClave(activa ? "prioridad" : null, (clave) =>
    clave === null ? null : api.GET("/api/prioridad").then(({ data }) => data),
  )
  return activa ? lectura : null
}

/** `vuelta` cambia al guardar un escenario: obliga a leer la lista otra vez. */
export function useEscenarios(api: Api, activa: boolean, vuelta: number): Lectura<Escenario[]> | null {
  const lectura = usePorClave(activa ? `escenarios|${vuelta}` : null, (clave) =>
    clave === null ? null : api.GET("/api/escenarios").then(({ data }) => data),
  )
  return activa ? lectura : null
}

export function useResultadoEscenario(
  api: Api,
  id: number | null,
  nivel: "municipio" | "seccion",
): Lectura<ResultadoEscenario> | null {
  const clave = id === null ? null : `${id}|${nivel}`
  const lectura = usePorClave(clave, () =>
    id === null
      ? null
      : api
          .GET("/api/escenarios/{escenario_id}/resultado", { params: { path: { escenario_id: id }, query: { nivel } } })
          .then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

export interface EscenarioNuevo {
  nombre: string
  eleccion_id: number
  partidos: string[]
  transferencias: Record<string, number>
  reparto: "proporcional" | "iguales" | null
  supuestos: string
}

/** Guarda y calcula en el acto; si el escenario no es válido, la API explica por qué (422). */
export async function guardarEscenario(api: Api, nuevo: EscenarioNuevo): Promise<{ escenario: Escenario } | { error: string }> {
  try {
    const { data, error, response } = await api.POST("/api/escenarios", { body: nuevo })
    if (data) return { escenario: data }
    const detalle = (error as { detail?: unknown } | undefined)?.detail
    if (typeof detalle === "string") return { error: detalle }
    return { error: response.status === 403 ? "Elige una campaña activa para guardar escenarios." : "No se pudo guardar el escenario." }
  } catch {
    return { error: "No se pudo guardar el escenario." }
  }
}

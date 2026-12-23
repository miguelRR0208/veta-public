/**
 * Lecturas y acciones de la pantalla de encuestas (UI-09; E8, sesión 7). Las encuestas son de terceros: VETA
 * las registra y las analiza, no hace encuestas propias (R10). Nada se guarda solo: lo que proponen las reglas,
 * el OCR o una IA lo revisa una persona (R7).
 */
import { type crearCliente, type Esquemas, leerCookie } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type Ficha = Esquemas["FichaEncuestaSalida"]
export type ResultadoFicha = Esquemas["ResultadoEncuestaSalida"]
export type Tendencia = Esquemas["TendenciaSalida"]
export type Serie = Esquemas["SerieTendenciaSalida"]
export type Punto = Esquemas["PuntoTendenciaSalida"]
export type CandidatoPartido = Esquemas["CandidatoPartidoSalida"]
export type NoComparable = Esquemas["NoComparableSalida"]
export type Opciones = Esquemas["OpcionesEncuestaSalida"]
export type Opcion = Esquemas["OpcionEncuestaSalida"]
export type Posible = Esquemas["PosibleEncuestaSalida"]
export type EntradaEncuesta = Esquemas["EncuestaCapturaEntrada"]
export type EntradaResultado = Esquemas["ResultadoEncuestaEntrada"]
export type Propuesta = Esquemas["PropuestaSalida"]
export type Propuestas = Esquemas["PropuestasSalida"]
export type Estudio = Esquemas["EstudioPaginasSalida"]
export type EstadoPosible = "pendiente" | "resueltas"

export type Resultado<T> = { ok: true; datos: T } | { ok: false; mensaje: string; errores: string[] }

export function useFichas(api: Api, vuelta: number): Lectura<Ficha[]> {
  return usePorClave(vuelta, () => api.GET("/api/encuestas").then(({ data }) => data))
}

export function useTendencia(api: Api, vuelta: number): Lectura<Tendencia> {
  return usePorClave(vuelta, () => api.GET("/api/encuestas/tendencia").then(({ data }) => data))
}

export function useOpciones(api: Api): Lectura<Opciones> {
  return usePorClave("opciones", () => api.GET("/api/encuestas/captura/opciones").then(({ data }) => data))
}

/** «resueltas» junta capturadas, ya registradas y descartadas (se leen las tres). */
export function usePosibles(api: Api, estado: EstadoPosible, vuelta: number): Lectura<Posible[]> {
  return usePorClave(`${estado}|${vuelta}`, async () => {
    const estados = estado === "pendiente" ? ["pendiente"] : ["capturada", "ya_registrada", "descartada"]
    const leidas = await Promise.all(
      estados.map((e) => api.GET("/api/encuestas/posibles", { params: { query: { estado: e } } }).then(({ data }) => data)),
    )
    if (leidas.some((l) => l === undefined)) return undefined
    return leidas.flatMap((l) => l ?? [])
  })
}

function aResultado<T>(r: { data?: T; error?: unknown; response: Response }): Resultado<T> {
  if (r.response.ok) return { ok: true, datos: r.data as T }
  const e = (r.error ?? {}) as { detail?: unknown; errores?: unknown }
  const mensaje = typeof e.detail === "string" ? e.detail : "No se pudo guardar. Vuelve a intentar."
  const errores = Array.isArray(e.errores) ? e.errores.map(String) : []
  return { ok: false, mensaje, errores }
}

/** Subida de un archivo (multipart) con la sesión y el token CSRF, como el cliente tipado. */
async function subir<T>(ruta: string, archivo: File): Promise<Resultado<T>> {
  const cuerpo = new FormData()
  cuerpo.append("archivo", archivo)
  const token = leerCookie("csrftoken")
  try {
    const r = await globalThis.fetch(new Request(`${window.location.origin}${ruta}`, {
      method: "POST",
      body: cuerpo,
      credentials: "same-origin",
      headers: token ? { "X-CSRFToken": token } : {},
    }))
    const datos: unknown = await r.json().catch(() => ({}))
    return aResultado<T>({ data: r.ok ? (datos as T) : undefined, error: r.ok ? undefined : datos, response: r })
  } catch {
    return { ok: false, mensaje: "No se pudo subir el archivo. Revisa la conexión.", errores: [] }
  }
}

const enc = (id: string) => ({ params: { path: { encuesta_id: id } } })

export const acciones = (api: Api) => ({
  registrar: async (body: EntradaEncuesta) => aResultado(await api.POST("/api/encuestas/captura", { body })),
  corregir: async (id: string, body: EntradaEncuesta) =>
    aResultado(await api.PUT("/api/encuestas/captura/{encuesta_id}", { ...enc(id), body })),
  retirar: async (id: string, motivo: string) =>
    aResultado(await api.POST("/api/encuestas/captura/{encuesta_id}/retirar", { ...enc(id), body: { motivo } })),
  anotar: async (id: string, body: Esquemas["AnotacionEntrada"]) =>
    aResultado(await api.PATCH("/api/encuestas/captura/{encuesta_id}/anotaciones", { ...enc(id), body })),
  adjuntarEstudio: (id: string, archivo: File) =>
    subir<Esquemas["EstudioSalida"]>(`/api/encuestas/captura/${encodeURIComponent(id)}/estudio`, archivo),
  leerEstudio: async (id: string) => aResultado(await api.GET("/api/encuestas/captura/{encuesta_id}/estudio", enc(id))),
  resolver: async (posibleId: number, body: Esquemas["ResolverPosibleEntrada"]) =>
    aResultado(await api.POST("/api/encuestas/posibles/{posible_id}/resolver", { params: { path: { posible_id: posibleId } }, body })),
  detectar: async () => aResultado(await api.POST("/api/encuestas/posibles/detectar")),
  propuestasDeNota: async (docId: string) =>
    aResultado(await api.GET("/api/encuestas/propuestas", { params: { query: { doc_id: docId } } })),
  propuestasDeEstudio: async (id: string) =>
    aResultado(await api.GET("/api/encuestas/captura/{encuesta_id}/estudio/propuestas", enc(id))),
  propuestasDeImagen: (archivo: File) => subir<Propuestas>("/api/encuestas/propuestas/imagen", archivo),
  decidirUsoIa: async (usoId: number, decision: "aceptado" | "corregido" | "rechazado") =>
    aResultado(
      await api.POST("/api/encuestas/propuestas/uso-ia/{uso_id}", { params: { path: { uso_id: usoId } }, body: { decision } }),
    ),
})

/** Nombre de una opción del catálogo, o la clave si no está. */
export function nombreDe(opciones: readonly Opcion[] | undefined, clave: string | null | undefined): string {
  if (!clave) return ""
  return opciones?.find((o) => o.clave === clave)?.nombre ?? clave
}

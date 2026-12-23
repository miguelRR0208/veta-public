/**
 * Lecturas y acciones de la captura por fragmento (UI-11 en la SPA; E10, sesión 2). Las acciones devuelven el
 * documento ya actualizado o los errores del servidor (todos juntos, por campo).
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type LoteResumen = Esquemas["LoteCapturaSalida"]
export type LoteDetalle = Esquemas["LoteCapturaDetalleSalida"]
export type DocumentoLote = Esquemas["DocumentoCapturaSalida"]
export type Opciones = Esquemas["OpcionesCapturaSalida"]
export type Opcion = Esquemas["OpcionCapturaSalida"]
export type AfirmacionGuardada = Esquemas["AfirmacionCapturadaSalida"]
export type EntradaAfirmacion = Esquemas["AfirmacionCapturaEntrada"]
export type EntradaSenal = Esquemas["SenalCapturaEntrada"]
export type EntradaPercepcion = Esquemas["PercepcionCapturaEntrada"]
export type PercepcionGuardada = Esquemas["PercepcionGuardadaSalida"]
export type Marca = Esquemas["MarcaNombreSalida"]
export type Recoleccion = Esquemas["RecoleccionSalida"]

export type Resultado<T> = { ok: true; datos: T } | { ok: false; mensaje: string; errores: string[] }

export function useLotes(api: Api, version: number): Lectura<LoteResumen[]> {
  return usePorClave(version, () => api.GET("/api/captura/lotes").then(({ data }) => data))
}

export function useLote(api: Api, loteId: string, version: number): Lectura<LoteDetalle> {
  return usePorClave(`${loteId}/${version}`, () =>
    api.GET("/api/captura/lotes/{lote_id}", { params: { path: { lote_id: loteId } } }).then(({ data }) => data),
  )
}

/** C-36: estado de la recolección de prensa (la última búsqueda, la próxima y si hay una en curso). */
export function useRecoleccion(api: Api, version: number): Lectura<Recoleccion> {
  return usePorClave(version, () => api.GET("/api/captura/recoleccion").then(({ data }) => data))
}

export function useOpciones(api: Api): Lectura<Opciones> {
  return usePorClave("opciones", () => api.GET("/api/captura/opciones").then(({ data }) => data))
}

type Respuesta<T> = { data?: T; error?: { detail?: string; errores?: string[] } | unknown }

function resultado<T>(r: Respuesta<T>): Resultado<T> {
  if (r.data !== undefined) return { ok: true, datos: r.data }
  const e = (r.error ?? {}) as { detail?: unknown; errores?: unknown }
  const mensaje = typeof e.detail === "string" ? e.detail : "No se pudo guardar. Vuelve a intentar."
  const errores = Array.isArray(e.errores) ? e.errores.map(String) : []
  return { ok: false, mensaje, errores }
}

const ruta = (loteId: string, docId: string) => ({ params: { path: { lote_id: loteId, doc_id: docId } } })

export const acciones = (api: Api) => ({
  armar: async () => resultado(await api.POST("/api/captura/lotes/armar")),
  /** C-36: `hasta` no se incluye (como el panel). */
  buscarNotas: async (desde: string, hasta: string) =>
    resultado(await api.POST("/api/captura/recoleccion/corridas", { body: { desde, hasta } })),
  guardarAfirmacion: async (loteId: string, docId: string, body: EntradaAfirmacion) =>
    resultado(await api.POST("/api/captura/lotes/{lote_id}/documentos/{doc_id}/afirmaciones", { ...ruta(loteId, docId), body })),
  quitarAfirmacion: async (afirmacionId: string) =>
    resultado(
      await api.POST("/api/captura/afirmaciones/{afirmacion_id}/quitar", { params: { path: { afirmacion_id: afirmacionId } } }),
    ),
  guardarSenal: async (loteId: string, docId: string, body: EntradaSenal) =>
    resultado(await api.POST("/api/captura/lotes/{lote_id}/documentos/{doc_id}/senales", { ...ruta(loteId, docId), body })),
  quitarSenal: async (senalId: number) =>
    resultado(await api.POST("/api/captura/senales/{senal_id}/quitar", { params: { path: { senal_id: senalId } } })),
  guardarPercepcion: async (loteId: string, docId: string, body: EntradaPercepcion) =>
    resultado(await api.POST("/api/captura/lotes/{lote_id}/documentos/{doc_id}/percepciones", { ...ruta(loteId, docId), body })),
  quitarPercepcion: async (percepcionId: number) =>
    resultado(
      await api.POST("/api/captura/percepciones/{percepcion_id}/quitar", { params: { path: { percepcion_id: percepcionId } } }),
    ),
  marcar: async (loteId: string, docId: string, estado: "pendiente" | "sin_afirmaciones") =>
    resultado(await api.POST("/api/captura/lotes/{lote_id}/documentos/{doc_id}/estado", { ...ruta(loteId, docId), body: { estado } })),
  resolverMarca: async (loteId: string, docId: string, marca: Marca, decision: "persona" | "publico" | "no_nombre") =>
    resultado(
      await api.POST("/api/captura/lotes/{lote_id}/documentos/{doc_id}/anonimizacion", {
        ...ruta(loteId, docId),
        body: { ...marca, decision },
      }),
    ),
  terminar: async (loteId: string) =>
    resultado(await api.POST("/api/captura/lotes/{lote_id}/terminar", { params: { path: { lote_id: loteId } } })),
})

export const ESTADO_LOTE: Record<string, string> = {
  pendiente: "Pendiente",
  en_captura: "En captura",
  capturado: "Capturado",
  revisado: "Revisado",
}
export const ESTADO_DOCUMENTO: Record<string, string> = {
  pendiente: "Pendiente",
  capturado: "Capturado",
  sin_afirmaciones: "Leído sin afirmaciones",
}
export const TIPO_LOTE: Record<string, string> = {
  prensa: "Prensa",
  video: "Video",
  trayectoria: "Trayectoria",
  archivo: "Archivo propio",
}

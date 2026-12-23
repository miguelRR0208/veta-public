/**
 * Extracción de un lote por archivo (C-61, ADR-052): la ruta del ZIP para extraer y la subida de lo extraído.
 * La subida va con `fetch` y `FormData` (el cliente tipado no arma cuerpos multipart); el token CSRF va igual que en
 * el cliente de la API.
 */
import { type Esquemas, leerCookie } from "../api/cliente"

export type ExtraccionImportada = Esquemas["ExtraccionSalida"]
export type ResultadoSubida = { ok: true; datos: ExtraccionImportada } | { ok: false; mensaje: string; errores: string[] }

type Fetch = (peticion: Request) => Promise<Response>

const base = (loteId: string) => `/api/captura/lotes/${encodeURIComponent(loteId)}`

export const rutaExportar = (loteId: string): string => `${base(loteId)}/exportar`

export async function subirExtraccion(
  loteId: string,
  archivo: File,
  fetchFn: Fetch = (peticion) => globalThis.fetch(peticion),
): Promise<ResultadoSubida> {
  const cuerpo = new FormData()
  cuerpo.append("archivo", archivo)
  const encabezados = new Headers()
  const token = leerCookie("csrftoken")
  if (token) encabezados.set("X-CSRFToken", token)
  let respuesta: Response
  try {
    respuesta = await fetchFn(
      new Request(`${window.location.origin}${base(loteId)}/extraccion`, {
        method: "POST",
        body: cuerpo,
        headers: encabezados,
        credentials: "same-origin",
      }),
    )
  } catch {
    return { ok: false, mensaje: "No se pudo enviar el archivo. Revisa la conexión y vuelve a intentarlo.", errores: [] }
  }
  const datos: unknown = await respuesta.json().catch(() => null)
  if (respuesta.ok && datos) return { ok: true, datos: datos as ExtraccionImportada }
  const error = (datos ?? {}) as { detail?: string; errores?: string[] }
  return {
    ok: false,
    mensaje: error.detail ?? `El servidor respondió ${respuesta.status}.`,
    errores: Array.isArray(error.errores) ? error.errores : [],
  }
}

/** Una oración con lo que pasó al importar (para el aviso de la pantalla). */
export function resumenSubida(d: ExtraccionImportada): string {
  const filas = `${d.filas_cargadas} de ${d.filas_leidas} filas cargadas`
  const documentos = `${d.capturados} documentos con registros, ${d.sin_afirmaciones} sin nada que registrar y ${d.pendientes} pendientes`
  const cierre = d.terminado
    ? "El lote quedó terminado y las reglas de hallazgos quedaron en marcha."
    : d.estado_carga === "completa"
      ? "El lote ya estaba terminado."
      : "El lote sigue abierto."
  return `Extracción importada (${d.estado_carga}): ${filas}; ${documentos}. ${cierre}`
}

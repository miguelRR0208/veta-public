/**
 * Asuntos ya usados en la captura (C-62). El asunto de una señal o de una percepción es texto libre corto («de qué
 * se queja la gente»); para no escribir lo mismo de tres maneras, el formulario sugiere los ya usados, de preferencia
 * los del tema elegido. Solo sugiere: el servidor limpia los espacios y valida el largo.
 */
import type { Opcion } from "./datos"

/** Máximo de caracteres del asunto (el del servidor, `LARGO_ASUNTO`). */
export const LARGO_ASUNTO = 120

/** Los asuntos del tema elegido (el grupo de cada uno es su tema); sin tema, todos. Sin repetidos. */
export function asuntosDelTema(asuntos: Opcion[], tema: string): string[] {
  const vistos = new Set<string>()
  for (const a of asuntos) {
    if (tema === "" || a.grupo === tema) vistos.add(a.nombre)
  }
  return [...vistos]
}

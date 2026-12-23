import { NOMBRE_ENTREGABLE, type DatosImpresion } from "./tipos"

/** Los datos que inyecta el exportador antes de cargar la página; vacío si no tienen forma de entregable. */
export function leerDatos(ventana: { __VETA_IMPRESION__?: unknown }): DatosImpresion | null {
  const datos = ventana.__VETA_IMPRESION__
  if (typeof datos !== "object" || datos === null) return null
  const { tipo, encabezado } = datos as { tipo?: unknown; encabezado?: unknown }
  if (typeof tipo !== "string" || !(tipo in NOMBRE_ENTREGABLE)) return null
  if (typeof encabezado !== "object" || encabezado === null) return null
  return datos as DatosImpresion
}

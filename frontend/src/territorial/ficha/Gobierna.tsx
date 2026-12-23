/**
 * «Gobierna» en el resumen de la ficha del municipio (C-25): la planilla más votada del ayuntamiento más reciente
 * cargado, con su porcentaje. Sale del cómputo publicado (no considera resoluciones de tribunales, C-23).
 */
import type { crearCliente } from "../../api/cliente"
import { useElecciones, useGanadores } from "../../electoral/datos"
import { etiquetaEleccion } from "../../electoral/formato"
import { textoGanador } from "../../electoral/medidas"

type Api = ReturnType<typeof crearCliente>

export function Gobierna({ api, cvegeo }: { api: Api; cvegeo: string }) {
  const lectura = useElecciones(api, true)
  const elecciones = lectura?.estado === "listo" ? lectura.datos : []
  const ayuntamiento = [...elecciones].filter((e) => e.cargo === "ayuntamiento").sort((a, b) => b.anio - a.anio)[0] ?? null
  const ganadores = useGanadores(api, ayuntamiento?.id ?? null, null)
  const fila = ganadores?.estado === "listo" ? ganadores.datos.filas.find((g) => g.clave === cvegeo) : undefined
  const texto = textoGanador(fila, ayuntamiento)
  if (!ayuntamiento || !texto) return null
  return (
    <div>
      <dt>Gobierna ({etiquetaEleccion(ayuntamiento)})</dt>
      <dd title="Planilla más votada en el cómputo publicado; no considera resoluciones de tribunales">{texto}</dd>
    </div>
  )
}

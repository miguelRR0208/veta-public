/**
 * Envoltura de ECharts para las gráficas pequeñas de Resultados (C-11). Se carga aparte (`lazy`) y solo al
 * desplegar su pieza: ECharts no pesa en la apertura del mapa. El lienzo es una imagen descrita en palabras; el
 * ciclo de vida vive en `useECharts`.
 */
import { BarChart } from "echarts/charts"
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components"
import { use as registrarModulos } from "echarts/core"
import { CanvasRenderer } from "echarts/renderers"
import { useMemo } from "react"

import { useECharts } from "../componentes/graficas/useECharts"
import { altoMini, type DatosMini, opcionMini } from "./minigraficas"

registrarModulos([BarChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

export default function GraficaMini({ datos }: { datos: DatosMini }) {
  // Los datos llegan como objeto nuevo en cada render: se comparan por contenido.
  const clave = JSON.stringify(datos)
  const opcion = useMemo(() => opcionMini(JSON.parse(clave) as DatosMini), [clave])

  const lienzo = useECharts(opcion)

  return (
    <figure className="elec-mini">
      <figcaption>{datos.titulo}</figcaption>
      <div ref={lienzo} className="elec-mini-lienzo" style={{ height: `${altoMini(datos)}px` }} role="img" aria-label={datos.descripcion} />
    </figure>
  )
}

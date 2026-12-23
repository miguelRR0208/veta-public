/**
 * Una gráfica de ECharts del tablero. El ciclo de vida vive en `useECharts` (RB-17): se crea al acercarse a la
 * pantalla, se actualiza sin recrearse y anima su entrada (salvo con «reducir movimiento»). La opción se arma con
 * los colores del CSS del tablero y el ancho del contenedor. El lienzo es una imagen descrita en palabras; cada
 * tarjeta trae además su tabla.
 */
import { BarChart, LineChart } from "echarts/charts"
import { GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components"
import { type EChartsCoreOption, use as registrarModulos } from "echarts/core"
import { CanvasRenderer } from "echarts/renderers"
import { type CSSProperties, useCallback } from "react"

import { type Lienzo, useECharts } from "../componentes/graficas/useECharts"
import { type Colores, leerColores } from "./opciones"

registrarModulos([BarChart, LineChart, GridComponent, MarkLineComponent, TooltipComponent, CanvasRenderer])

export type Armar = (colores: Colores, medidas: { ancho: number; alto: number; animar: boolean }) => EChartsCoreOption

interface Props {
  /** Arma la opción; `clave` cambia cuando cambian los datos (la función se puede crear en cada render). */
  armar: Armar
  clave: string
  descripcion: string
  className?: string
  style?: CSSProperties
}

export default function Grafica({ armar, clave, descripcion, className, style }: Props) {
  const fuente = useCallback(
    ({ elemento, ancho, alto, animar }: Lienzo) => armar(leerColores(elemento), { ancho, alto, animar }),
    // Solo se vuelve a dibujar cuando cambian los datos, no cuando el padre se vuelve a pintar.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [clave],
  )
  const lienzo = useECharts(fuente, { perezoso: true })
  return <div ref={lienzo} className={className ?? "tab-lienzo"} style={style} role="img" aria-label={descripcion} />
}

/**
 * Envoltura de ECharts para UI-08 y UI-09: solo los módulos que usan sus gráficas, con el lienzo como imagen
 * descrita en palabras (cada gráfica trae además su tabla). La reutiliza Entorno («Actividad por semana»). El ciclo
 * de vida (crear, actualizar, ajustar al ancho y liberar) vive en `useECharts`: quien llama memoriza la opción.
 */
import { BarChart, CustomChart, LineChart, ScatterChart } from "echarts/charts"
import { GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from "echarts/components"
import { type EChartsCoreOption, use as registrarModulos } from "echarts/core"
import { CanvasRenderer } from "echarts/renderers"

import { useECharts } from "../componentes/graficas/useECharts"

registrarModulos([
  BarChart,
  CustomChart,
  LineChart,
  ScatterChart,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
  CanvasRenderer,
])

export function Grafica({ opcion, descripcion, alto = 320 }: { opcion: EChartsCoreOption; descripcion: string; alto?: number }) {
  const lienzo = useECharts(opcion)
  return <div ref={lienzo} className="enc-grafica" style={{ height: alto }} role="img" aria-label={descripcion} />
}

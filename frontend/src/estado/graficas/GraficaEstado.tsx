/**
 * Envoltura de ECharts para «Mi estado» (se carga con `React.lazy`: ECharts baja la primera vez que una tarjeta
 * con gráfica se abre). El lienzo es una imagen descrita en palabras; los valores están en «Ver tabla». Los
 * colores se leen de las variables CSS de la tarjeta, y la gráfica se vuelve a dibujar al cambiar los datos,
 * «Mostrar valores», el modo claro u oscuro o el tamaño (este último sin animar). El ciclo de vida vive en
 * `useECharts`; el lienzo se crea al acercarse a la pantalla.
 */
import { BarChart, LineChart, PieChart, ScatterChart } from "echarts/charts"
import { GraphicComponent, GridComponent, LegendComponent, TitleComponent, TooltipComponent } from "echarts/components"
import { use as registrarModulos } from "echarts/core"
import { LabelLayout } from "echarts/features"
import { CanvasRenderer } from "echarts/renderers"
import { useCallback } from "react"

import { type Lienzo, useECharts } from "../../componentes/graficas/useECharts"
import { leerPaleta } from "../colores"
import type { Tema } from "../tema"
import { type DatosGrafica, opcion } from "./opciones"

registrarModulos([
  BarChart,
  LineChart,
  PieChart,
  ScatterChart, // la marca gris de la cifra nacional (opciones/barras.ts)
  GraphicComponent,
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
  LabelLayout,
  CanvasRenderer,
])

interface Props {
  datos: DatosGrafica
  valores: boolean
  /** Solo para volver a dibujar al cambiar de modo: los colores se leen del CSS. */
  tema: Tema
  descripcion: string
}

/**
 * Los datos llegan como objeto nuevo en cada render de la tarjeta (el subtema activo cambia al desplazarse):
 * se comparan por contenido para no volver a dibujar ni a animar si nada cambió (RB-15).
 */
export function GraficaEstado({ datos, valores, tema, descripcion }: Props) {
  const clave = JSON.stringify(datos)
  const armar = useCallback(
    ({ elemento, ancho, alto, animar }: Lienzo) =>
      opcion(JSON.parse(clave) as DatosGrafica, { paleta: leerPaleta(elemento), ancho, alto, valores, animar }),
    // `tema` no entra en la opción, pero al cambiarlo hay que volver a leer los colores del CSS.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [clave, valores, tema],
  )
  // Perezoso: con varios temas abiertos solo se crean los lienzos que se acercan a la pantalla.
  const lienzo = useECharts(armar, { perezoso: true })
  return <div ref={lienzo} className="est-grafica" role="img" aria-label={descripcion} data-tema-dibujado={tema} />
}

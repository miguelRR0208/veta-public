/**
 * Envoltura común de ECharts (RB-17): crear, actualizar, ajustar al tamaño y liberar, en un solo lugar.
 *
 * - **Una sola instancia por gráfica.** Se crea una vez; si cambia la opción se llama `setOption(…, notMerge)`
 *   sobre la misma instancia, en lugar de destruir el lienzo y crear otro.
 * - **Sin redibujar de más (RB-15).** Solo se vuelve a dibujar cuando cambia la opción (o la función que la
 *   arma): quien llama la memoriza. Ajustar el tamaño no vuelve a animar.
 * - **Montaje perezoso opcional.** Con `perezoso`, el lienzo se crea cuando el contenedor se acerca a la
 *   pantalla (300 px antes) y no se destruye al salir: la animación de entrada se ve al llegar a la gráfica.
 *   Lo usan las pantallas con muchas gráficas (Mi estado, el tablero); las demás montan de inmediato.
 *
 * Quien llama registra sus propios módulos de ECharts (`use([...])`), para que cada pantalla baje solo lo suyo,
 * y reserva el alto del contenedor con CSS para que la página no brinque al dibujar.
 */
import { type EChartsCoreOption, type EChartsType, init } from "echarts/core"
import { type RefObject, useEffect, useRef, useState } from "react"

/** Lo que recibe una opción que depende del contenedor (colores del CSS, diseño según el ancho). */
export interface Lienzo {
  elemento: HTMLDivElement
  ancho: number
  alto: number
  /** Falso al ajustar el tamaño o con «reducir movimiento»: la gráfica se recalcula sin animar. */
  animar: boolean
}

export type FuenteGrafica = EChartsCoreOption | ((lienzo: Lienzo) => EChartsCoreOption)

export interface OpcionesGrafica {
  /** Crear el lienzo al acercarse a la pantalla, no al montar el componente. */
  perezoso?: boolean
  /** Distancia a la pantalla a la que se crea el lienzo perezoso (`rootMargin`). */
  margen?: string
}

export const sinMovimiento = () =>
  typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches

function resolver(fuente: FuenteGrafica, elemento: HTMLDivElement, animar: boolean): EChartsCoreOption {
  if (typeof fuente !== "function") return fuente
  return fuente({ elemento, ancho: elemento.clientWidth, alto: elemento.clientHeight, animar: animar && !sinMovimiento() })
}

/** Devuelve la referencia para el `div` contenedor de la gráfica. */
export function useECharts(fuente: FuenteGrafica, { perezoso = false, margen = "300px 0px" }: OpcionesGrafica = {}): RefObject<HTMLDivElement | null> {
  const contenedor = useRef<HTMLDivElement>(null)
  const instancia = useRef<EChartsType | null>(null)
  const actual = useRef(fuente)
  const dibujada = useRef<FuenteGrafica | null>(null)
  // Sin IntersectionObserver (pruebas de unidad) se monta enseguida.
  const [visible, setVisible] = useState(() => !perezoso || typeof IntersectionObserver === "undefined")

  // Montaje perezoso: se observa una sola vez.
  useEffect(() => {
    if (visible) return
    const elemento = contenedor.current
    if (!elemento) return
    const observador = new IntersectionObserver(
      (entradas) => {
        if (entradas.some((e) => e.isIntersecting)) {
          observador.disconnect()
          setVisible(true)
        }
      },
      { rootMargin: margen },
    )
    observador.observe(elemento)
    return () => observador.disconnect()
  }, [visible, margen])

  // Crear la instancia una vez visible; ajustar al tamaño; liberar al desmontar.
  useEffect(() => {
    const elemento = contenedor.current
    if (!visible || !elemento) return
    const grafica = init(elemento, undefined, { renderer: "canvas" })
    instancia.current = grafica
    grafica.setOption(resolver(actual.current, elemento, true))
    dibujada.current = actual.current
    let medidas = { ancho: elemento.clientWidth, alto: elemento.clientHeight }
    let cuadro = 0
    const observador = new ResizeObserver(() => {
      if (cuadro !== 0) return
      cuadro = window.requestAnimationFrame(() => {
        cuadro = 0
        // El primer aviso llega al empezar a observar, con el tamaño ya dibujado: no hay nada que rehacer.
        if (elemento.clientWidth === medidas.ancho && elemento.clientHeight === medidas.alto) return
        medidas = { ancho: elemento.clientWidth, alto: elemento.clientHeight }
        grafica.resize()
        // Una opción que depende del ancho (teléfono, dona de lado) se recalcula, sin animar.
        if (typeof actual.current === "function") grafica.setOption(resolver(actual.current, elemento, false), true)
      })
    })
    observador.observe(elemento)
    return () => {
      if (cuadro !== 0) window.cancelAnimationFrame(cuadro)
      observador.disconnect()
      grafica.dispose()
      instancia.current = null
      dibujada.current = null
    }
  }, [visible])

  // Actualizar la misma instancia cuando cambia la opción.
  useEffect(() => {
    actual.current = fuente
    const grafica = instancia.current
    const elemento = contenedor.current
    if (!grafica || !elemento || dibujada.current === fuente) return
    grafica.setOption(resolver(fuente, elemento, true), true)
    dibujada.current = fuente
  }, [fuente])

  return contenedor
}

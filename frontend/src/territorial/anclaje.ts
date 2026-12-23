/**
 * Ventanas ancladas al punto del clic que nunca se salen de la pantalla (C-17, 13 nov 2026).
 *
 * La ventana va arriba del punto y centrada en él. Si no cabe arriba, va abajo; si tampoco, se pega al borde
 * de arriba. A los lados se recorre lo necesario para quedar completa. Se mide después de pintar y otra vez si
 * cambia de tamaño (por ejemplo, cuando llegan sus datos). En el teléfono no se ancla: la CSS la pone como hoja
 * inferior.
 */
import { type CSSProperties, useLayoutEffect, useRef, useState } from "react"

export type Punto = { x: number; y: number }
type Medida = { ancho: number; alto: number }

/** Separación entre el borde de la pantalla y la ventana, y entre la ventana y el punto. */
export const MARGEN = 12
export const SEPARACION = 14

const limitar = (valor: number, minimo: number, maximo: number) => Math.max(minimo, Math.min(valor, maximo))

/** Esquina superior izquierda de la ventana, dentro del contenedor. */
export function posicionEnPantalla(punto: Punto, ventana: Medida, contenedor: Medida): { left: number; top: number } {
  const left = limitar(punto.x - ventana.ancho / 2, MARGEN, contenedor.ancho - ventana.ancho - MARGEN)
  const arriba = punto.y - SEPARACION - ventana.alto
  const abajo = punto.y + SEPARACION
  let top: number
  if (arriba >= MARGEN) top = arriba
  else if (abajo + ventana.alto <= contenedor.alto - MARGEN) top = abajo
  else top = limitar(arriba, MARGEN, contenedor.alto - ventana.alto - MARGEN)
  // Si la ventana es más grande que el contenedor, manda la orilla de arriba a la izquierda.
  return { left: Math.max(MARGEN, left), top: Math.max(MARGEN, top) }
}

const enEscritorio = () => window.matchMedia?.("(min-width: 768px)").matches ?? true

/** Referencia para la ventana y su estilo: posición medida si hay punto, nada si va al centro o en el teléfono. */
export function useAnclaje<T extends HTMLElement>(punto: Punto | null) {
  const ref = useRef<T>(null)
  const [posicion, setPosicion] = useState<{ left: number; top: number } | null>(null)
  const x = punto?.x
  const y = punto?.y

  useLayoutEffect(() => {
    const ventana = ref.current
    if (!ventana || x === undefined || y === undefined) {
      setPosicion(null)
      return
    }
    const medir = () => {
      const padre = ventana.offsetParent as HTMLElement | null
      setPosicion(
        posicionEnPantalla(
          { x, y },
          { ancho: ventana.offsetWidth, alto: ventana.offsetHeight },
          { ancho: padre?.clientWidth ?? window.innerWidth, alto: padre?.clientHeight ?? window.innerHeight },
        ),
      )
    }
    medir()
    window.addEventListener("resize", medir)
    const observador = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(medir)
    observador?.observe(ventana)
    return () => {
      window.removeEventListener("resize", medir)
      observador?.disconnect()
    }
  }, [x, y])

  let estilo: CSSProperties | undefined
  if (punto && enEscritorio()) {
    estilo = posicion
      ? { left: `${posicion.left}px`, top: `${posicion.top}px`, transform: "none" }
      : { left: `${punto.x}px`, top: `${punto.y}px`, visibility: "hidden" }
  }
  return { ref, estilo }
}

import { describe, expect, it } from "vitest"

import { MARGEN, SEPARACION, posicionEnPantalla } from "../../src/territorial/anclaje"

const VENTANA = { ancho: 290, alto: 200 }
const PANTALLA = { ancho: 1366, alto: 768 }

describe("ventanas dentro de la pantalla (C-17)", () => {
  it("en medio, va arriba del punto y centrada", () => {
    expect(posicionEnPantalla({ x: 600, y: 400 }, VENTANA, PANTALLA)).toEqual({ left: 455, top: 400 - SEPARACION - 200 })
  })

  it("en la orilla izquierda o derecha se recorre para quedar completa", () => {
    expect(posicionEnPantalla({ x: 20, y: 400 }, VENTANA, PANTALLA).left).toBe(MARGEN)
    expect(posicionEnPantalla({ x: 1360, y: 400 }, VENTANA, PANTALLA).left).toBe(1366 - 290 - MARGEN)
  })

  it("si no cabe arriba va abajo del punto", () => {
    expect(posicionEnPantalla({ x: 600, y: 50 }, VENTANA, PANTALLA).top).toBe(50 + SEPARACION)
  })

  it("si no cabe ni arriba ni abajo, queda completa dentro de la pantalla", () => {
    const { top } = posicionEnPantalla({ x: 600, y: 150 }, { ancho: 290, alto: 300 }, { ancho: 800, alto: 360 })
    expect(top).toBeGreaterThanOrEqual(MARGEN)
    expect(top + 300).toBeLessThanOrEqual(360 - MARGEN)
  })

  it("si la ventana es más grande que la pantalla, se ve su orilla de arriba", () => {
    expect(posicionEnPantalla({ x: 100, y: 100 }, { ancho: 290, alto: 900 }, PANTALLA).top).toBe(MARGEN)
  })
})

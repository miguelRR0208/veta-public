import { describe, expect, it } from "vitest"

import { recortarCifras } from "../../src/territorial/ficha/FichaMunicipio"
import { geometriaFranja } from "../../src/territorial/ficha/franja"
import { formatearDiferencia, formatearSuperficie } from "../../src/territorial/formato"

describe("diferencia contra el estado", () => {
  it.each([
    ["5.5", "porcentaje", "+5.5 puntos"],
    ["-30.1", "porcentaje", "−30.1 puntos"],
    ["0", "porcentaje", "±0.0 puntos"],
    ["1200", "personas", "+1,200"],
    [null, "porcentaje", null],
  ])("%s en %s → %s", (valor, unidad, esperado) => {
    expect(formatearDiferencia(valor, unidad)).toBe(esperado)
  })

  it("la superficie va en km² con un decimal", () => {
    expect(formatearSuperficie("4947.0312")).toBe("4,947.0 km²")
    expect(formatearSuperficie(null)).toBe("sin dato")
  })
})

describe("franja de los municipios (SVG, RB-01)", () => {
  const base = { valores: ["40.1", "52", "75.7", "80"], valor: "75.7", estatal: "70.2", nombre: "Fresnillo", unidad: "porcentaje" }

  it("pone cada municipio en orden dentro del ancho, con margen a los lados", () => {
    const { puntos } = geometriaFranja(base)
    expect(puntos).toHaveLength(4)
    expect([...puntos].sort((a, b) => a - b)).toEqual(puntos)
    expect(puntos[0]).toBeGreaterThan(2)
    expect(puntos[3]).toBeLessThan(98)
  })

  it("resalta el municipio y marca el valor estatal en su lugar de la escala", () => {
    const { puntos, propio, estatal } = geometriaFranja(base)
    expect(propio).toBe(puntos[2])
    expect(estatal).not.toBeNull()
    expect(estatal!).toBeGreaterThan(puntos[1]!)
    expect(estatal!).toBeLessThan(puntos[2]!)
  })

  it("se describe con palabras para lectores de pantalla", () => {
    expect(geometriaFranja(base).descripcion).toBe(
      "Fresnillo: 75.7 %. Zacatecas: 70.2 %. Los 4 municipios con dato van de 40.1 % a 80.0 %.",
    )
  })

  it("sin valor del municipio ni del estado solo dibuja a los demás", () => {
    const { propio, estatal, descripcion } = geometriaFranja({ ...base, valor: null, estatal: null })
    expect(propio).toBeNull()
    expect(estatal).toBeNull()
    expect(descripcion).toMatch(/^Fresnillo: sin dato\./)
  })

  it("con todos los valores iguales no divide entre cero", () => {
    const { puntos } = geometriaFranja({ ...base, valores: ["5", "5"], valor: "5", estatal: "5" })
    expect(puntos.every(Number.isFinite)).toBe(true)
  })
})

describe("tope de la búsqueda de cifras (RB-01)", () => {
  const cifra = (n: number) => ({ dato_id: n }) as never
  const ambitos = [
    { clave: "a", nombre: "A", temas: [{ clave: "t1", nombre: "T1", cifras: [cifra(1), cifra(2), cifra(3)] }] },
    { clave: "b", nombre: "B", temas: [{ clave: "t2", nombre: "T2", cifras: [cifra(4), cifra(5)] }] },
  ] as never

  it("deja solo las primeras cifras en orden, sin ámbitos vacíos", () => {
    const recorte = recortarCifras(ambitos, 4) as { temas: { cifras: { dato_id: number }[] }[] }[]
    expect(recorte.flatMap((a) => a.temas.flatMap((t) => t.cifras.map((c) => c.dato_id)))).toEqual([1, 2, 3, 4])
    expect(recortarCifras(ambitos, 2)).toHaveLength(1)
  })
})

import { describe, expect, it } from "vitest"

import {
  ambitoDeCapa,
  agruparCapas,
  definicionDeCapa,
  tipoDeCapa,
  vistaDeCapa,
} from "../../src/territorial/capas"

describe("tipoDeCapa (las 3 teselas de E7, ADR-004)", () => {
  it("localidades son puntos, cobertura es relleno y la carretera es línea", () => {
    expect(tipoDeCapa("localidades")).toBe("circulo")
    expect(tipoDeCapa("cobertura_movil")).toBe("relleno")
    expect(tipoDeCapa("red_carretera")).toBe("linea")
  })

  it("una capa desconocida se detiene en voz alta, no se inventa su tipo", () => {
    expect(() => tipoDeCapa("otra_cosa")).toThrow(/desconocida/)
  })
})

describe("definicionDeCapa y ambitoDeCapa (ficha ⓘ del panel)", () => {
  it("cada capa dice de qué fuente sale y a qué ámbito pertenece", () => {
    expect(definicionDeCapa("localidades")).toMatch(/ITER 2020/)
    expect(ambitoDeCapa("localidades")).toBe("poblacion")
    expect(definicionDeCapa("cobertura_movil")).toMatch(/CRT/)
    expect(ambitoDeCapa("cobertura_movil")).toBe("conectividad")
    expect(definicionDeCapa("red_carretera")).toMatch(/SICT/)
    expect(ambitoDeCapa("red_carretera")).toBe("conectividad")
  })

  it("vistaDeCapa devuelve null para una capa sin descripción en el cliente", () => {
    expect(vistaDeCapa({ capa: "localidades" })).not.toBeNull()
    expect(vistaDeCapa({ capa: "otra_cosa" })).toBeNull()
  })
})

describe("agruparCapas (panel de capas por ámbito)", () => {
  it("agrupa por ámbito: población primero, luego conectividad, lo desconocido al final", () => {
    expect(agruparCapas(["red_carretera", "localidades", "cobertura_movil", "otra_cosa"])).toEqual([
      { ambito: "poblacion", capas: ["localidades"] },
      { ambito: "conectividad", capas: ["cobertura_movil", "red_carretera"] },
      { ambito: "otros", capas: ["otra_cosa"] },
    ])
  })

  it("sin capas no hay grupos", () => {
    expect(agruparCapas([])).toEqual([])
  })
})

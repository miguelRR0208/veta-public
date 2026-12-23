import { describe, expect, it } from "vitest"

import {
  COLOR_SIN_DATO,
  colores,
  etiquetasLeyenda,
  filasTabla,
  formatearFecha,
  formatearValor,
  textoSentido,
} from "../../src/territorial/formato"

describe("rampa gris → azul (guía de diseño, 3 nov)", () => {
  it("va del gris #E2E8F0 al azul #2B6CB0", () => {
    const cinco = colores(5)
    expect(cinco).toHaveLength(5)
    expect(cinco[0]).toBe("#E2E8F0")
    expect(cinco[4]).toBe("#2B6CB0")
    expect(new Set(cinco).size).toBe(5)
  })

  it("con una sola clase usa el azul y sin clases no hay colores", () => {
    expect(colores(1)).toEqual(["#2B6CB0"])
    expect(colores(0)).toEqual([])
  })

  it("el color sin dato no es parte de la rampa", () => {
    expect(colores(5)).not.toContain(COLOR_SIN_DATO)
  })
})

describe("cifras en español de México", () => {
  it.each([
    ["75.7", "porcentaje", "75.7 %"],
    ["75.749", "porcentaje", "75.7 %"],
    ["1681468", "personas", "1,681,468"],
    ["12.34", "tasa_100mil", "12.3"],
    ["28", "anios", "28 años"],
    ["1500.5", "pesos", "$1,500.50"],
    [null, "porcentaje", "Sin dato"],
  ])("%s en %s → %s", (valor, unidad, esperado) => {
    expect(formatearValor(valor, unidad)).toBe(esperado)
  })
})

describe("leyenda en cuantiles", () => {
  it("cada clase dice su intervalo", () => {
    expect(etiquetasLeyenda({ minimo: "40.1", cortes: ["52", "75.7"] }, "porcentaje")).toEqual([
      "40.1 % a 52.0 %",
      "más de 52.0 % a 75.7 %",
    ])
  })

  it("si la primera clase es un solo valor, lo dice una vez", () => {
    expect(etiquetasLeyenda({ minimo: "40.1", cortes: ["40.1", "75.7"] }, "porcentaje")).toEqual([
      "40.1 %",
      "más de 40.1 % a 75.7 %",
    ])
  })

  it("sin valores no hay clases", () => {
    expect(etiquetasLeyenda({ minimo: null, cortes: [] }, "porcentaje")).toEqual([])
  })

  it("el sentido se dice con palabras", () => {
    expect(textoSentido("mas_es_mejor")).toBe("Más alto es mejor")
    expect(textoSentido("mas_es_peor")).toBe("Más alto es peor")
    expect(textoSentido("neutro")).toBeNull()  // decisión del 3 nov: sin frase en los neutros
  })
})

describe("tabla equivalente al mapa", () => {
  const p = (cvegeo: string, nombre: string, lugar: number | null, valor: string | null) => ({
    cvegeo,
    nombre,
    valor,
    clase: null,
    lugar_estatal: lugar,
    total_lugares: 3,
    marcas: [],
    dato_id: null,
  })

  it("ordena por lugar, luego por nombre, y deja al final los municipios sin dato", () => {
    const filas = filasTabla([p("32003", "C", 1, "9"), p("32002", "B", null, null), p("32001", "A", 1, "9"), p("32004", "D", 3, "1")])
    expect(filas.map((f) => f.cvegeo)).toEqual(["32001", "32003", "32004", "32002"])
  })
})

describe("encuadre del mapa", () => {
  it("deja libres los paneles en escritorio y la hoja inferior en el teléfono", async () => {
    const { margenDelEncuadre } = await import("../../src/territorial/MapaTerritorial")
    expect(margenDelEncuadre(1366).left).toBeGreaterThanOrEqual(356)
    expect(margenDelEncuadre(390).bottom).toBeGreaterThanOrEqual(200)
  })
})

describe("fechas", () => {
  it("se muestran en español sin correrse un día por la zona horaria", () => {
    expect(formatearFecha("2025-10-15")).toBe("15 de octubre de 2025")
    expect(formatearFecha(null)).toBe("sin fecha")
    expect(formatearFecha("15/10/2025")).toBe("sin fecha")
  })
})

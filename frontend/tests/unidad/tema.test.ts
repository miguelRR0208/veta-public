import { describe, expect, it } from "vitest"

import { contraste, luminancia } from "../../src/tema/contraste"
import { COLOR_MARCA_POR_DEFECTO, aplicarColorMarca, esColorDeMarcaValido, oscurecer } from "../../src/tema/marca"

describe("contraste (WCAG 2)", () => {
  it("blanco y negro son los extremos", () => {
    expect(luminancia("#FFFFFF")).toBeCloseTo(1)
    expect(luminancia("#000000")).toBeCloseTo(0)
    expect(contraste("#000000", "#FFFFFF")).toBeCloseTo(21)
  })

  it("es simétrico y nunca menor que 1", () => {
    expect(contraste("#C8102E", "#FFFFFF")).toBeCloseTo(contraste("#FFFFFF", "#C8102E"))
    expect(contraste("#1A222D", "#1A222D")).toBeCloseTo(1)
  })
})

describe("color de marca configurable por campaña", () => {
  it("el rojo por defecto admite texto blanco encima (AA)", () => {
    expect(COLOR_MARCA_POR_DEFECTO).toBe("#C8102E")
    expect(esColorDeMarcaValido(COLOR_MARCA_POR_DEFECTO)).toBe(true)
  })

  it.each(["#2B6CB0", "#005A36", "#7C3AED"])("acepta %s (contraste suficiente)", (color) => {
    expect(esColorDeMarcaValido(color)).toBe(true)
  })

  it.each(["#F28C28", "#E5A93C", "#FFFFFF"])("rechaza %s (texto blanco ilegible)", (color) => {
    expect(esColorDeMarcaValido(color)).toBe(false)
  })

  it.each(["rojo", "#abc", "C8102E", "#GGGGGG", "", "#C8102E;background:url(x)"])("rechaza formato %j", (color) => {
    expect(esColorDeMarcaValido(color)).toBe(false)
  })

  it("oscurecer da un color más oscuro y válido", () => {
    const oscuro = oscurecer("#C8102E", 0.15)
    expect(oscuro).toMatch(/^#[0-9A-F]{6}$/)
    expect(luminancia(oscuro)).toBeLessThan(luminancia("#C8102E"))
  })

  it("aplica el color y su tono para pasar el cursor como variables CSS", () => {
    const raiz = document.createElement("div")
    expect(aplicarColorMarca("#2B6CB0", raiz)).toBe(true)
    expect(raiz.style.getPropertyValue("--marca")).toBe("#2B6CB0")
    expect(raiz.style.getPropertyValue("--marca-hover")).toBe(oscurecer("#2B6CB0", 0.15))
  })

  it("sin color o con uno inválido usa el de por defecto", () => {
    const raiz = document.createElement("div")
    expect(aplicarColorMarca(null, raiz)).toBe(true)
    expect(raiz.style.getPropertyValue("--marca")).toBe(COLOR_MARCA_POR_DEFECTO)
    expect(aplicarColorMarca("#F28C28", raiz)).toBe(false)
    expect(raiz.style.getPropertyValue("--marca")).toBe(COLOR_MARCA_POR_DEFECTO)
  })
})

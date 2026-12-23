import { describe, expect, it } from "vitest"

import { baseDe, redondear, textoAproximado } from "../../src/territorial/aproximado"

describe("cifra aproximada bajo el porcentaje (C-07)", () => {
  it("elige el total por el denominador, sin acentos ni mayúsculas", () => {
    expect(baseDe({ unidad: "porcentaje", denominador: "viviendas" })?.clave).toBe("I-002.VIVPARHAB")
    expect(baseDe({ unidad: "porcentaje", denominador: "Población de 15 años y más" })?.clave).toBe("I-001.P_15YMAS")
    expect(baseDe({ unidad: "porcentaje", denominador: "hogares que residen en viviendas particulares habitadas" })?.nombre).toBe("hogares")
    // Sin total publicado (PEA) o sin porcentaje: no hay cifra.
    expect(baseDe({ unidad: "porcentaje", denominador: "personas de 12 a 130 años de edad que en la semana de referencia tuvieron un vínculo con la actividad económica o buscaron tenerlo" })).toBeNull()
    expect(baseDe({ unidad: "personas", denominador: null })).toBeNull()
  })

  it("redondea como estimación y marca con ≈", () => {
    expect(redondear(57.4)).toBe(57)
    expect(redondear(456)).toBe(460)
    expect(redondear(12_345)).toBe(12_300)
    const base = baseDe({ unidad: "porcentaje", denominador: "viviendas" })
    expect(textoAproximado("75.74", "499748", base)).toBe("≈ 378,500 viviendas")
    expect(textoAproximado(null, "499748", base)).toBeNull()
    expect(textoAproximado("75.74", null, base)).toBeNull()
  })
})

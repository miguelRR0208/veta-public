import { describe, expect, it } from "vitest"

import type { Fuerza, ResultadoTerritorio } from "../../src/electoral/datos"
import type { Eleccion } from "../../src/electoral/formato"
import { datosFuerza, datosMatriz, MAXIMO_MUNICIPIOS, opcionMini } from "../../src/electoral/minigraficas"

const eleccion = (id: number, cargo: string, cargo_nombre: string, anio: number) =>
  ({ id, cargo, cargo_nombre, anio, partidos: [], independientes: [] }) as unknown as Eleccion
const DIP21 = eleccion(1, "diputacion_local", "Diputación local", 2021)
const DIP24 = eleccion(2, "diputacion_local", "Diputación local", 2024)
const GUB21 = eleccion(3, "gubernatura", "Gubernatura", 2021)

const resumen = (porcentajes: Record<string, string>, estimado = false) => ({ porcentajes, estimado })
const RESULTADO = {
  nombre: "Zacatecas",
  elecciones: [
    { eleccion: GUB21, resumen: resumen({ morena: "0.48", pri: "0.39" }) },
    { eleccion: DIP21, resumen: resumen({ morena: "0.40", pri: "0.30" }, true) },
    { eleccion: DIP24, resumen: resumen({ morena: "0.45", pri: "0.25" }) },
  ],
} as unknown as ResultadoTerritorio

describe("gráficas pequeñas de Resultados (C-11)", () => {
  it("la matriz muestra solo la elección escogida, sin comparar con otra (decisión del 13 nov)", () => {
    const datos = datosMatriz(RESULTADO, DIP24)!
    expect(datos.series.map((s) => s.nombre)).toEqual(["2024"])
    expect(datos.series[0]?.valores).toEqual([45, 25])
    expect(datos.titulo).toBe("Diputación local 2024: % por partido")
    expect(datos.descripcion).toMatch(/tabla completa/)
  })

  it("la gubernatura tiene una sola elección: una serie con etiquetas y sin leyenda", () => {
    const datos = datosMatriz(RESULTADO, GUB21)!
    expect(datos.series).toHaveLength(1)
    const opcion = opcionMini(datos)
    expect(opcion.legend).toBeUndefined()
    expect(opcion.series[0]?.label.show).toBe(true)
    expect(opcion.color).toEqual(["#005A36"])
  })

  it("sin elección elegida no hay gráfica", () => {
    expect(datosMatriz(RESULTADO, null)).toBeNull()
  })

  it("la fuerza muestra los municipios donde el partido saca más en la elección elegida", () => {
    const municipios = Array.from({ length: 14 }, (_, i) => ({
      cvegeo: `320${String(i + 10)}`,
      nombre: `Municipio ${String(i).padStart(2, "0")}`,
      promedio: null,
      valores: { "1": String(i / 100), "2": i === 3 ? null : String((20 - i) / 100) },
    }))
    const fuerza = { elecciones: [DIP21, DIP24, GUB21], municipios, candidaturas: [] } as unknown as Fuerza
    const datos = datosFuerza(fuerza, DIP24, "PRI")!
    expect(datos.categorias).toHaveLength(MAXIMO_MUNICIPIOS)
    expect(datos.categorias[0]).toBe("Municipio 00")
    expect(datos.categorias).not.toContain("Municipio 03") // sin dato en 2024
    expect(datos.series.map((s) => s.nombre)).toEqual(["2024"])
    expect(datos.titulo).toBe("Donde PRI saca más: Diputación local 2024")
  })
})

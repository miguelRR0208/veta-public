import { describe, expect, it } from "vitest"

import {
  agruparPorAmbito,
  construirCsv,
  extremosFila,
  origenDeFila,
  proporcionBarra,
  etiquetaMarca,
  etiquetaPresentacion,
  type Comparacion,
  validarTerritorios,
} from "../../src/territorial/comparar"

const COMPARACION: Comparacion = {
  territorios: [
    { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio" },
    { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad" },
  ],
  filas: [
    {
      indicador: "I-010.PIB",
      nombre: "Producto interno bruto",
      unidad: "pesos",
      periodo: "2023",
      es_estatal: false,
      fuente: "INEGI, PIBE 2023",
      motivo: null,
      valores: [
        { territorio: "32010", valor: "1234567", presentacion: "municipal", motivo: null, fecha_corte: "2024-06-30", fuente: "INEGI, PIBE 2023" },
        { territorio: "32", valor: null, presentacion: "sin_dato", motivo: "Sin dato municipal del IMSS", fecha_corte: null, fuente: null },
      ],
    },
    {
      indicador: "I-020.PIB_ESTATAL",
      nombre: "PIB estatal",
      unidad: "pesos",
      periodo: "2023",
      es_estatal: true,
      fuente: "INEGI, PIBE 2023",
      motivo: null,
      valores: [
        { territorio: "32010", valor: "999", presentacion: "estatal", motivo: null, fecha_corte: "2024-06-30", fuente: "INEGI, PIBE 2023" },
        { territorio: "32", valor: "999", presentacion: "estatal", motivo: null, fecha_corte: "2024-06-30", fuente: "INEGI, PIBE 2023" },
      ],
    },
  ],
}

describe("validarTerritorios (RF-M1-05: de 2 a 4 territorios)", () => {
  it("acepta de 2 a 4 claves distintas", () => {
    expect(validarTerritorios(["32010", "32002"])).toBeNull()
    expect(validarTerritorios(["32010", "32002", "32003", "32"])).toBeNull()
  })

  it("pide al menos 2", () => {
    expect(validarTerritorios([])).toMatch(/al menos 2/)
    expect(validarTerritorios(["32010"])).toMatch(/al menos 2/)
  })

  it("admite como mucho 4", () => {
    expect(validarTerritorios(["32010", "32002", "32003", "32004", "32"])).toMatch(/como mucho 4/)
  })

  it("no admite repetidos y no cuenta los huecos", () => {
    expect(validarTerritorios(["32010", "32010"])).toMatch(/repit/)
    expect(validarTerritorios(["32010", " ", "32002"])).toBeNull()
  })
})

describe("etiquetaPresentacion (Q10: lo estatal nunca parece municipal)", () => {
  it("distingue municipal, estatal y sin dato", () => {
    expect(etiquetaPresentacion("municipal")).toBe("Dato municipal")
    expect(etiquetaPresentacion("estatal")).toBe("Dato estatal")
    expect(etiquetaPresentacion("sin_dato")).toBe("Sin dato municipal")
    expect(etiquetaPresentacion("otra")).toBe("Sin dato")
  })
})

describe("construirCsv (UI-05: exporta lo que se muestra)", () => {
  it("una fila por indicador y territorio, con su presentación y su motivo", () => {
    const csv = construirCsv(COMPARACION)
    const lineas = csv.trim().split("\n")
    expect(lineas[0]).toBe("Indicador;Clave;Periodo;Territorio;Nivel;Valor;Presentación;Motivo;Fuente;Fecha de corte;Marcas")
    expect(lineas).toHaveLength(5)
    expect(lineas[1]).toContain("Producto interno bruto;I-010.PIB;2023;Fresnillo;Municipio;1234567;Dato municipal;;INEGI, PIBE 2023;2024-06-30")
    expect(lineas[2]).toContain("Producto interno bruto;I-010.PIB;2023;Zacatecas;Entidad;;Sin dato municipal;Sin dato municipal del IMSS;INEGI, PIBE 2023;")
    expect(lineas[3]).toContain("PIB estatal;I-020.PIB_ESTATAL;2023;Fresnillo;Municipio;999;Dato estatal;;INEGI, PIBE 2023;2024-06-30")
  })

  it("entrecomilla los campos con punto y coma o comillas", () => {
    const conPuntoYComa: Comparacion = {
      territorios: [{ cvegeo: "32010", nombre: "Fresnillo; Zacatecas", nivel: "municipio" }],
      filas: [
        {
          indicador: "I-010.X",
          nombre: 'Indicador "raro"',
          unidad: null,
          periodo: null,
          es_estatal: false,
          fuente: null,
          motivo: null,
          valores: [{ territorio: "32010", valor: "1", presentacion: "municipal", motivo: null, fecha_corte: null, fuente: null }],
        },
      ],
    }
    expect(construirCsv(conPuntoYComa)).toContain('"Fresnillo; Zacatecas"')
    expect(construirCsv(conPuntoYComa)).toContain('"Indicador ""raro"""')
  })

  it("las marcas de calidad salen en el CSV, en texto llano (R11)", () => {
    const conMarcas: Comparacion = {
      territorios: [{ cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio" }],
      filas: [
        {
          indicador: "I-010.X",
          nombre: "Indicador",
          unidad: null,
          periodo: "2025",
          es_estatal: false,
          fuente: null,
          motivo: null,
          valores: [
            {
              territorio: "32010",
              valor: "1",
              presentacion: "municipal",
              motivo: null,
              fecha_corte: null,
              fuente: null,
              marcas: ["precision_baja", "cuestionado"],
            },
          ],
        },
      ],
    }
    const fila = construirCsv(conMarcas).trim().split("\n")[1] ?? ""
    expect(fila.endsWith(";Precisión baja, Cuestionado")).toBe(true)
  })

  it("una marca desconocida se muestra legible, no se esconde", () => {
    expect(etiquetaMarca("ruptura_metodologica")).toBe("Ruptura metodológica")
    expect(etiquetaMarca("marca_nueva_rara")).toBe("marca nueva rara")
  })

  it("sin filas no hay filas de datos", () => {
    expect(construirCsv({ territorios: [], filas: [] }).trim().split("\n")).toHaveLength(1)
  })
})

describe("matriz (C-44): extremos, barras, grupos y origen", () => {
  const [pib, estatal] = COMPARACION.filas
  const tres = (valores: [string | null, string | null, string | null]) => ({
    ...pib!,
    valores: valores.map((v, i) => ({
      territorio: `t${i}`, valor: v, presentacion: v === null ? "sin_dato" : "municipal", motivo: null, fecha_corte: null, fuente: null,
    })),
  })

  it("marca el valor más alto y el más bajo, y todos los empates", () => {
    expect(extremosFila(tres(["10", "30", "20"]))).toEqual({ altos: ["t1"], bajos: ["t0"] })
    expect(extremosFila(tres(["30", "30", "5"]))).toEqual({ altos: ["t0", "t1"], bajos: ["t2"] })
  })

  it("no marca nada con un solo valor, con valores iguales ni con datos estatales repetidos", () => {
    expect(extremosFila(tres(["10", null, null]))).toEqual({ altos: [], bajos: [] })
    expect(extremosFila(tres(["7", "7", "7"]))).toEqual({ altos: [], bajos: [] })
    expect(extremosFila(estatal!)).toEqual({ altos: [], bajos: [] })
  })

  it("la barra es proporcional al máximo de la fila y vale 0 sin dato", () => {
    const fila = tres(["10", "40", null])
    expect(proporcionBarra(fila, fila.valores[0]!)).toBe(25)
    expect(proporcionBarra(fila, fila.valores[1]!)).toBe(100)
    expect(proporcionBarra(fila, fila.valores[2]!)).toBe(0)
  })

  it("agrupa por ámbito en orden de aparición y manda lo desconocido a Otros", () => {
    const grupos = agruparPorAmbito(COMPARACION.filas, new Map([["I-010.PIB", "Económico"]]))
    expect(grupos.map((g) => g.ambito)).toEqual(["Económico", "Otros"])
  })

  it("la fuente y el corte van una vez si coinciden y por celda si difieren", () => {
    expect(origenDeFila(pib!)).toMatchObject({ fuente: "INEGI, PIBE 2023", corte: "2024-06-30", fuenteComun: true, corteComun: true })
    const distinta = { ...pib!, valores: [pib!.valores[0]!, { ...estatal!.valores[0]!, territorio: "32", fuente: "Otra", fecha_corte: "2023-01-01" }] }
    expect(origenDeFila(distinta)).toMatchObject({ fuente: null, corte: null, fuenteComun: false, corteComun: false })
  })
})

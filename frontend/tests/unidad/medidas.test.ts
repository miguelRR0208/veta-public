import { describe, expect, it } from "vitest"

import type { MapaElectoral } from "../../src/electoral/datos"
import { clasificar, colorPlanilla, COLORES_PARTIDO, type Ganadores, nombreMedida, textoGanador } from "../../src/electoral/medidas"

const ELECCION = { id: 4, cargo: "ayuntamiento", cargo_nombre: "Ayuntamiento", anio: 2024, partidos: [], independientes: [], fuente: "IEEZ" }

const zona = (clave: string, participacion: string | null, lista: number | null) => ({
  clave,
  nombre: `Municipio ${clave}`,
  valor: null,
  clase: null,
  resumen: participacion === null ? null : { participacion, lista_nominal: lista, total_votos: 1, porcentajes: {} },
})

const MAPA = {
  type: "FeatureCollection",
  features: [zona("32001", "0.40", 1000), zona("32002", "0.60", 5000), zona("32003", null, null)].map((properties) => ({ properties })),
  metadatos: { eleccion: ELECCION, nivel: "municipio", partido: [], leyenda: { cortes: [] } },
} as unknown as MapaElectoral

const GANADORES: Ganadores = {
  eleccion_id: 4,
  nivel: "municipio",
  nota: "Planilla más votada en el cómputo publicado.",
  filas: [
    { clave: "32001", partidos: ["pri", "pan", "prd"], principal: "pri", independiente: false, votos: 10, porcentaje: "0.503" },
    { clave: "32002", partidos: ["morena", "pvem"], principal: "morena", independiente: false, votos: 9, porcentaje: "0.41" },
  ],
}

describe("qué se ve en Resultados (C-23)", () => {
  it("participación y lista nominal por quintiles; sin dato, sin clase", () => {
    const p = clasificar("participacion", MAPA, null)
    expect(p.clases.get("32001")).toBe(0)
    expect(p.clases.get("32002")).toBe(1)
    expect(p.clases.get("32003")).toBeNull()
    expect(p.muestras.map((m) => m.texto)).toEqual(["40.0 % a 40.0 %", "más de 40.0 % a 60.0 %"])
    expect(p.titulo).toBe("Participación · Ayuntamiento 2024")
    const l = clasificar("lista", MAPA, null)
    expect(l.muestras.at(-1)?.texto).toBe("más de 1,000 a 5,000")
  })

  it("la planilla se colorea por el partido que la encabeza y en el ayuntamiento dice quién gobierna", () => {
    const g = clasificar("ganador", MAPA, GANADORES)
    expect(g.colores).toEqual([COLORES_PARTIDO.morena, COLORES_PARTIDO.pri])
    expect(g.clases.get("32001")).toBe(1)
    expect(g.clases.get("32003")).toBeNull()
    expect(g.titulo).toBe("Quién gobierna (planilla ganadora) · Ayuntamiento 2024")
    expect(g.nota).toMatch(/cómputo publicado/)
    expect(nombreMedida("ganador", { ...ELECCION, cargo: "gubernatura" } as never)).toBe("Planilla más votada")
    expect(colorPlanilla({ principal: "fmz", independiente: false })).toBe("#64748B")
    expect(textoGanador(GANADORES.filas[0], null)).toBe("PRI · PAN · PRD, 50.3 %")
  })
})

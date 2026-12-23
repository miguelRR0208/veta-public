import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import type { Ficha } from "../../src/territorial/datos"
import { FichaMunicipio } from "../../src/territorial/ficha/FichaMunicipio"
import { MAXIMO_DESTACADOS } from "../../src/territorial/ficha/LoQueDestaca"

// Datos sintéticos: ningún indicador ni explicación sale de la campaña real.
const cifra = (clave: string, nombre: string, dato_id: number) => ({
  dato_id,
  indicador: { clave, nombre, definicion: "", sentido: "neutro", unidad: "porcentaje", denominador: null },
  valor: "10.0",
  valor_estatal: null,
  diferencia_estatal: null,
  lugar_estatal: null,
  total_lugares: null,
  marcas: [],
  distribucion: [],
  periodo: "2020",
  periodo_anterior: null,
  valor_anterior: null,
  cambio: null,
  fuente: "Fuente A",
  fecha_corte: "2020-03-15",
  cv: null,
  limite_inferior: null,
  limite_superior: null,
  nota_metodologia: null,
  metodologia_version: "1",
})

const FICHA = {
  territorio: { cvegeo: "32010", nombre: "Municipio Uno", nivel: "municipio", padre: "32", area_km2: "10.0", cabecera: null, localidades: 3 },
  ambitos: [
    { clave: "poblacion", nombre: "Población", temas: [{ clave: "t1", nombre: "Tema 1", cifras: [cifra("I-1", "Indicador uno", 1)] }] },
    { clave: "educacion", nombre: "Educación", temas: [{ clave: "t2", nombre: "Tema 2", cifras: [cifra("I-2", "Indicador dos", 2)] }] },
  ],
} as unknown as Ficha

const destacado = (n: number, indicador_clave: string) => ({
  indicador_clave,
  indicador: `Indicador ${n}`,
  regla: "extremo_estatal",
  explicacion: `Explicación en texto llano número ${n}.`,
  valor_id: n,
  marcas: n === 1 ? ["estimado"] : [],
})
// Uno más que el máximo: el último queda detrás de «Ver todos».
const DESTACADOS = Array.from({ length: MAXIMO_DESTACADOS + 1 }, (_, i) => destacado(i + 1, i === 0 ? "I-2" : "I-1"))

let pedidas: string[] = []

beforeEach(() => {
  pedidas = []
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidas.push(url.pathname)
      if (url.pathname === "/api/destacados/32010") return Response.json(DESTACADOS)
      return new Response("{}", { status: 404 })
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const montar = (campanaId: number | null, navegar = vi.fn()) =>
  render(<FichaMunicipio api={crearCliente()} ficha={FICHA} campanaId={campanaId} navegar={navegar} />)

describe("«Lo que destaca» en la ficha (UI-04)", () => {
  it("va bajo el resumen, en texto llano, con la leyenda de la configuración y hasta el máximo de renglones", async () => {
    montar(7)
    const bloque = await screen.findByRole("region", { name: "Lo que destaca" })
    for (const d of DESTACADOS.slice(0, MAXIMO_DESTACADOS)) {
      expect(await within(bloque).findByText(d.explicacion)).toBeInTheDocument()
    }
    const ultimo = DESTACADOS[MAXIMO_DESTACADOS]
    expect(within(bloque).queryByText(ultimo?.explicacion ?? "")).not.toBeInTheDocument()
    expect(within(bloque).getByText(/Sigue la configuración de la campaña/)).toBeInTheDocument()
    expect(within(bloque).getByText("estimado")).toBeInTheDocument()
    await userEvent.setup().click(within(bloque).getByRole("button", { name: `Ver todos (${DESTACADOS.length})` }))
    expect(within(bloque).getByText(ultimo?.explicacion ?? "")).toBeInTheDocument()
  })

  it("cada renglón lleva a la pestaña de su indicador", async () => {
    montar(7)
    const bloque = await screen.findByRole("region", { name: "Lo que destaca" })
    const primero = DESTACADOS[0]
    await userEvent.setup().click(await within(bloque).findByRole("button", { name: new RegExp(primero?.explicacion ?? "") }))
    const ambito = FICHA.ambitos.find((a) => a.temas.some((t) => t.cifras.some((c) => c.indicador.clave === primero?.indicador_clave)))
    expect(screen.getByRole("tab", { name: ambito?.nombre })).toHaveAttribute("aria-selected", "true")
  })

  it("sin campaña activa muestra un aviso breve y no pide datos", () => {
    montar(null)
    const bloque = screen.getByRole("region", { name: "Lo que destaca" })
    expect(within(bloque).getByText("Elige una campaña para ver lo que destaca.")).toBeInTheDocument()
    expect(pedidas).not.toContain("/api/destacados/32010")
  })

  it("«Resumen informativo» abre la exportación con el resumen informativo del municipio (E11)", async () => {
    const navegar = vi.fn()
    montar(7, navegar)
    await userEvent.setup().click(screen.getByRole("button", { name: "Resumen informativo" }))
    const destino = new URL(String(navegar.mock.calls[0]?.[0]), "http://localhost")
    expect(destino.pathname).toBe("/entregables")
    expect(Object.fromEntries(destino.searchParams)).toEqual({
      tipo: "resumen_informativo",
      cvegeo: FICHA.territorio.cvegeo,
      nombre: FICHA.territorio.nombre,
    })
  })
})

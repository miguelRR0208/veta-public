/**
 * C-38 «Conteos automáticos sin captura»: textos del conteo, pestaña «Volumen» de UI-08, bloque de UI-14 y línea
 * de UI-01. Datos sintéticos de `tests/datos-volumen.ts`; lo esperado sale de ellos.
 */
import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { NotasAutomaticas } from "../../src/demanda/NotasAutomaticas"
import { textoCorte, textoNotas, textoPico, textoRotulo, textoSemana, type Volumen } from "../../src/entorno/notas"
import { PestanaVolumen } from "../../src/entorno/Volumen"
import { Panorama } from "../../src/panorama/Panorama"
import { VOLUMEN } from "../datos-volumen"

const V = VOLUMEN as unknown as Volumen
const ROTULO = /Conteo automático de notas, no es una encuesta\. Fuente: Búsquedas automáticas de VETA en prensa .* Corte: última nota encontrada el /

function simular(volumen: unknown = VOLUMEN) {
  const pedidas: string[] = []
  vi.stubGlobal(
    "fetch",
    vi.fn(async (peticion: Request) => {
      const ruta = new URL(peticion.url).pathname
      pedidas.push(ruta)
      if (ruta === "/api/entorno/volumen" && volumen) return Response.json(volumen)
      return new Response("{}", { status: 404 })
    }),
  )
  return pedidas
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("textos del conteo automático", () => {
  it("las notas llevan el medio propio aparte y el singular", () => {
    expect(textoNotas(1)).toBe("1 nota")
    expect(textoNotas(1234, 0)).toBe("1,234 notas")
    expect(textoNotas(20, 2)).toBe("20 notas (2 de medio propio)")
  })

  it("el rótulo dice que no es encuesta, la fuente y el corte", () => {
    expect(textoRotulo(V)).toMatch(ROTULO)
    expect(textoCorte(null)).toBe("Corte: todavía no hay notas recolectadas.")
  })

  it("la línea de la semana dice el absoluto, el tema con más notas y lo que va de la semana en curso", () => {
    const u = VOLUMEN.ultima_cerrada
    const texto = textoSemana(V)
    expect(texto).toContain(`(la última cerrada): ${u.notas} notas (${u.medio_propio} de medio propio) nuevas`)
    expect(texto).toContain(`el tema con más notas fue «${u.tema_nombre}» (${u.tema_notas})`)
    expect(texto).toContain(`Van ${VOLUMEN.notas_en_curso} notas en la semana en curso.`)
    const vacia = { ultima_cerrada: { ...V.ultima_cerrada, notas: 0, medio_propio: 0, tema: null, tema_nombre: null, tema_notas: 0 }, notas_en_curso: 0 }
    expect(textoSemana(vacia)).toMatch(/\(la última cerrada\): ninguna nota nueva\.$/)
    const sinTema = { ultima_cerrada: { ...V.ultima_cerrada, notas: 1, medio_propio: 0, tema: null, tema_nombre: null }, notas_en_curso: 0 }
    expect(textoSemana(sinTema)).toMatch(/: 1 nota nueva\.$/)
  })

  it("el pico dice sus independientes, lo previo y el promedio", () => {
    const [actor] = V.picos
    expect(textoPico(actor!)).toMatch(/^Actor «Actor A»: 9 notas independientes .* contra 4 y 3 antes \(promedio 3\.5\)\.$/)
  })
})

describe("UI-08: pestaña «Volumen»", () => {
  it("rótulo, picos, tabla por semana con el medio propio aparte y medios con el propio marcado", async () => {
    render(<PestanaVolumen v={V} />)
    expect(screen.getByRole("note")).toHaveTextContent(ROTULO)
    expect(screen.getByRole("heading", { name: `Picos de volumen (${VOLUMEN.picos.length})` })).toBeInTheDocument()
    expect(screen.getByText(/Actor «Actor A»: 9 notas independientes/)).toBeInTheDocument()

    const tabla = screen.getByRole("table", { name: /Notas por semana, por actor/ })
    expect(within(tabla).getAllByRole("columnheader")).toHaveLength(VOLUMEN.semanas.length + 2)
    expect(within(tabla).getByRole("columnheader", { name: /En curso/ })).toBeInTheDocument()
    const fila = within(tabla).getByRole("row", { name: /^Actor A/ })
    expect(fila).toHaveTextContent("Pico")
    expect(fila).toHaveTextContent("2 de medio propio")
    expect(within(tabla).getAllByRole("row")).toHaveLength(VOLUMEN.por_actor.length + 2) // encabezado y total

    await userEvent.click(screen.getByRole("button", { name: "Por tema" }))
    const porTema = screen.getByRole("table", { name: /Notas por semana, por tema/ })
    expect(within(porTema).getAllByRole("row")).toHaveLength(10 + 2)
    await userEvent.click(screen.getByRole("button", { name: `Mostrar los ${VOLUMEN.por_tema.length}` }))
    expect(within(porTema).getAllByRole("row")).toHaveLength(VOLUMEN.por_tema.length + 2)

    const medios = screen.getByRole("table", { name: /Notas por medio/ })
    expect(within(within(medios).getByRole("row", { name: /Medio P/ })).getByText("Medio propio")).toBeInTheDocument()
    expect(within(within(medios).getByRole("row", { name: /Diario Uno/ })).queryByText("Medio propio")).toBeNull()
  })

  it("sin picos ni notas lo dice", () => {
    const vacio = { ...V, picos: [], por_actor: [], medios: [], cobertura_desde: null }
    render(<PestanaVolumen v={vacio} />)
    expect(screen.getByText("Ningún pico en las semanas mostradas.")).toBeInTheDocument()
    expect(screen.getByText(/Todavía no hay semanas recolectadas suficientes/)).toBeInTheDocument()
    expect(screen.getByText(/Ninguna búsqueda de este tipo encontró notas/)).toBeInTheDocument()
    expect(screen.getByText("Sin notas en las semanas mostradas.")).toBeInTheDocument()
  })
})

describe("UI-14: bloque «Notas por tema y municipio»", () => {
  it("muestra el rótulo y las combinaciones de más a menos, con el medio propio aparte", async () => {
    simular()
    render(<NotasAutomaticas api={crearCliente()} />)
    const bloque = await screen.findByRole("region", { name: "Notas por tema y municipio" })
    expect(await within(bloque).findByRole("note")).toHaveTextContent(ROTULO)
    expect(within(bloque).getByText(/Todavía no son señales de demanda/)).toBeInTheDocument()
    const filas = within(bloque).getAllByRole("row")
    expect(filas).toHaveLength(10 + 1)
    expect(filas[1]).toHaveTextContent("AguaMunicipio Uno14 notas (2 de medio propio)")
    await userEvent.click(within(bloque).getByRole("button", { name: `Mostrar las ${VOLUMEN.tema_municipio.length} combinaciones` }))
    expect(within(bloque).getAllByRole("row")).toHaveLength(VOLUMEN.tema_municipio.length + 1)
  })

  it("si la lectura falla lo avisa", async () => {
    simular(null)
    render(<NotasAutomaticas api={crearCliente()} />)
    expect(await screen.findByText("No se pudo leer el conteo de notas.")).toBeInTheDocument()
  })
})

describe("UI-01: línea del conteo de notas", () => {
  it("se lee aun sin campaña activa, con su rótulo y el acceso a la pestaña", async () => {
    const pedidas = simular()
    const navegar = vi.fn()
    render(<Panorama api={crearCliente()} hayCampana={false} navegar={navegar} />)
    const linea = await screen.findByRole("region", { name: "Notas de la semana" })
    expect(within(linea).getByText(new RegExp(`${VOLUMEN.ultima_cerrada.notas} notas \\(2 de medio propio\\) nuevas; el tema con más notas fue «Agua»`))).toBeInTheDocument()
    expect(within(linea).getByRole("note")).toHaveTextContent(ROTULO)
    await userEvent.click(within(linea).getByRole("link", { name: "Ver el volumen de notas" }))
    expect(navegar).toHaveBeenCalledWith("/entorno?vista=conversacion&seccion=volumen")
    expect(pedidas).toContain("/api/entorno/volumen")
  })
})

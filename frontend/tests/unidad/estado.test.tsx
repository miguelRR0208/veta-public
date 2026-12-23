import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { cifra, cifraGrande, enMiles } from "../../src/estado/formato"
import { MiEstado } from "../../src/estado/MiEstado"
import { porValor, proyectar } from "../../src/estado/minimapa"
import { buscarRuta, RUTAS } from "../../src/navegacion/rutas"
import { MAPA, responderEstado } from "../datos-estado"

// La envoltura de ECharts necesita un lienzo de verdad: aquí es una imagen con su descripción.
vi.mock("../../src/estado/graficas/GraficaEstado", () => ({
  GraficaEstado: ({ descripcion }: { descripcion: string }) => <div role="img" aria-label={descripcion} />,
}))

// Datos sintéticos (tests/datos-estado.ts): ninguna cifra es real.
let pedidas: string[] = []
let fallas = new Set<string>()

beforeEach(() => {
  pedidas = []
  fallas = new Set()
  Element.prototype.scrollIntoView = vi.fn()
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidas.push(url.pathname)
      if (fallas.has(url.pathname)) return new Response("{}", { status: 500 })
      const json = responderEstado(url)
      return json === null ? new Response("{}", { status: 404 }) : Response.json(json)
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const secciones = () => pedidas.filter((p) => p.startsWith("/api/estado/secciones/"))

async function montar() {
  render(<MiEstado api={crearCliente()} />)
  await screen.findByRole("heading", { level: 2, name: /Estado Ejemplo/ })
}

describe("ruta de Mi estado", () => {
  it("está en la navegación, después de Inteligencia territorial", () => {
    expect(buscarRuta("/estado")).toMatchObject({ titulo: "Mi estado", ui: "UI-15", etapa: "E13", seccion: "trabajo" })
    const titulos = RUTAS.map((r) => r.titulo)
    expect(titulos.indexOf("Mi estado")).toBe(titulos.indexOf("Inteligencia territorial") + 1)
  })
})

describe("cifras de Mi estado", () => {
  it("un dato que falta es «Sin dato», nunca cero", () => {
    expect(cifra(null)).toBe("Sin dato")
    expect(cifra("")).toBe("Sin dato")
    expect(cifra("0")).toBe("0")
    expect(cifra("1234.56")).toBe("1,234.6")
  })

  it("la cifra protagonista se parte en número y escala y conserva el número completo", () => {
    expect(cifraGrande("1681468")).toEqual({ numero: "1.68", escala: "millones", completo: "1,681,468" })
    expect(cifraGrande("246916")).toEqual({ numero: "246.9", escala: "mil", completo: "246,916" })
    expect(cifraGrande("987")).toEqual({ numero: "987", escala: "", completo: "987" })
    expect(enMiles(246916)).toBe("247 mil")
    expect(enMiles(6191)).toBe("6.2 mil")
  })
})

describe("minimapa", () => {
  it("proyecta el GeoJSON a trazos y conserva la clase que mandó el servidor", () => {
    const m = proyectar(MAPA as never)
    expect(m.trazos.map((t) => [t.cvegeo, t.clase, t.valor])).toEqual([
      ["32001", 4, 900000],
      ["32002", 2, 300000],
      ["32003", 0, 34567],
    ])
    expect(m.ancho).toBe(1000)
    // Tres cuadros de 1° en fila a 23.5° N: más ancho que alto, corregido por el coseno de la latitud.
    expect(m.alto).toBeGreaterThan(330)
    expect(m.alto).toBeLessThan(400)
    expect(m.trazos[0]?.d.startsWith("M0 ")).toBe(true)
    expect(m.trazos[0]?.d.endsWith("Z")).toBe(true)
  })

  it("la tabla va de mayor a menor y deja al final lo que no tiene dato", () => {
    const m = proyectar(MAPA as never)
    const conHueco = [{ ...m.trazos[2]!, valor: null }, m.trazos[1]!, m.trazos[0]!]
    expect(porValor(conHueco).map((t) => t.cvegeo)).toEqual(["32001", "32002", "32003"])
  })
})

describe("pantalla Mi estado", () => {
  it("pinta la portada con la población, los municipios, el minimapa y el mosaico", async () => {
    await montar()
    expect(screen.getByText("1.23")).toBeInTheDocument()
    expect(screen.getByText(/millones de habitantes/)).toBeInTheDocument()
    expect(screen.getByText(/\(1,234,567\)/)).toBeInTheDocument()
    const mapa = await screen.findByRole("img", { name: /Mapa de población por municipio/ })
    expect(mapa.querySelectorAll("path")).toHaveLength(3)
    const tabla = screen.getByRole("table", { name: /Población por municipio, 2025/ })
    expect(within(tabla).getAllByRole("rowheader").map((c) => c.textContent)).toEqual(["Municipio Uno", "Municipio Dos", "Municipio Tres"])
    const mosaico = screen.getByRole("list", { name: "Cifras titulares del estado" })
    expect(within(mosaico).getAllByRole("listitem")).toHaveLength(2) // el tema sin titular no deja casilla vacía
    expect(within(mosaico).getByText(/cifra provisional del tema/)).toBeInTheDocument()
    expect(pedidas).toContain("/api/mapa/municipios")
  })

  it("solo el primer tema abre desplegado y solo él pide su sección", async () => {
    await montar()
    await screen.findByRole("img", { name: /Gráfica: Gráfica delitos, 2025/ })
    expect(secciones()).toEqual(["/api/estado/secciones/seguridad"])
    expect(screen.getByRole("button", { name: "Contraer" })).toHaveAttribute("aria-expanded", "true")
    expect(screen.getAllByRole("button", { name: "Ver gráficas" })).toHaveLength(2)
    expect(screen.queryByRole("heading", { level: 4, name: "Gráfica piramide" })).not.toBeInTheDocument()
  })

  it("abrir un tema lo pide una sola vez; cerrarlo y reabrirlo no pide nada", async () => {
    const usuario = userEvent.setup()
    await montar()
    const poblacion = screen.getByRole("region", { name: "Población" })
    await usuario.click(within(poblacion).getByRole("button", { name: "Ver gráficas" }))
    await within(poblacion).findByRole("img", { name: /Gráfica: Gráfica piramide, 2025/ })
    await usuario.click(within(poblacion).getByRole("button", { name: "Contraer" }))
    expect(within(poblacion).queryByRole("img", { name: /Gráfica:/ })).not.toBeInTheDocument()
    await usuario.click(within(poblacion).getByRole("button", { name: "Ver gráficas" }))
    await within(poblacion).findByRole("img", { name: /Gráfica: Gráfica piramide, 2025/ })
    expect(secciones()).toEqual(["/api/estado/secciones/seguridad", "/api/estado/secciones/poblacion"])
  })

  it("un tema sin datos muestra sus tarjetas en espera de su fuente y no pide su sección", async () => {
    const usuario = userEvent.setup()
    await montar()
    const bienestar = screen.getByRole("region", { name: "Bienestar" })
    expect(within(bienestar).getByText(/esperan su fuente/)).toBeInTheDocument()
    await usuario.click(within(bienestar).getByRole("button", { name: "Ver gráficas" }))
    const tarjeta = within(bienestar).getByRole("article", { name: "Gráfica programas" })
    expect(within(tarjeta).getByText("En espera de su fuente")).toBeInTheDocument()
    expect(within(tarjeta).getByText("La fuente está por definir.")).toBeInTheDocument()
    expect(secciones()).not.toContain("/api/estado/secciones/bienestar")
  })

  it("la tabla escribe «Sin dato» donde no hay valor y el periodo cambia sin pedir nada", async () => {
    const usuario = userEvent.setup()
    await montar()
    const tarjeta = await screen.findByRole("article", { name: "Gráfica delitos" })
    await usuario.click(await within(tarjeta).findByRole("button", { name: "Ver tabla" }))
    const fila = (nombre: string) => within(within(tarjeta).getByRole("row", { name: new RegExp(nombre) })).getByRole("cell").textContent
    expect([fila("Delito A"), fila("Delito B"), fila("Delito C")]).toEqual(["41.5", "Sin dato", "7"])
    const antes = pedidas.length
    await usuario.click(within(tarjeta).getByRole("button", { name: "2023" }))
    expect(within(tarjeta).getByRole("button", { name: "2023" })).toHaveAttribute("aria-pressed", "true")
    expect(fila("Delito B")).toBe("12.3")
    expect(pedidas).toHaveLength(antes)
    // «preliminar» no se repite en la calidad del dato: su nota dice de qué periodo es.
    expect(within(tarjeta).getByText("Calidad del dato: precisión baja.")).toBeInTheDocument()
    expect(within(tarjeta).getByText("Cifras preliminares de la fuente: 2025.")).toBeInTheDocument()
    expect(within(tarjeta).getByText("Nota de ejemplo de la tarjeta.")).toBeInTheDocument()
    expect(within(tarjeta).getByText("Solo estatal")).toBeInTheDocument()
  })

  it("una serie de tiempo lleva sus periodos como filas, su aviso de ruptura y el nivel municipal", async () => {
    const usuario = userEvent.setup()
    await montar()
    const tarjeta = await screen.findByRole("article", { name: "Gráfica carpetas" })
    await usuario.click(await within(tarjeta).findByRole("button", { name: "Ver tabla" }))
    await within(tarjeta).findByRole("table")
    expect(within(tarjeta).getByRole("columnheader", { name: "Periodo" })).toBeInTheDocument()
    expect(within(tarjeta).getAllByRole("rowheader").map((c) => c.textContent)).toEqual(["2023", "2024", "2025"])
    expect(within(tarjeta).getByText(/antes cambió la metodología/)).toBeInTheDocument()
    expect(within(tarjeta).getByText(/Existe por municipio/)).toBeInTheDocument()
    expect(within(tarjeta).queryByRole("group", { name: "Periodo" })).not.toBeInTheDocument()
  })

  it("una tarjeta en espera dentro de un tema con datos no espera a la sección", async () => {
    await montar()
    const tarjeta = screen.getByRole("article", { name: "Gráfica victimas" })
    expect(within(tarjeta).getByText("En espera de los tabulados de ejemplo.")).toBeInTheDocument()
  })

  it("un ancla abre y carga primero ese tema", async () => {
    window.history.replaceState(null, "", "/estado#poblacion-st0")
    await montar()
    const poblacion = screen.getByRole("region", { name: "Población" })
    await within(poblacion).findByRole("img", { name: /Gráfica: Gráfica piramide/ })
    expect(secciones()).toEqual(["/api/estado/secciones/poblacion"])
    expect(within(screen.getByRole("region", { name: "Seguridad" })).getByRole("button", { name: "Ver gráficas" })).toBeInTheDocument()
    await waitFor(() => expect(Element.prototype.scrollIntoView).toHaveBeenCalled())
  })

  it("el índice abre el tema al que lleva y se puede ocultar", async () => {
    const usuario = userEvent.setup()
    await montar()
    const temas = screen.getByRole("navigation", { name: "Temas de Mi estado" })
    expect(within(temas).getAllByRole("link").map((a) => a.textContent)).toEqual(["Seguridad", "Bienestar", "Población"])
    await usuario.click(within(temas).getByRole("link", { name: "Población" }))
    await within(screen.getByRole("region", { name: "Población" })).findByRole("img", { name: /Gráfica:/ })
    expect(window.location.hash).toBe("#poblacion")
    const plegar = screen.getByRole("button", { name: "Ocultar" })
    expect(plegar).toHaveAttribute("aria-expanded", "true")
    await usuario.click(plegar)
    expect(screen.getByRole("button", { name: "Secciones" })).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByRole("navigation", { name: "Temas de Mi estado" })).not.toBeInTheDocument()
  })

  it("si la sección falla lo dice y «Reintentar» la vuelve a pedir", async () => {
    const usuario = userEvent.setup()
    fallas.add("/api/estado/secciones/seguridad")
    await montar()
    const tarjeta = screen.getByRole("article", { name: "Gráfica delitos" })
    await within(tarjeta).findByText("No se pudo cargar.")
    fallas.clear()
    await usuario.click(within(tarjeta).getByRole("button", { name: "Reintentar" }))
    await within(tarjeta).findByRole("img", { name: /Gráfica:/ })
    expect(secciones()).toHaveLength(2)
  })

  it("si el índice falla lo dice en lugar de dejar la pantalla vacía", async () => {
    fallas.add("/api/estado/indice")
    render(<MiEstado api={crearCliente()} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo cargar Mi estado")
  })
})

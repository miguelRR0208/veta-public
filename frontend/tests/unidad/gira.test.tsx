/**
 * UI-07 «Gira y cobertura» y la línea de cobertura de la ficha (E11, sesión 4). Datos sintéticos de
 * `tests/datos-gira.ts`; lo esperado se calcula desde ellos.
 */
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { claseCobertura, COBERTURAS } from "../../src/campana/formato"
import { Visitas } from "../../src/discurso/Visitas"
import {
  conteoPorClase,
  desdeMeses,
  filtrarPorClase,
  nombreMes,
  porMes,
  rutaMapaCobertura,
  temasOrdenados,
  textoDias,
} from "../../src/gira/datos"
import { Gira } from "../../src/gira/Gira"
import { capaDeConsulta } from "../../src/navegacion/capa"
import { cobertura, responderGira, visitasEstado } from "../datos-gira"

let pedidas: string[] = []

beforeEach(() => {
  pedidas = []
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidas.push(`${url.pathname}${url.search}`)
      if (url.pathname === "/api/ficha/32010/visitas")
        return Response.json({ cvegeo: "32010", total: 0, con_fecha_del_evento: 0, con_fecha_de_publicacion: 0, primera_fecha: null, ultima_fecha: null, por_actor: [], visitas: [] })
      const r = responderGira(url)
      return r === null ? new Response("{}", { status: 404 }) : Response.json(r)
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("gira (funciones puras)", () => {
  it("días desde la última visita", () => {
    expect(textoDias(null)).toBe("sin visita registrada")
    expect(textoDias(0)).toBe("hoy")
    expect(textoDias(1)).toBe("hace 1 día")
    expect(textoDias(1234)).toBe("hace 1,234 días")
  })

  it("el periodo sigue la regla de la demanda: mismo día o fin de mes; 0 = todo", () => {
    expect(desdeMeses(0, new Date(2026, 10, 12))).toBeNull()
    expect(desdeMeses(3, new Date(2026, 10, 12))).toBe("2026-08-12")
    expect(desdeMeses(1, new Date(2026, 2, 31))).toBe("2026-02-28")
    expect(desdeMeses(12, new Date(2028, 1, 29))).toBe("2027-02-28")
    expect(desdeMeses(6, new Date(2026, 1, 10))).toBe("2025-08-10")
  })

  it("conteo y filtro por clase, en el orden de la leyenda", () => {
    const filas = cobertura(null).filas
    const conteo = conteoPorClase(filas)
    expect(conteo.map((c) => c.categoria.clave)).toEqual(COBERTURAS.map((c) => c.clave))
    for (const { categoria, municipios } of conteo) expect(municipios).toBe(filas.filter((f) => f.clasificacion === categoria.clave).length)
    expect(filtrarPorClase(filas, "todas")).toHaveLength(filas.length)
    expect(filtrarPorClase(filas, "atendido").map((f) => f.cvegeo)).toEqual(["32056"])
    expect(claseCobertura("solo_de_palabra")).toBe(2)
    expect(claseCobertura(null)).toBeNull()
  })

  it("temas de más a menos y línea de tiempo por mes, lo más reciente primero", () => {
    expect(temasOrdenados({ b: 1, a: 1, c: 3 }, (c) => c.toUpperCase()).map((t) => t.clave)).toEqual(["c", "a", "b"])
    const meses = porMes(visitasEstado("actor_a", null).visitas)
    expect(meses.map((m) => m.mes)).toEqual(["2026-11", "2026-07"])
    expect(meses[0]?.visitas.map((v) => v.evento_id)).toEqual(["ev-2", "ev-3"])
    expect(nombreMes("2026-11")).toBe("Noviembre de 2026")
  })

  it("«Ver en el mapa» abre la capa Cobertura; el candidato no va en la dirección", () => {
    expect(rutaMapaCobertura("actor_a", "actor_a")).toBe("/territorial?capa=cobertura")
    expect(rutaMapaCobertura("actor_b", "actor_a")).toBe("/territorial?capa=cobertura&actor=actor_b")
    expect(capaDeConsulta("cobertura")).toBe("cobertura")
    expect(capaDeConsulta("inventada")).toBeNull()
    expect(capaDeConsulta(null)).toBeNull()
  })
})

describe("pantalla «Gira y cobertura» (UI-07)", () => {
  it("abre en el candidato: aviso, base insuficiente, prioritarios, tabla y línea de tiempo", async () => {
    const navegar = vi.fn()
    render(<Gira api={crearCliente()} hayCampana candidato="actor_a" navegar={navegar} />)
    const grupoActor = await screen.findByRole("group", { name: "Actor" })
    expect(within(grupoActor).getByRole("button", { name: /Actor A/ })).toHaveAttribute("aria-pressed", "true")
    expect(within(grupoActor).getByRole("button", { name: /Actor B/ })).toHaveAttribute("aria-pressed", "false")
    expect(within(grupoActor).getByText("candidato de la campaña")).toBeInTheDocument()
    expect(screen.queryByRole("combobox", { name: "Actor" })).not.toBeInTheDocument()
    expect(screen.getByText("¿De dónde salen estos números?")).toBeInTheDocument()
    expect(screen.getByText(/no es la agenda de nadie/)).toBeInTheDocument()
    expect(screen.getByText(/Base insuficiente: 3 documentos/)).toBeInTheDocument()

    const prioritarios = screen.getByRole("region", { name: "Prioritarios que no ha visitado" })
    const datos = cobertura(null)
    expect(within(prioritarios).getAllByRole("listitem")).toHaveLength(datos.prioritarios_sin_visita.length)
    expect(within(prioritarios).getByText(/hace 134 días/)).toBeInTheDocument()
    expect(within(prioritarios).getByText("Fecha de publicación de la nota")).toBeInTheDocument()
    expect(within(prioritarios).getByText(/Sin índice .*Nochistlán de Mejía/)).toBeInTheDocument()

    const bloque = screen.getByRole("region", { name: "¿Cómo va la cobertura de los municipios?" })
    const tabla = within(bloque).getByRole("table")
    expect(within(tabla).getAllByRole("row")).toHaveLength(datos.filas.length + 1)
    const zacatecas = within(tabla).getByRole("row", { name: /Zacatecas/ })
    expect(zacatecas).toHaveTextContent("1 solo en medio propio")
    expect(within(tabla).getByRole("row", { name: /Fresnillo/ })).toHaveTextContent("Agua y presas (2), Seguridad pública (1)")

    // Los 9 tipos de mención se despliegan como columnas.
    await userEvent.click(within(bloque).getByRole("button", { name: "Mostrar los 9 tipos de mención" }))
    expect(within(tabla).getAllByRole("columnheader")).toHaveLength(6 + 9)
    expect(within(tabla).getByRole("columnheader", { name: "Dato citado" })).toBeInTheDocument()

    // Cuatro tarjetas de clase con su cifra; filtran y la activa vuelve a «Todos».
    const clases = within(bloque).getByRole("group", { name: "Municipios por clase" })
    expect(within(clases).getByRole("button", { name: /^1 .*Atendido/ })).toBeInTheDocument()
    expect(within(clases).getByRole("button", { name: "Todos (3)" })).toHaveAttribute("aria-pressed", "true")
    await userEvent.click(within(clases).getByRole("button", { name: /Atendido/ }))
    expect(within(clases).getByRole("button", { name: /Atendido/ })).toHaveAttribute("aria-pressed", "true")
    expect(within(within(bloque).getByRole("table")).getAllByRole("row")).toHaveLength(2)
    await userEvent.click(within(clases).getByRole("button", { name: /Atendido/ }))
    expect(within(clases).getByRole("button", { name: "Todos (3)" })).toHaveAttribute("aria-pressed", "true")
    expect(within(within(bloque).getByRole("table")).getAllByRole("row")).toHaveLength(4)
    await userEvent.click(within(clases).getByRole("button", { name: /Atendido/ }))

    // Línea de tiempo: todo el historial por omisión, medio propio y fecha de nota.
    const visitas = screen.getByRole("region", { name: "Visitas" })
    const resumen = (await within(visitas).findByText("Visitas publicadas")).closest("div")!
    expect(resumen).toHaveTextContent("3")
    expect(within(visitas).getByRole("region", { name: "Noviembre de 2026" })).toBeInTheDocument()
    const publicada = within(visitas).getByRole("article", { name: /Visita a Fresnillo/ })
    expect(within(publicada).getByText("Fecha de publicación de la nota")).toBeInTheDocument()
    const temasVisita = within(publicada).getByRole("list", { name: "Temas tratados" })
    expect(within(temasVisita).getAllByRole("listitem").map((t) => t.textContent)).toEqual(["Agua y presas (2)", "Seguridad pública (1)"])
    expect(within(visitas).getByText(/Acompaña a Actor C/)).toBeInTheDocument()
    expect(within(visitas).getAllByText(/Medio propio/).length).toBeGreaterThan(0)
    expect(pedidas).toContain("/api/gira/visitas?actor=actor_a")

    await userEvent.click(within(visitas).getByRole("button", { name: "3 meses" }))
    await waitFor(() => expect(pedidas.some((p) => p.startsWith("/api/gira/visitas?actor=actor_a&desde="))).toBe(true))

    await userEvent.click(screen.getByRole("link", { name: "Ver en el mapa" }))
    expect(navegar).toHaveBeenCalledWith("/territorial?capa=cobertura")
  })

  it("un rival se ve con la prioridad de la campaña y su base", async () => {
    const navegar = vi.fn()
    render(<Gira api={crearCliente()} hayCampana candidato="actor_a" navegar={navegar} />)
    await userEvent.click(within(await screen.findByRole("group", { name: "Actor" })).getByRole("button", { name: /Actor B/ }))
    await waitFor(() => expect(pedidas).toContain("/api/gira/cobertura?actor=actor_b"))
    const prioritarios = await screen.findByRole("region", { name: "Prioritarios que no ha visitado" })
    await waitFor(() => expect(within(prioritarios).getAllByRole("listitem")).toHaveLength(cobertura("actor_b").prioritarios_sin_visita.length))
    expect(screen.queryByText(/Base insuficiente/)).not.toBeInTheDocument()
    expect(await screen.findByText("No hay visitas publicadas en el periodo.")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("link", { name: "Ver en el mapa" }))
    expect(navegar).toHaveBeenCalledWith("/territorial?capa=cobertura&actor=actor_b")
  })

  it("con más de cinco actores el selector pasa a una lista desplegable", async () => {
    const base = cobertura(null)
    const muchos = Array.from({ length: 6 }, (_, i) => ({ clave: i === 0 ? "actor_a" : `actor_${i + 1}`, nombre: `Actor ${i + 1}`, es_candidato: i === 0 }))
    vi.stubGlobal(
      "fetch",
      vi.fn(async (entrada: RequestInfo | URL) => {
        const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
        pedidas.push(`${url.pathname}${url.search}`)
        const r = url.pathname === "/api/gira/cobertura" ? { ...base, actores: muchos } : responderGira(url)
        return r === null ? new Response("{}", { status: 404 }) : Response.json(r)
      }),
    )
    render(<Gira api={crearCliente()} hayCampana candidato="actor_a" />)
    const selector = await screen.findByRole("combobox", { name: "Actor" })
    expect(selector).toHaveValue("actor_a")
    expect(screen.queryByRole("group", { name: "Actor" })).not.toBeInTheDocument()
    expect(within(selector).getByRole("option", { name: "Actor 1 (candidato de la campaña)" })).toBeInTheDocument()
  })

  it("sin campaña activa lo dice y no pide la cobertura", async () => {
    render(<Gira api={crearCliente()} hayCampana={false} candidato={null} />)
    expect(screen.getByText(/elige una campaña activa/)).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 0))
    expect(pedidas.some((p) => p.startsWith("/api/gira/"))).toBe(false)
  })
})

describe("ficha: línea de cobertura en «Visitas» (UI-04)", () => {
  it("con campaña: clase del candidato y su última visita rotulada", async () => {
    render(<Visitas api={crearCliente()} cvegeo="32010" nombre="Fresnillo" abrir={() => {}} campanaId={1} />)
    const linea = (await screen.findByText(/Cobertura de/)).closest("p")!
    expect(linea).toHaveTextContent("Cobertura de Actor A: ◇ Solo de palabra · lugar 1 en la prioridad")
    expect(linea).toHaveTextContent("última visita hace 134 días")
    expect(within(linea).getByText("Fecha de publicación de la nota")).toBeInTheDocument()
    expect(linea).toHaveTextContent("Base insuficiente")
    expect(await screen.findByText(/Todavía no hay visitas registradas en Fresnillo/)).toBeInTheDocument()
  })

  it("sin campaña no la muestra ni pide la cobertura", async () => {
    render(<Visitas api={crearCliente()} cvegeo="32010" nombre="Fresnillo" abrir={() => {}} />)
    await screen.findByText(/Todavía no hay visitas registradas/)
    expect(screen.queryByText(/Cobertura de/)).not.toBeInTheDocument()
    expect(pedidas.some((p) => p.startsWith("/api/gira/"))).toBe(false)
  })
})

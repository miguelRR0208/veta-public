import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { DESCRIPCION_ENTREGABLE, FORMATOS, NOMBRE_FORMATO, TIPOS_ENTREGABLE } from "../../src/entregables/datos"
import { Entregables } from "../../src/entregables/Entregables"
import { NOMBRE_ENTREGABLE } from "../../src/impresion/tipos"

// Datos sintéticos: ningún destinatario, escenario ni hallazgo sale de la campaña real.
const exportacion = (id: number, extra: Record<string, unknown> = {}) => ({
  id,
  tipo: "diagnostico",
  formato: "pdf",
  destinatario: "Coordinación de campaña",
  parametros: {},
  estado: "lista",
  creado_en: "2026-11-05T10:00:00-06:00",
  terminado_en: "2026-11-05T10:00:05-06:00",
  bytes: 2048,
  sha256: "a".repeat(64),
  error: null,
  fuentes: [],
  descarga: `/api/exportaciones/${id}/archivo`,
  ...extra,
})
const REGISTRO = [exportacion(2, { destinatario: "Área de comunicación" }), exportacion(1)]
const ESCENARIOS = [{ id: 4, nombre: "Escenario A" }]
const REVISADOS = [
  { hallazgo_id: "r-00010", oracion: "Oración revisada diez.", tipo: "extremo_estatal", exportable: true },
  { hallazgo_id: "r-00011", oracion: "Oración revisada once.", tipo: "tema_vacio", exportable: true },
]
const VISTA = {
  tipo: "hallazgos",
  titulo: "Hallazgos revisados de prueba",
  formato: "pdf",
  encabezado: { campana: "Campaña A", fecha: "2026-11-06", fecha_texto: "6 nov 2026", marca: "USO INTERNO", destinatario: "Coordinación" },
  fuentes: ["Fuente A"],
  estimado: false,
  grupos: [],
  total: 0,
}

let peticiones: Request[] = []
let estadoNueva = "encolada"
let respuestaPost: () => Response

beforeEach(() => {
  peticiones = []
  estadoNueva = "encolada"
  respuestaPost = () => Response.json(exportacion(3, { estado: "encolada", descarga: null, tipo: "hallazgos" }), { status: 202 })
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const peticion = entrada instanceof Request ? entrada : new Request(String(entrada))
      peticiones.push(peticion)
      const url = new URL(peticion.url, "http://localhost")
      if (url.pathname === "/api/exportaciones" && peticion.method === "POST") return respuestaPost()
      if (url.pathname === "/api/exportaciones") {
        const nueva = peticiones.some((p) => p.method === "POST" && new URL(p.url).pathname === "/api/exportaciones")
        const fila = exportacion(3, { estado: estadoNueva, tipo: "hallazgos", descarga: estadoNueva === "lista" ? "/api/exportaciones/3/archivo" : null })
        return Response.json(nueva ? [fila, ...REGISTRO] : REGISTRO)
      }
      if (url.pathname === "/api/exportaciones/vista-previa") return Response.json(VISTA)
      if (url.pathname === "/api/escenarios") return Response.json(ESCENARIOS)
      if (url.pathname === "/api/hallazgos") return Response.json({ conteos: { borrador: 0, revisado: 2, descartado: 0, caducados: 0 }, hallazgos: REVISADOS })
      return new Response("{}", { status: 404 })
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const montar = (ruta: string) => {
  window.history.replaceState(null, "", ruta)
  return render(<Entregables api={crearCliente()} hayCampana intervalo={20} />)
}

const cuerpos = async (ruta: string) =>
  Promise.all(peticiones.filter((p) => p.method === "POST" && new URL(p.url).pathname === ruta).map((p) => p.clone().json()))

describe("Exportación (UI-12)", () => {
  it("abre prellenada desde la ficha y ofrece solo los formatos del entregable", async () => {
    montar("/entregables?tipo=resumen_municipal&cvegeo=32010&nombre=Municipio%20Uno")
    expect(screen.getByRole("radio", { name: new RegExp(`^${NOMBRE_ENTREGABLE.resumen_municipal}`) })).toBeChecked()
    expect(screen.getByText("Municipio Uno")).toBeInTheDocument()
    const formatos = within(screen.getByRole("radiogroup", { name: "Formato" })).getAllByRole("radio")
    expect(formatos.map((f) => f.getAttribute("value"))).toEqual(FORMATOS.resumen_municipal)

    await userEvent.setup().click(screen.getByRole("radio", { name: new RegExp(`^${NOMBRE_ENTREGABLE.diagnostico}`) }))
    const otros = within(screen.getByRole("radiogroup", { name: "Formato" })).getAllByRole("radio")
    expect(otros.map((f) => f.getAttribute("aria-label") ?? f.closest("label")?.textContent)).toEqual(
      FORMATOS.diagnostico.map((f) => NOMBRE_FORMATO[f]),
    )
  })

  it("sugiere los destinatarios usados antes y avisa que no se escriben datos personales (R2)", async () => {
    montar("/entregables")
    const destinatario = screen.getByRole("combobox", { name: /Para quién es/ })
    expect(destinatario).toBeRequired()
    expect(screen.getByText(/no datos personales/)).toBeInTheDocument()
    const sugerencias = [...new Set(REGISTRO.map((r) => r.destinatario))]
    await waitFor(() => {
      const opciones = [...document.querySelectorAll(`#${destinatario.getAttribute("list")} option`)].map((o) => o.getAttribute("value"))
      expect(opciones).toEqual(sugerencias)
    })
  })

  it("la vista previa dibuja la vista de impresión con los mismos datos", async () => {
    const user = userEvent.setup()
    montar("/entregables?tipo=hallazgos&hallazgos=r-00010")
    await user.type(screen.getByRole("combobox", { name: /Para quién es/ }), "Coordinación")
    await user.click(screen.getByRole("button", { name: "Ver vista previa" }))
    const vista = await screen.findByRole("region", { name: "Vista previa" })
    expect(await within(vista).findByRole("heading", { name: VISTA.titulo })).toBeInTheDocument()
    const [cuerpo] = await cuerpos("/api/exportaciones/vista-previa")
    expect(cuerpo).toMatchObject({ tipo: "hallazgos", hallazgos: ["r-00010"], destinatario: "Coordinación" })
  })

  it("exportar encola, muestra «En cola» y al terminar ofrece la descarga", async () => {
    const user = userEvent.setup()
    montar("/entregables?tipo=hallazgos")
    await within(await screen.findByRole("group", { name: "Hallazgos" })).findByText(REVISADOS[0]?.oracion ?? "")
    await user.type(screen.getByRole("combobox", { name: /Para quién es/ }), "Coordinación")
    await user.click(screen.getByRole("button", { name: "Exportar" }))
    const registro = screen.getByRole("region", { name: "Lo que ya se exportó" })
    expect(await within(registro).findByText("En cola")).toBeInTheDocument()
    const [cuerpo] = await cuerpos("/api/exportaciones")
    expect(cuerpo).toMatchObject({ tipo: "hallazgos", formato: FORMATOS.hallazgos[0], destinatario: "Coordinación" })
    expect(cuerpo.hallazgos ?? null).toBeNull()

    estadoNueva = "lista"
    await waitFor(() => {
      const descargas = within(registro).getAllByRole("link", { name: /Descargar/ })
      expect(descargas.map((d) => d.getAttribute("href"))).toContain("/api/exportaciones/3/archivo")
    })
    expect(within(registro).queryByText("En cola")).not.toBeInTheDocument()
  })

  it("si la API lo niega (por ejemplo, veda), dice por qué", async () => {
    const motivo = "Durante la veda no se exportan encuestas."
    respuestaPost = () => Response.json({ detail: motivo }, { status: 409 })
    const user = userEvent.setup()
    montar("/entregables?tipo=diagnostico")
    await user.type(screen.getByRole("combobox", { name: /Para quién es/ }), "Coordinación")
    await user.click(screen.getByRole("button", { name: "Exportar" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(motivo)
  })

  it("el escenario llega elegido desde su capa", async () => {
    montar(`/entregables?tipo=escenarios&escenario=${ESCENARIOS[0]?.id}`)
    const selector = await screen.findByRole("combobox", { name: "Escenario" })
    await waitFor(() => expect(selector).toHaveValue(String(ESCENARIOS[0]?.id)))
  })

  it("muestra el entregable con su nombre en el registro", async () => {
    montar("/entregables")
    const registro = screen.getByRole("region", { name: "Lo que ya se exportó" })
    const tipos = [...new Set(REGISTRO.map((r) => NOMBRE_ENTREGABLE[r.tipo as keyof typeof NOMBRE_ENTREGABLE]))]
    for (const t of tipos) expect((await within(registro).findAllByText(t)).length).toBeGreaterThan(0)
  })

  it("elige el entregable con tarjetas-radio que dicen qué contienen", async () => {
    const user = userEvent.setup()
    montar("/entregables")
    const grupo = screen.getByRole("radiogroup", { name: "Entregable" })
    const tarjetas = within(grupo).getAllByRole("radio")
    expect(tarjetas).toHaveLength(TIPOS_ENTREGABLE.length)
    for (const t of TIPOS_ENTREGABLE) expect(within(grupo).getByText(DESCRIPCION_ENTREGABLE[t])).toBeInTheDocument()
    await user.click(within(grupo).getByRole("radio", { name: new RegExp(`^${NOMBRE_ENTREGABLE.diagnostico}`) }))
    expect(screen.getByText("Este entregable no necesita más datos.")).toBeInTheDocument()
  })

  it("antes de la vista previa muestra la hoja vacía y la frase guía", () => {
    montar("/entregables")
    expect(screen.getByText("Pulsa “Ver vista previa”: se dibuja igual que el archivo.")).toBeInTheDocument()
  })

  it("la huella del archivo va plegada, con su texto completo", async () => {
    montar("/entregables")
    const registro = screen.getByRole("region", { name: "Lo que ya se exportó" })
    const resumenes = await within(registro).findAllByText("Huella del archivo")
    expect(resumenes.length).toBe(REGISTRO.length)
    const huella = registro.querySelector("code")
    expect(huella).toHaveTextContent("a".repeat(64))
    expect(huella).toHaveAttribute("title", "a".repeat(64))
    expect(within(registro).getAllByText("Lista").length).toBeGreaterThan(0)
  })
})

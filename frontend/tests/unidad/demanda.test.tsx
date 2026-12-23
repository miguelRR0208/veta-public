import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { LoQueSePide } from "../../src/discurso/LoQueSePide"

// Datos sintéticos: ningún medio ni nota sale de la campaña real.
const DEMANDA = {
  cvegeo: "32010",
  meses: 12,
  desde: "2025-11-09",
  senales: 4,
  documentos: 3,
  en_medio_propio: 1,
  primera_fecha: "2026-10-01",
  ultima_fecha: "2026-11-02",
  temas: [
    { clave: "agua", descripcion: "Agua", ambito: "Agua", documentos: 3, en_medio_propio: 1, por_tipo: [["queja", 3], ["peticion", 1]] },
  ],
  por_mes: [
    { mes: "2026-10", documentos: 1, en_medio_propio: 0 },
    { mes: "2026-11", documentos: 2, en_medio_propio: 1 },
  ],
  recientes: [
    {
      senal_id: 7,
      tipo: "queja",
      tema: "agua",
      tema_descripcion: "Agua",
      formulada_por: "ciudadania",
      fecha: "2026-11-02",
      doc_id: "p-2",
      titulo: "Titular dos",
      medio: "Medio P",
      medio_propio: true,
      localizador: "§1",
    },
  ],
}

let pedidas: string[] = []

beforeEach(() => {
  pedidas = []
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidas.push(`${url.pathname}${url.search}`)
      if (url.pathname !== "/api/ficha/32010/demanda") return new Response("{}", { status: 404 })
      const meses = Number(url.searchParams.get("meses"))
      return Response.json(meses === 3 ? { ...DEMANDA, senales: 0, documentos: 0, en_medio_propio: 0, temas: [], por_mes: [], recientes: [] } : DEMANDA)
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("«Lo que se pide» (UI-04, RF-M2-04)", () => {
  it("cuenta señales y documentos de todos los medios, sin desglose del medio propio, y dice que no es encuesta (C-19)", async () => {
    const abrir = vi.fn()
    render(<LoQueSePide api={crearCliente()} cvegeo="32010" nombre="Municipio Uno" abrir={abrir} />)
    const resumen = await screen.findByText(/de demanda en/)
    expect(resumen).toHaveTextContent("4 señales de demanda en 3 documentos")
    expect(resumen).not.toHaveTextContent(/medios? propios?/)
    expect(screen.getByText(/no encuesta ni medición de opinión/)).toBeInTheDocument()
    expect(pedidas[0]).toBe("/api/ficha/32010/demanda?meses=12") // 12 por omisión (E11, decisión 13)
    expect(screen.getByRole("button", { name: "12 meses" })).toHaveAttribute("aria-pressed", "true")

    const tema = screen.getAllByText("Agua", { selector: "strong" })[0]!.closest("li")!
    expect(tema).toHaveTextContent("3 documentos")
    expect(tema).not.toHaveTextContent("medio propio")
    expect(tema).toHaveTextContent("Queja: 3 · Petición: 1")

    const reciente = screen.getByRole("article", { name: "Queja sobre Agua" })
    expect(within(reciente).getByText(/Medio propio/)).toBeInTheDocument()
    expect(reciente).toHaveTextContent("La formula: Ciudadanía")
    await userEvent.click(within(reciente).getByRole("button", { name: "Ver evidencia" }))
    expect(abrir).toHaveBeenCalledWith({ tipo: "senal_ciudadana", clave: "7" })
  })

  it("cambiar el periodo vuelve a leer y dice cuando no hay señales", async () => {
    render(<LoQueSePide api={crearCliente()} cvegeo="32010" nombre="Municipio Uno" abrir={() => {}} />)
    await screen.findByText(/de demanda en/)
    await userEvent.click(screen.getByRole("button", { name: "3 meses" }))
    expect(await screen.findByText(/En los últimos 3 meses no hay señales de demanda registradas para Municipio Uno/)).toBeInTheDocument()
    expect(pedidas).toContain("/api/ficha/32010/demanda?meses=3")
  })
})

/**
 * «Lo que se comenta» (CitasRedes, UI-14): las citas de redes por grupo o página. Datos sintéticos; el servidor
 * simulado filtra por fuente, municipio y tema y pagina con el cursor `despues_de` y `limite` como
 * `/api/demanda/redes`.
 */
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import {
  type CitaRedes,
  CitasRedes,
  type FuenteRedes,
  type LoQueSeComenta,
  recortar,
  textoClaseCita,
  textoClaseFuente,
  textoFuenteCita,
  textoTamano,
} from "../../src/demanda/CitasRedes"

const NOTA = "Publicaciones públicas de grupos y páginas de Facebook, anonimizadas. Muestra lo que se comenta, no cuánta gente lo piensa."
const LARGA = `${"En la colonia llevamos semanas sin agua y nadie de la presidencia viene a ver qué pasa con la tubería ".repeat(4)}fin.`

const MUNICIPIOS = { "32010": "Fresnillo", "32056": "Zacatecas" } as const
const TEMAS = { agua: "Agua y presas", seguridad: "Seguridad" } as const

function cita(n: number, fuente: "grupo:vecinos" | "página:noticias", extra: Partial<CitaRedes> = {}): CitaRedes {
  const cvegeo = n % 2 === 0 ? "32010" : "32056"
  const tema = n % 3 === 0 ? "seguridad" : "agua"
  return {
    id: `s-${n}`,
    texto: `Cita número ${n}`,
    fuente,
    fuente_nombre: fuente === "grupo:vecinos" ? "Vecinos de Fresnillo" : "Noticias Zac",
    fuente_clase: fuente === "grupo:vecinos" ? "grupo" : "página",
    clase: "queja",
    tono: null,
    sobre: null,
    asunto: `asunto ${n}`,
    tema,
    tema_nombre: TEMAS[tema],
    cvegeo,
    municipio: MUNICIPIOS[cvegeo],
    fecha: `2026-11-${String(28 - n).padStart(2, "0")}`,
    ...extra,
  }
}

// 23 citas: 15 del grupo y 8 de la página; la 1 es una percepción y la 2 es larga.
const CITAS: CitaRedes[] = Array.from({ length: 23 }, (_, i) => {
  const n = i + 1
  const fuente = n <= 15 ? "grupo:vecinos" : "página:noticias"
  if (n === 1) return cita(n, fuente, { id: "p-1", clase: "percepcion", tono: "desfavorable", sobre: "Gobierno del estado" })
  if (n === 2) return cita(n, fuente, { texto: LARGA, clase: "peticion" })
  return cita(n, fuente)
})

const FUENTES: FuenteRedes[] = [
  {
    clave: "grupo:vecinos",
    clase: "grupo",
    nombre: "Vecinos de Fresnillo",
    tamano: 13000,
    unidad: "miembros",
    municipios: [{ cvegeo: "32010", municipio: "Fresnillo" }],
    publicaciones: 12,
    senales: 14,
    percepciones: 1,
    citas: 15,
  },
  {
    clave: "página:noticias",
    clase: "página",
    nombre: "Noticias Zac",
    tamano: null,
    unidad: null,
    municipios: [
      { cvegeo: "32010", municipio: "Fresnillo" },
      { cvegeo: "32056", municipio: "Zacatecas" },
    ],
    publicaciones: 6,
    senales: 8,
    percepciones: 0,
    citas: 8,
  },
]

let pedidas: URL[] = []
let falla = false

/** Como el servidor: «AAAA-MM-DD:s-12», la última cita de la página. */
const cursor = (c: CitaRedes) => `${c.fecha}:${c.id}`

function responder(url: URL): LoQueSeComenta {
  const q = url.searchParams
  const fuente = q.get("fuente")
  const municipio = q.get("municipio")
  const tema = q.get("tema")
  const despues = q.get("despues_de")
  const limite = Number(q.get("limite") ?? 20)
  const filtradas = CITAS.filter((c) => (!municipio || c.cvegeo === municipio) && (!tema || c.tema === tema))
  const elegidas = filtradas.filter((c) => !fuente || c.fuente === fuente)
  const fuentes = FUENTES.filter((f) => filtradas.some((c) => c.fuente === f.clave))
  const desde = despues ? elegidas.findIndex((c) => cursor(c) === despues) + 1 : 0
  const pagina = elegidas.slice(desde, desde + limite)
  return {
    nota: NOTA,
    meses: Number(q.get("meses")),
    desde: "2025-12-03",
    hasta: "2026-12-03",
    fuentes,
    citas: pagina,
    total: elegidas.length,
    siguiente: desde + limite < elegidas.length ? cursor(pagina[pagina.length - 1]!) : null,
    municipios: Object.entries(MUNICIPIOS).map(([clave, nombre]) => ({ clave, nombre })),
    temas: Object.entries(TEMAS).map(([clave, nombre]) => ({ clave, nombre })),
  }
}

beforeEach(() => {
  pedidas = []
  falla = false
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidas.push(url)
      if (falla || url.pathname !== "/api/demanda/redes") return new Response("{}", { status: 500 })
      return Response.json(responder(url))
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const ultima = () => pedidas[pedidas.length - 1]!.searchParams

describe("lo que se comenta (funciones puras)", () => {
  it("recorta en un espacio con «…» y deja entera la cita corta", () => {
    expect(recortar("corta")).toEqual({ texto: "corta", recortado: false })
    const r = recortar(LARGA, 100)
    expect(r.recortado).toBe(true)
    expect(r.texto.endsWith("…")).toBe(true)
    expect(r.texto.length).toBeLessThanOrEqual(101)
    expect(r.texto).not.toMatch(/\s…$/)
  })

  it("miembros o seguidores solo si el título los trae; grupo o página", () => {
    expect(textoTamano({ tamano: 13000, unidad: "miembros" })).toBe("13,000 miembros")
    expect(textoTamano({ tamano: 380000, unidad: "seguidores" })).toBe("380,000 seguidores")
    expect(textoTamano({ tamano: null, unidad: null })).toBeNull()
    expect([textoClaseFuente("grupo"), textoClaseFuente("página"), textoClaseFuente(null)]).toEqual([
      "Grupo",
      "Página",
      "Sin identificar",
    ])
    expect(textoFuenteCita({ fuente_nombre: "Vecinos", fuente_clase: "grupo" })).toBe("Facebook, grupo «Vecinos»")
    expect(textoFuenteCita({ fuente_nombre: "Noticias", fuente_clase: "página" })).toBe("Facebook, página «Noticias»")
    expect(textoFuenteCita({ fuente_nombre: "Facebook", fuente_clase: null })).toBe("Facebook")
  })

  it("la clase de la cita en palabras: demanda o percepción con su tono", () => {
    expect(textoClaseCita({ clase: "queja", tono: null })).toBe("Queja")
    expect(textoClaseCita({ clase: "peticion", tono: null })).toBe("Petición")
    expect(textoClaseCita({ clase: "problema_reportado", tono: null })).toBe("Problema reportado")
    expect(textoClaseCita({ clase: "percepcion", tono: "desfavorable" })).toBe("Percepción desfavorable")
    expect(textoClaseCita({ clase: "percepcion", tono: "mixto" })).toBe("Percepción mixta")
  })
})

describe("«Lo que se comenta» (UI-14)", () => {
  it("abre con «Todas las fuentes», la nota y las 10 citas más recientes con su fuente", async () => {
    render(<CitasRedes api={crearCliente()} meses={12} />)
    const bloque = await screen.findByRole("region", { name: "Lo que se comenta" })
    expect(within(bloque).getByRole("note")).toHaveTextContent(NOTA)
    const lista = await within(bloque).findByRole("list")
    expect(within(lista).getAllByRole("listitem")).toHaveLength(10)
    expect(ultima().get("meses")).toBe("12")
    expect(ultima().get("limite")).toBe("10")
    expect(ultima().has("fuente")).toBe(false)
    expect(ultima().has("quien")).toBe(false)

    const fuentes = within(bloque).getByRole("group", { name: "Fuente de redes" })
    expect(within(fuentes).getByRole("button", { name: /Todas las fuentes/ })).toHaveAttribute("aria-pressed", "true")
    const vecinos = within(fuentes).getByRole("button", { name: /Vecinos de Fresnillo/ })
    expect(vecinos).toHaveAttribute("aria-pressed", "false")
    expect(vecinos).toHaveTextContent("Grupo, 13,000 miembros")
    expect(vecinos).toHaveTextContent("12 publicaciones, 15 citas")
    const pagina = within(fuentes).getByRole("button", { name: /Noticias Zac/ })
    expect(pagina).toHaveTextContent("Página")
    expect(pagina).not.toHaveTextContent(/seguidores|miembros/)
    expect(pagina).toHaveTextContent("Fresnillo, Zacatecas")

    const primera = within(lista).getAllByRole("article")[0]!
    expect(primera).toHaveTextContent("Percepción desfavorable")
    expect(primera).toHaveTextContent("sobre Gobierno del estado")
    expect(primera).toHaveTextContent("Facebook, grupo «Vecinos de Fresnillo»")
    expect(primera).toHaveTextContent("Zacatecas")
    expect(primera).toHaveTextContent("Agua y presas")
    expect(primera).not.toHaveTextContent(/https?:|@/)
  })

  it("respeta el periodo y «quién lo dice» de la pantalla", async () => {
    render(<CitasRedes api={crearCliente()} meses={3} quien="gente" />)
    await screen.findByRole("group", { name: "Fuente de redes" })
    expect(ultima().get("meses")).toBe("3")
    expect(ultima().get("quien")).toBe("gente")
  })

  it("al elegir una fuente muestra solo sus citas y pagina con «Ver más»", async () => {
    render(<CitasRedes api={crearCliente()} meses={12} />)
    const fuentes = await screen.findByRole("group", { name: "Fuente de redes" })
    await userEvent.click(within(fuentes).getByRole("button", { name: /Noticias Zac/ }))
    await waitFor(() => expect(ultima().get("fuente")).toBe("página:noticias"))
    expect(await screen.findByRole("heading", { name: "Lo que se comenta en Noticias Zac" })).toBeInTheDocument()
    expect(within(fuentes).getByRole("button", { name: /Noticias Zac/ })).toHaveAttribute("aria-pressed", "true")
    const lista = screen.getByRole("list")
    await waitFor(() => expect(within(lista).getAllByRole("listitem")).toHaveLength(8))
    expect(lista).not.toHaveTextContent("Vecinos de Fresnillo")
    expect(screen.queryByRole("button", { name: /Ver más citas/ })).not.toBeInTheDocument()

    await userEvent.click(within(fuentes).getByRole("button", { name: /Vecinos de Fresnillo/ }))
    await waitFor(() => expect(within(screen.getByRole("list")).getAllByRole("listitem")).toHaveLength(10))
    await userEvent.click(screen.getByRole("button", { name: "Ver más citas (quedan 5)" }))
    await waitFor(() => expect(within(screen.getByRole("list")).getAllByRole("listitem")).toHaveLength(15))
    expect(ultima().get("despues_de")).toBe("2026-11-18:s-10") // la décima cita del grupo
    expect(screen.queryByRole("button", { name: /Ver más citas/ })).not.toBeInTheDocument()
  })

  it("los filtros de municipio y tema vuelven a leer", async () => {
    render(<CitasRedes api={crearCliente()} meses={12} />)
    await screen.findByRole("group", { name: "Fuente de redes" })
    await userEvent.selectOptions(screen.getByLabelText("Municipio"), "32010")
    await waitFor(() => expect(ultima().get("municipio")).toBe("32010"))
    await userEvent.selectOptions(screen.getByLabelText("Tema"), "seguridad")
    await waitFor(() => expect(ultima().get("tema")).toBe("seguridad"))
    const lista = await screen.findByRole("list")
    await waitFor(() => expect(within(lista).getAllByRole("listitem")).toHaveLength(3)) // 6, 12 y 18: pares (Fresnillo) y múltiplos de 3 (seguridad)
    for (const a of within(lista).getAllByRole("article")) {
      expect(a).toHaveTextContent("Fresnillo")
      expect(a).toHaveTextContent("Seguridad")
    }
  })

  it("recorta la cita larga y la expande con el botón", async () => {
    render(<CitasRedes api={crearCliente()} meses={12} />)
    const lista = await screen.findByRole("list")
    const larga = within(lista).getAllByRole("article")[1]!
    expect(larga).toHaveTextContent("Petición")
    expect(larga).toHaveTextContent("…»")
    const boton = within(larga).getByRole("button", { name: "Ver la cita completa" })
    expect(boton).toHaveAttribute("aria-expanded", "false")
    await userEvent.click(boton)
    expect(within(larga).getByRole("button", { name: "Ver menos" })).toHaveAttribute("aria-expanded", "true")
    expect(larga).toHaveTextContent("fin.»")
  })

  it("si no se puede leer lo dice", async () => {
    falla = true
    render(<CitasRedes api={crearCliente()} meses={12} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo leer lo que se comenta en redes.")
  })
})

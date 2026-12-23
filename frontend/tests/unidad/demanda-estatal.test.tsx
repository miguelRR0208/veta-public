/**
 * UI-14 «Dolor y demanda» y la capa «Lo que se pide» (E11, sesión 5). Datos sintéticos de `tests/datos-gira.ts`;
 * lo esperado se calcula desde ellos.
 */
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import {
  CLASES_DEMANDA,
  claseDemanda,
  desgloseQuien,
  documentosPorMunicipio,
  marcasProblema,
  vocesProblema,
  nombresMunicipios,
  rutaMapaDemanda,
  temaPorOmision,
  textoDocumentos,
  textoFechas,
  textoFuentes,
  textoSenales,
  textoSentido,
} from "../../src/demanda/datos"
import { Demanda } from "../../src/demanda/Demanda"
import { filasDemanda } from "../../src/demanda/PartesCapa"
import { demandaEstatal } from "../datos-gira"

let pedidas: string[] = []
let conCampana = true

beforeEach(() => {
  pedidas = []
  conCampana = true
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidas.push(`${url.pathname}${url.search}`)
      if (url.pathname !== "/api/demanda") return new Response("{}", { status: 404 })
      return Response.json(
        demandaEstatal(
          Number(url.searchParams.get("meses")),
          conCampana,
          url.searchParams.get("quien") ?? "todos",
          url.searchParams.get("fuente") ?? "todas",
        ),
      )
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("demanda (funciones puras)", () => {
  it("clases de 0, 1, 2 y 3 o más documentos", () => {
    expect(CLASES_DEMANDA).toHaveLength(4)
    expect([0, 1, 2, 3, 17].map(claseDemanda)).toEqual([0, 1, 2, 3, 3])
  })

  it("el tema por omisión es el de más documentos; los municipios sin señales no aparecen (cuentan 0)", () => {
    const d = demandaEstatal(12, false)
    const mayor = [...d.por_tema].sort((a, b) => b.documentos - a.documentos)[0]!
    expect(temaPorOmision(d)).toBe(mayor.clave)
    expect(temaPorOmision(demandaEstatal(3, false))).toBeNull()
    const cuentas = documentosPorMunicipio(d, "agua")
    expect(cuentas.get("32010")).toEqual({ documentos: 3 })
    expect(cuentas.get("32034")).toBeUndefined()
    const filas = filasDemanda(
      [
        { clave: "32034", nombre: "Nochistlán de Mejía" },
        { clave: "32010", nombre: "Fresnillo" },
      ],
      cuentas,
    )
    expect(filas.map((f) => f.celdas)).toEqual([
      ["Fresnillo", "3"],
      ["Nochistlán de Mejía", "0"],
    ])
  })

  it("cada cifra cuenta todos los medios, sin desglose (C-19); sentido y dirección del mapa", () => {
    expect(textoDocumentos(1)).toBe("1 documento")
    expect(textoDocumentos(12)).toBe("12 documentos")
    expect(textoSentido("mas_es_mejor")).toMatch(/adverso es el más bajo/)
    expect(textoSentido("mas_es_peor")).toMatch(/adverso es el más alto/)
    expect(rutaMapaDemanda("agua")).toBe("/territorial?capa=demanda&tema=agua")
    expect(rutaMapaDemanda(null)).toBe("/territorial?capa=demanda")
  })
})

describe("demanda por asunto (funciones puras)", () => {
  it("cuenta en singular y plural", () => {
    expect([textoSenales(1), textoSenales(7), textoFuentes(1), textoFuentes(3)]).toEqual(["1 señal", "7 señales", "1 fuente", "3 fuentes"])
  })

  it("el desglose de quién lo plantea va de más a menos, en palabras", () => {
    expect(desgloseQuien({ autoridad: 2, ciudadania: 3, medio: 0 })).toBe("ciudadanía 3 · autoridades 2")
    expect(desgloseQuien({ no_se_sabe: 1 })).toBe("sin dato 1")
  })

  it("persistente y nuevo son marcas con texto", () => {
    expect(marcasProblema({ persistente: true, nuevo: false })).toEqual(["Persistente"])
    expect(marcasProblema({ persistente: true, nuevo: true })).toEqual(["Persistente", "Nuevo"])
    expect(marcasProblema({ persistente: false, nuevo: false })).toEqual([])
    expect(marcasProblema({ persistente: false, nuevo: false, sin_voz_ciudadana: true })).toEqual([
      "Sin voz ciudadana registrada",
    ])
  })

  it("R-17: las dos voces por separado, con señales y fuentes", () => {
    expect(
      vocesProblema({ voces: { gente: { senales: 2, fuentes: 1 }, autoridad_medio: { senales: 0, fuentes: 0 } } }),
    ).toEqual([
      { rotulo: "Lo dice la gente", texto: "2 señales en 1 fuente" },
      { rotulo: "Lo informa la autoridad o el medio", texto: "nada" },
    ])
    expect(vocesProblema({})).toEqual([])
  })

  it("municipios en lenguaje llano y fechas", () => {
    const m = ["Zacatecas", "Apozol", "Jerez", "Fresnillo"].map((municipio) => ({ municipio }))
    expect(nombresMunicipios(m)).toBe("Apozol, Fresnillo, Jerez y 1 más")
    expect(nombresMunicipios(m.slice(0, 2))).toBe("Apozol, Zacatecas")
    expect(textoFechas("2026-11-05", "2026-11-05")).not.toMatch(/^del /)
    expect(textoFechas("2026-08-02", "2026-11-05")).toMatch(/^del .+ al .+/)
  })
})

describe("pantalla «Dolor y demanda» (UI-14)", () => {
  it("abre en 12 meses con la franja, la nota de honestidad y los problemas por amplitud", async () => {
    render(<Demanda api={crearCliente()} campanaId={1} />)
    expect(await screen.findByText("señales de demanda")).toBeInTheDocument()
    const franja = screen.getByText("señales de demanda").closest("dl")!
    expect(within(franja).getByText("problemas distintos")).toBeInTheDocument()
    expect(within(franja).getByText("2 sin cobertura")).toBeInTheDocument()
    expect(within(franja).getByText("Últimos 12 meses")).toBeInTheDocument()
    expect(pedidas).toContain("/api/demanda?meses=12")
    const honestidad = screen.getAllByRole("note").find((n) => n.classList.contains("dem-honestidad"))!
    expect(honestidad).toHaveTextContent(
      "Son señales de lo que se publica, no una encuesta. Que un municipio no tenga señales no significa que no tenga problemas.",
    )

    const tabla = screen.getByRole("table", { name: /Los problemas que más se repiten/ })
    const filas = within(tabla).getAllByRole("row").slice(1)
    expect(filas).toHaveLength(12) // las primeras 12; el resto con «Ver más»
    expect(filas[0]).toHaveTextContent("falta de agua en las colonias")
    expect(filas[0]).toHaveTextContent("Agua y presas")
    expect(filas[0]).toHaveTextContent("2 municipios")
    expect(filas[0]).toHaveTextContent("Fresnillo, Zacatecas")
    expect(filas[0]).toHaveTextContent("3 fuentes")
    expect(filas[0]).toHaveTextContent("ciudadanía 3 · autoridades 2")
    expect(filas[0]).toHaveTextContent("Persistente")
    expect(filas[0]).toHaveTextContent("«Llevamos tres semanas sin agua en la colonia»")
    expect(filas[0]).toHaveTextContent("Medio A")
    const ganado = filas.find((f) => f.textContent?.includes("robo de ganado"))!
    expect(ganado).toHaveTextContent("Nuevo")
    expect(ganado).toHaveTextContent("Sin cita verificada")
    await userEvent.click(screen.getByRole("button", { name: /Ver más \(3\)/ }))
    expect(within(tabla).getAllByRole("row")).toHaveLength(16)
  })

  it("resume cada municipio en una oración y lista los que no tienen cobertura", async () => {
    render(<Demanda api={crearCliente()} campanaId={1} />)
    const resumen = await screen.findByRole("region", { name: "Lo más reportado en cada municipio" })
    expect(within(resumen).getByText(/^En Fresnillo lo más reportado: falta de agua en las colonias \(3 señales, 2 fuentes\)/)).toBeInTheDocument()
    await userEvent.click(within(resumen).getByText("2 municipios sin cobertura"))
    expect(within(resumen).getByText("Apozol, Nochistlán de Mejía")).toBeVisible()
    expect(within(resumen).getByText(/Sin cobertura no es «sin problemas»/)).toBeVisible()
  })

  it("los filtros de quién lo dice y de fuente vuelven a leer", async () => {
    render(<Demanda api={crearCliente()} campanaId={1} />)
    await screen.findByText("señales de demanda")
    const quien = screen.getByRole("group", { name: "Quién lo dice" })
    await userEvent.click(within(quien).getByRole("button", { name: "Organizaciones" }))
    await waitFor(() => expect(pedidas).toContain("/api/demanda?meses=12&quien=organizaciones"))
    expect(within(quien).getByRole("button", { name: "Organizaciones" })).toHaveAttribute("aria-pressed", "true")
    const tabla = await screen.findByRole("table", { name: /Los problemas que más se repiten/ })
    await waitFor(() => expect(within(tabla).getAllByRole("row")).toHaveLength(2))
    expect(tabla).toHaveTextContent("robo de ganado")

    await userEvent.click(within(screen.getByRole("group", { name: "Fuente" })).getByRole("button", { name: "Prensa" }))
    await waitFor(() => expect(pedidas).toContain("/api/demanda?meses=12&quien=organizaciones&fuente=prensa"))
    await waitFor(() => expect(screen.queryByRole("region", { name: "Lo que dice la gente en redes" })).not.toBeInTheDocument())
  })

  it("el apartado de redes va aparte, con su nota, sus grupos y la percepción por tono", async () => {
    render(<Demanda api={crearCliente()} campanaId={1} />)
    const redes = await screen.findByRole("region", { name: "Lo que dice la gente en redes" })
    expect(within(redes).getByRole("note")).toHaveTextContent(
      "Publicaciones públicas de grupos y páginas de Facebook, anonimizadas. Muestra lo que se comenta, no cuánta gente lo piensa.",
    )
    expect(within(redes).getByText(/3 publicaciones de 2 grupos/)).toBeInTheDocument()
    const problemas = within(redes).getByRole("table", { name: /Problemas más repetidos en redes/ })
    expect(problemas).toHaveTextContent("baches en la carretera")
    expect(problemas).toHaveTextContent("2 grupos")
    expect(problemas).toHaveTextContent("Facebook, grupo «Vecinos de Fresnillo»")
    expect(within(redes).getByRole("heading", { name: "Municipios con más conversación" })).toBeInTheDocument()
    const percepcion = within(redes).getByRole("table", { name: /por tono/ })
    const fila = within(percepcion).getByRole("row", { name: /Gobierno del estado/ })
    expect(fila).toHaveTextContent("2") // en contra
    expect(fila).toHaveTextContent("hartazgo con la policía")
    expect(within(percepcion).getByRole("columnheader", { name: "En contra" })).toBeInTheDocument()
  })

  it("con campaña conserva el cruce con indicadores y «Ver en el mapa»", async () => {
    const navegar = vi.fn()
    render(<Demanda api={crearCliente()} campanaId={1} navegar={navegar} />)
    const cruce = await screen.findByRole("region", { name: "Cruce con indicadores" })
    expect(within(cruce).getByRole("heading", { name: "Dónde coincide lo que se pide con un indicador adverso" })).toBeInTheDocument()
    expect(within(cruce).getByText(/no una causa/)).toBeInTheDocument()
    const fichas = within(cruce).getByRole("list", { name: /Municipios donde coinciden/ })
    expect(fichas).toHaveTextContent("Fresnillo")
    expect(fichas).toHaveTextContent("Indicador: 61.2")
    await userEvent.click(within(cruce).getByText(/Ver todos los municipios \(2\)/))
    expect(within(cruce).getByRole("row", { name: /Fresnillo/ })).toHaveTextContent("Sí")
    await userEvent.click(screen.getByRole("link", { name: "Ver en el mapa" }))
    expect(navegar).toHaveBeenCalledWith("/territorial?capa=demanda&tema=agua")
  })

  it("cambiar el periodo vuelve a leer y dice cuando no hay señales, sin decir que no hay problemas", async () => {
    render(<Demanda api={crearCliente()} campanaId={1} />)
    await screen.findByText("señales de demanda")
    await userEvent.click(screen.getByRole("button", { name: "3 meses" }))
    expect(await screen.findByText(/En los últimos 3 meses no hay señales de demanda con estos filtros/)).toBeInTheDocument()
    expect(screen.queryByText("señales de demanda")).not.toBeInTheDocument()
    expect(pedidas).toContain("/api/demanda?meses=3")
  })

  it("sin campaña no hay cruce y lo dice", async () => {
    conCampana = false
    render(<Demanda api={crearCliente()} campanaId={null} />)
    await screen.findByText("señales de demanda")
    expect(screen.queryByRole("region", { name: "Cruce con indicadores" })).not.toBeInTheDocument()
    expect(screen.getByText(/El cruce con indicadores es de la campaña/)).toBeInTheDocument()
    // Solo la demanda (las citas de redes, `/api/demanda/redes`, son otra lectura).
    const demanda = () => pedidas.filter((p) => p.startsWith("/api/demanda?"))
    await waitFor(() => expect(demanda()).toEqual(["/api/demanda?meses=12"]))
  })
})

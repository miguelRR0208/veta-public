import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { forwardRef, useImperativeHandle } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  columnasMatriz,
  coloresElectorales,
  etiquetasLeyenda,
  formatearMargen,
  formatearPorcentaje,
  nombreColumna,
  ordenarPor,
} from "../../src/electoral/formato"
import { ELECCIONES, responderElectoral } from "../datos-electorales"

// --- Doble del mapa: sin WebGL en jsdom. Guarda las últimas props y simula clics en las zonas.
const mapa = vi.hoisted(() => ({
  props: null as null | Record<string, unknown>,
  control: { restaurarVista: vi.fn(), alNorte: vi.fn(), enfocar: vi.fn() },
}))
vi.mock("../../src/territorial/MapaTerritorial", () => ({
  MapaTerritorial: forwardRef(function Doble(props: Record<string, unknown>, ref) {
    mapa.props = props
    useImperativeHandle(ref, () => mapa.control)
    const datos = props.municipios as { features: { properties: { cvegeo: string; nombre: string } }[] } | null
    return (
      <div data-testid="mapa">
        {props.estadoActivo === false && (
          <button onClick={() => (props.onSeleccionarEstado as () => void)()}>estado</button>
        )}
        {datos?.features.map((f) => (
          <button
            key={f.properties.cvegeo}
            onClick={() => (props.onSeleccionar as (c: string, p: { x: number; y: number }) => void)(f.properties.cvegeo, { x: 10, y: 20 })}
          >
            zona {f.properties.nombre}
          </button>
        ))}
      </div>
    )
  }),
}))

// Sin canvas en jsdom: la gráfica pequeña (C-11) deja ver qué datos recibió.
vi.mock("../../src/electoral/GraficaMini", () => ({
  default: ({ datos }: { datos: { titulo: string; categorias: string[]; series: { nombre: string }[] } }) => (
    <p data-testid="mini">
      {datos.titulo} | {datos.categorias.join(", ")} | {datos.series.map((x) => x.nombre).join(", ")}
    </p>
  ),
}))

import { VistaTerritorial } from "../../src/territorial/VistaTerritorial"

// Desde el 5 nov la pantalla electoral es la capa «Resultados» del mapa único. Desde el 12 nov (C-02) el mapa
// abre sin nada seleccionado: primero se toca el estado.
const abrirResultados = async () => {
  render(<VistaTerritorial campanaId={1} campanaNombre="Campaña A" capaInicial="resultados" navegar={vi.fn()} />)
  await userEvent.click(await screen.findByRole("button", { name: "estado" }))
}

let pedidos: string[] = []

beforeEach(() => {
  pedidos = []
  mapa.props = null
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidos.push(url.pathname + url.search)
      const respuesta = responderElectoral(url)
      return respuesta === null ? new Response("", { status: 404 }) : Response.json(respuesta)
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("formato electoral", () => {
  it("rampa gris → verde de un solo tono", () => {
    expect(coloresElectorales(2)).toEqual(["#E2E8F0", "#005A36"])
    expect(coloresElectorales(0)).toEqual([])
  })
  it("porcentajes, márgenes y leyenda", () => {
    expect(formatearPorcentaje("0.5")).toBe("50.0 %")
    expect(formatearPorcentaje(null)).toBe("No compitió")
    expect(formatearMargen("0.125")).toBe("12.5 puntos")
    expect(etiquetasLeyenda({ minimo: "0.1", cortes: ["0.2", "0.4"] })).toEqual(["10.0 % a 20.0 %", "más de 20.0 % a 40.0 %"])
  })
  it("nombres de columnas", () => {
    expect(nombreColumna("pan", ELECCIONES[0] ?? null)).toBe("PAN")
    expect(nombreColumna("CAND_IND_2", null)).toBe("Candidatura independiente 2")
    expect(nombreColumna("NUM_VOTOS_NULOS", null)).toBe("Votos nulos")
    expect(nombreColumna("NOREG", null)).toBe("Candidaturas no registradas")
  })
  it("la matriz ordena por la elección más reciente y deja fuera nulos", () => {
    const columnas = columnasMatriz([
      { porcentajes: { pan: "0.6", pri: "0.3", NULOS: "0.1" } },
      { porcentajes: { pri: "0.5", pan: "0.4", NULOS: "0.1" } },
    ] as never)
    expect(columnas).toEqual(["pri", "pan"])
  })
  it("ordena con los vacíos al final", () => {
    const filas = ordenarPor([{ v: "0.2" }, { v: null }, { v: "0.5" }], (f) => f.v, true)
    expect(filas.map((f) => f.v)).toEqual(["0.5", "0.2", null])
  })
})

describe("capa de resultados del mapa único (UI-06)", () => {
  it("no pinta nada hasta que se selecciona el estado (C-02)", async () => {
    render(<VistaTerritorial campanaId={1} campanaNombre="Campaña A" capaInicial="resultados" navegar={vi.fn()} />)
    await screen.findByRole("button", { name: "estado" })
    expect(mapa.props?.municipios).toBeNull()
    expect(mapa.props?.relieve).toBe(false)
    expect(screen.queryByRole("region", { name: "Leyenda" })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "estado" }))
    expect(await screen.findByRole("region", { name: "Leyenda" })).toBeInTheDocument()
    expect(mapa.props?.relleno).toBe(true)
  })

  it("abre la elección más reciente con el primer lugar del estado y su leyenda", async () => {
    await abrirResultados()
    const leyenda = await screen.findByRole("region", { name: "Leyenda" })
    expect(within(leyenda).getByText("% de MORENA")).toBeInTheDocument()
    expect(within(leyenda).getByText(/IEEZ/)).toBeInTheDocument()
    expect(within(leyenda).getByText("No compitió o sin casillas")).toBeInTheDocument()
    expect(pedidos).toContain("/api/mapa/secciones?eleccion=2&partido=morena&detalle=1")
    expect(mapa.props?.coloresClases).toEqual(["#E2E8F0", "#005A36"])
    // Resumen del estado y matriz partido × elección.
    expect(await screen.findByText(/Primer lugar:/)).toBeInTheDocument()
    // Plegada por omisión (C-11): al abrirla, la gráfica de la candidatura elegida y la tabla plegada.
    expect(screen.queryByRole("table", { name: /Zacatecas: porcentaje de la votación total/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Matriz partido × elección" }))
    expect(await screen.findByTestId("mini")).toHaveTextContent(/MORENA/)
    await userEvent.click(screen.getByText("Ver la tabla de todas las elecciones"))
    const matriz = screen.getByRole("table", { name: /Zacatecas: porcentaje de la votación total/ })
    expect(within(matriz).getByRole("columnheader", { name: "Gubernatura 2021" })).toBeInTheDocument()
    expect(within(matriz).getByRole("row", { name: /MORENA 48.0 % 42.0 %/ })).toBeInTheDocument()
    expect(screen.getByText(/3 casilla\(s\) anulada\(s\)/)).toBeInTheDocument()
  })

  it("un clic en un municipio baja a sus secciones y la sección abre su ventana", async () => {
    const usuario = userEvent.setup()
    await abrirResultados()
    await usuario.click(await screen.findByRole("button", { name: "zona Fresnillo" }))
    await waitFor(() => expect(pedidos).toContain("/api/mapa/secciones?eleccion=2&partido=morena&municipio=32010&detalle=2"))
    // Migas (C-18): «Zacatecas › Fresnillo · secciones»; «Zacatecas» vuelve al estado.
    const migas = screen.getByRole("navigation", { name: "Dónde estás en el mapa" })
    expect(within(migas).getByText("Fresnillo · secciones")).toHaveAttribute("aria-current", "location")
    expect(within(migas).queryByText(/Toca un municipio/)).not.toBeInTheDocument()
    expect(mapa.props?.claveEncuadre).toBe("32010")
    await usuario.click(await screen.findByRole("button", { name: "zona Sección 101" }))
    const ventana = screen.getByRole("dialog", { name: "Sección 101" })
    expect(within(ventana).getByText("20.0 %")).toBeInTheDocument()
    expect(within(ventana).getByText(/1 casilla\(s\) anulada\(s\)/)).toBeInTheDocument()
    await waitFor(() => expect(pedidos).toContain("/api/electoral/resultado/seccion/101"))
    await usuario.click(screen.getByRole("button", { name: /Volver al estado/ }))
    await waitFor(() => expect(mapa.props?.claveEncuadre).toBe("32"))
  })

  it("cambia de elección y de partido; 2021 por sección se marca como estimado", async () => {
    const usuario = userEvent.setup()
    await abrirResultados()
    await screen.findByRole("region", { name: "Leyenda" })
    await usuario.selectOptions(screen.getByRole("combobox", { name: "Elección" }), "1")
    await usuario.selectOptions(screen.getByRole("combobox", { name: "Partido" }), "pri")
    await waitFor(() => expect(pedidos).toContain("/api/mapa/secciones?eleccion=1&partido=pri&detalle=1"))
    await usuario.click(await screen.findByRole("button", { name: "zona Fresnillo" }))
    const leyenda = await screen.findByRole("region", { name: "Leyenda" })
    expect(await within(leyenda).findByText(/Estimado/)).toBeInTheDocument()
  })

  it("los distritos se encienden y la fuerza territorial va por partido o por actor", async () => {
    const usuario = userEvent.setup()
    await abrirResultados()
    await screen.findByRole("region", { name: "Leyenda" })
    await usuario.click(screen.getByRole("button", { name: "Distritos locales" }))
    await waitFor(() => expect((mapa.props?.contornos as { features: unknown[] } | null)?.features).toHaveLength(1))

    await usuario.click(screen.getByRole("button", { name: "Fuerza territorial" }))
    expect(await screen.findByTestId("mini")).toHaveTextContent(/Donde .* saca más/)
    await usuario.click(screen.getByText("Ver la tabla de los 58 municipios"))
    const tabla = await screen.findByRole("table", { name: /por municipio en cada elección/ })
    expect(within(tabla).getAllByRole("row")).toHaveLength(3)
    expect(within(tabla).getByRole("row", { name: /Zacatecas 20.0 % No compitió 20.0 %/ })).toBeInTheDocument()
    await usuario.click(within(tabla).getByRole("button", { name: "Promedio" }))
    expect(within(tabla).getAllByRole("row")[1]).toHaveTextContent("Zacatecas")

    await usuario.click(screen.getByRole("radio", { name: "Actor" }))
    await usuario.selectOptions(screen.getByRole("combobox", { name: "Actor" }), "actor_a")
    expect(await screen.findByText(/Fresnillo: 40.0 %/)).toBeInTheDocument()
  })
})

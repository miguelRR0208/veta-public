import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { Comparador } from "../../src/territorial/Comparador"

const INDICADORES = [
  {
    clave: "economico",
    nombre: "Económico y financiero",
    es_contexto: false,
    temas: [
      {
        clave: "ingreso",
        nombre: "Ingreso",
        indicadores: [
          { clave: "I-010.PIB", nombre: "Producto interno bruto", definicion: "PIB municipal", unidad: "pesos", denominador: null, sentido: "mas_es_mejor", con_datos: true, en_mapa: true, por_defecto: false },
        ],
      },
    ],
  },
]

const COMPARACION = {
  territorios: [
    { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio" },
    { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad" },
  ],
  filas: [
    {
      indicador: "I-010.PIB",
      nombre: "Producto interno bruto",
      unidad: "pesos",
      periodo: "2023",
      es_estatal: false,
      fuente: "INEGI, PIBE 2023",
      motivo: null,
      valores: [
        { territorio: "32010", valor: "1234567", presentacion: "municipal", motivo: null, fecha_corte: "2024-06-30", fuente: "INEGI, PIBE 2023" },
        { territorio: "32", valor: null, presentacion: "sin_dato", motivo: "Sin dato municipal", fecha_corte: null, fuente: null },
      ],
    },
  ],
}

// Segundo ámbito, para probar el selector de ámbito y los grupos desplegables.
const CONECTIVIDAD = {
  clave: "conectividad",
  nombre: "Conectividad",
  es_contexto: false,
  temas: [
    {
      clave: "internet",
      nombre: "Internet",
      indicadores: [
        { clave: "I-090.INTER", nombre: "Viviendas con internet", definicion: "", unidad: "porcentaje", denominador: null, sentido: "mas_es_mejor", con_datos: true, en_mapa: true, por_defecto: false },
      ],
    },
  ],
}
const FILA_INTERNET = {
  indicador: "I-090.INTER",
  nombre: "Viviendas con internet",
  unidad: "porcentaje",
  periodo: "2025",
  es_estatal: false,
  fuente: "INEGI",
  motivo: null,
  valores: [
    { territorio: "32010", valor: "75.7", presentacion: "municipal", motivo: null, fecha_corte: "2025-10-15", fuente: "INEGI" },
    { territorio: "32", valor: "70.2", presentacion: "estatal", motivo: null, fecha_corte: "2025-10-15", fuente: "INEGI" },
  ],
}

function apiFalsa(dosAmbitos = false) {
  return {
    GET: vi.fn(async (ruta: string) => {
      if (ruta === "/api/indicadores") return { data: dosAmbitos ? [...INDICADORES, CONECTIVIDAD] : INDICADORES }
      if (ruta === "/api/comparar" && dosAmbitos) return { data: { ...COMPARACION, filas: [...COMPARACION.filas, FILA_INTERNET] } }
      if (ruta === "/api/territorios") {
        return {
          data: [
            { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio", padre: "32" },
            { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad", padre: null },
          ],
        }
      }
      if (ruta === "/api/comparar") return { data: COMPARACION }
      return { data: null }
    }),
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
  } as any
}

describe("Comparador UI-05 (matriz de indicadores por territorios)", () => {
  it("con 2 territorios muestra una tarjeta por territorio con sus cifras y su fuente", async () => {
    const usuario = userEvent.setup()
    const api = apiFalsa()
    render(<Comparador api={api} />)

    await waitFor(() => expect(screen.getByLabelText(/buscar un territorio/i)).toBeEnabled())
    await usuario.type(screen.getByLabelText(/buscar un territorio/i), "Fres")
    await waitFor(() => expect(screen.getByRole("button", { name: /Fresnillo/ })).toBeInTheDocument())
    await usuario.click(screen.getByRole("button", { name: /Fresnillo/ }))
    await usuario.click(screen.getByRole("button", { name: /Zacatecas/ }))

    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument())
    const tabla = screen.getByRole("table")
    expect(within(tabla).getByRole("columnheader", { name: /A: Fresnillo/ })).toBeInTheDocument()
    expect(within(tabla).getByRole("columnheader", { name: /B: Zacatecas/ })).toBeInTheDocument()
    expect(within(tabla).getByRole("rowheader", { name: /Producto interno bruto/ })).toHaveTextContent("Periodo 2023")
    expect(within(tabla).getByRole("rowheader", { name: /Producto interno bruto/ })).toHaveTextContent("Fuente: INEGI, PIBE 2023")
    expect(within(tabla).getByText("Económico y financiero")).toBeInTheDocument()
    expect(within(tabla).getByText("$1,234,567.00")).toBeInTheDocument()
    expect(within(tabla).getByText("Dato municipal")).toBeInTheDocument()
    expect(within(tabla).getByText("Sin dato municipal")).toBeInTheDocument()
    expect(screen.getByRole("region", { name: /Matriz de comparación/ })).toHaveAttribute("tabindex", "0")
  })

  it("los ámbitos se despliegan uno a uno (de entrada solo el primero) y se pueden filtrar", async () => {
    const usuario = userEvent.setup()
    render(<Comparador api={apiFalsa(true)} />)
    await waitFor(() => expect(screen.getByLabelText(/buscar un territorio/i)).toBeEnabled())
    await usuario.type(screen.getByLabelText(/buscar un territorio/i), "Fres")
    await waitFor(() => expect(screen.getByRole("button", { name: /Fresnillo/ })).toBeInTheDocument())
    await usuario.click(screen.getByRole("button", { name: /Fresnillo/ }))
    await usuario.click(screen.getByRole("button", { name: /Zacatecas/ }))
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument())
    const tabla = screen.getByRole("table")

    // De entrada, el primer ámbito abierto y el segundo plegado.
    const economico = within(tabla).getByRole("button", { name: /Económico y financiero/ })
    const conectividad = within(tabla).getByRole("button", { name: /Conectividad/ })
    expect(economico).toHaveAttribute("aria-expanded", "true")
    expect(conectividad).toHaveAttribute("aria-expanded", "false")
    expect(conectividad).toHaveTextContent("1 indicador")
    expect(within(tabla).queryByRole("rowheader", { name: /Viviendas con internet/ })).not.toBeInTheDocument()
    await usuario.click(conectividad)
    expect(within(tabla).getByRole("rowheader", { name: /Viviendas con internet/ })).toBeInTheDocument()

    // Plegar todos y desplegar todos.
    await usuario.click(screen.getByRole("button", { name: "Plegar todos" }))
    expect(within(tabla).queryAllByRole("rowheader")).toHaveLength(0)
    await usuario.click(screen.getByRole("button", { name: "Desplegar todos" }))
    expect(within(tabla).getAllByRole("rowheader")).toHaveLength(2)

    // Elegir un ámbito deja solo ese, abierto.
    const ambitos = screen.getByRole("group", { name: "Ámbito" })
    await usuario.click(within(ambitos).getByRole("button", { name: /Conectividad/ }))
    expect(within(tabla).queryByRole("button", { name: /Económico y financiero/ })).not.toBeInTheDocument()
    expect(within(tabla).getByRole("rowheader", { name: /Viviendas con internet/ })).toBeInTheDocument()
    await usuario.click(within(ambitos).getByRole("button", { name: /Todos/ }))
    expect(within(tabla).getByRole("button", { name: /Económico y financiero/ })).toBeInTheDocument()
  })

  it("el selector de indicadores muestra el conteo, filtra por texto y permite quitar todos", async () => {
    const usuario = userEvent.setup()
    render(<Comparador api={apiFalsa()} />)
    await waitFor(() => expect(screen.getByRole("button", { name: /Indicadores/ })).toHaveTextContent("1 de 1"))
    await usuario.click(screen.getByRole("button", { name: /Indicadores/ }))
    await usuario.type(screen.getByRole("searchbox", { name: /buscar un indicador/i }), "zzz")
    expect(screen.getByText(/ningún indicador coincide/i)).toBeInTheDocument()
    await usuario.clear(screen.getByRole("searchbox", { name: /buscar un indicador/i }))
    await usuario.click(screen.getByRole("button", { name: /Ninguno de Económico/ }))
    expect(screen.getByRole("button", { name: /Indicadores/ })).toHaveTextContent("0 de 1")
    await usuario.click(screen.getByRole("button", { name: /Todos los de Económico/ }))
    expect(screen.getByRole("button", { name: /Indicadores/ })).toHaveTextContent("1 de 1")
  })

  it("sin territorios muestra el estado vacío que explica para qué sirve", async () => {
    render(<Comparador api={apiFalsa()} />)
    expect(screen.getByText(/pon 2 a 4 municipios lado a lado/i)).toBeInTheDocument()
  })

  it("con menos de 2 territorios no compara y lo dice", async () => {
    render(<Comparador api={apiFalsa()} />)
    await waitFor(() => expect(screen.getByLabelText(/buscar un territorio/i)).toBeEnabled())
    expect(screen.getByText(/elige al menos 2 territorios/i)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /exportar a csv/i })).toBeDisabled()
  })

  it("exporta a CSV lo que se muestra", async () => {
    const usuario = userEvent.setup()
    const crearUrl = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:csv")
    const clic = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
    const api = apiFalsa()
    render(<Comparador api={api} />)

    await waitFor(() => expect(screen.getByLabelText(/buscar un territorio/i)).toBeEnabled())
    await usuario.type(screen.getByLabelText(/buscar un territorio/i), "Fres")
    await waitFor(() => expect(screen.getByRole("button", { name: /Fresnillo/ })).toBeInTheDocument())
    await usuario.click(screen.getByRole("button", { name: /Fresnillo/ }))
    await usuario.click(screen.getByRole("button", { name: /Zacatecas/ }))
    await waitFor(() => expect(screen.getByRole("button", { name: /exportar a csv/i })).toBeEnabled())
    await usuario.click(screen.getByRole("button", { name: /exportar a csv/i }))
    expect(crearUrl).toHaveBeenCalledTimes(1)
    const blob = crearUrl.mock.calls[0]?.[0] as Blob
    expect(blob.type).toBe("text/csv;charset=utf-8")
    await expect(blob.text()).resolves.toContain("Producto interno bruto;I-010.PIB;2023;Fresnillo;Municipio;1234567;Dato municipal")
    expect(clic).toHaveBeenCalled()
    crearUrl.mockRestore()
    clic.mockRestore()
  })
})

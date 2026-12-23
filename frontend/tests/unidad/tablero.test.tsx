import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import {
  type AmbitoPanel,
  filtrarPanel,
  mismaSeleccion,
  panelDeMenu,
  TOPE_GRAFICAS,
  unoPorTema,
} from "../../src/tablero/datos"
import { escalaCompartida, trazoMini } from "../../src/tablero/opciones"
import { Panel } from "../../src/tablero/Panel"
import { Tablero } from "../../src/tablero/Tablero"

// ECharts no dibuja en jsdom: el doble deja ver qué gráfica se pidió.
vi.mock("../../src/tablero/Grafica", () => ({
  default: ({ descripcion }: { descripcion: string }) => <p data-testid="grafica">{descripcion}</p>,
}))

const AMBITOS: AmbitoPanel[] = [
  {
    clave: "agua",
    nombre: "Agua y medio ambiente",
    temas: [
      { clave: "servicio", nombre: "Servicio de agua", indicadores: [{ clave: "I-1", nombre: "Viviendas con agua entubada", unidad: "porcentaje" }, { clave: "I-2", nombre: "Viviendas con drenaje", unidad: "porcentaje" }] },
      { clave: "sequia", nombre: "Sequía", indicadores: [{ clave: "I-3", nombre: "Semanas con sequía", unidad: "conteo" }] },
    ],
  },
]

describe("datos del tablero", () => {
  it("1 por tema elige el primero de cada tema", () => {
    expect(unoPorTema(AMBITOS)).toEqual(["I-1", "I-3"])
  })

  it("el buscador encuentra sin acentos en el indicador, el tema o el ámbito", () => {
    expect(unoPorTema(filtrarPanel(AMBITOS, "sequia"))).toEqual(["I-3"])
    expect(filtrarPanel(AMBITOS, "drenaje")[0]?.temas[0]?.indicadores.map((i) => i.clave)).toEqual(["I-2"])
    expect(filtrarPanel(AMBITOS, "nada parecido")).toEqual([])
  })

  it("la misma selección no depende del orden", () => {
    expect(mismaSeleccion(["a", "b"], ["b", "a"])).toBe(true)
    expect(mismaSeleccion(null, ["a"])).toBe(false)
    expect(mismaSeleccion(["a"], ["a", "b"])).toBe(false)
  })

  it("del catálogo solo entran los indicadores con datos y, si se sabe, con cifra municipal", () => {
    const menu = [
      {
        clave: "agua",
        nombre: "Agua",
        es_contexto: false,
        temas: [
          {
            clave: "t",
            nombre: "T",
            indicadores: [
              { clave: "I-1", nombre: "Con datos", definicion: "", unidad: "porcentaje", denominador: null, sentido: "neutro", con_datos: true, en_mapa: true, por_defecto: false },
              { clave: "I-2", nombre: "Sin datos", definicion: "", unidad: "porcentaje", denominador: null, sentido: "neutro", con_datos: false, en_mapa: true, por_defecto: false },
            ],
          },
        ],
      },
    ]
    expect(unoPorTema(panelDeMenu(menu))).toEqual(["I-1"])
    expect(panelDeMenu(menu, new Set(["I-2"]))).toEqual([])
  })
})

describe("mosaico del tablero (SVG, escala compartida)", () => {
  it("la escala compartida abarca todas las series con margen", () => {
    const { minimo, maximo } = escalaCompartida([[1, 2], [10, null]])
    expect(minimo).toBeLessThan(1)
    expect(maximo).toBeGreaterThan(10)
  })

  it("un hueco corta la línea en dos tramos", () => {
    const trazo = trazoMini([1, null, 3, 4], 0, 5)
    expect(trazo.match(/M/g)).toHaveLength(2)
    expect(trazoMini([], 0, 1)).toBe("")
  })
})

describe("panel de indicadores", () => {
  it("cuenta lo elegido, avisa el tope y no deja dibujar de más", async () => {
    const usuario = userEvent.setup()
    const muchos: AmbitoPanel[] = [
      {
        clave: "agua",
        nombre: "Agua",
        temas: [{ clave: "t", nombre: "T", indicadores: Array.from({ length: 14 }, (_, i) => ({ clave: `I-${i}`, nombre: `Indicador ${i}`, unidad: "porcentaje" })) }],
      },
    ]
    const ver = vi.fn()
    render(
      <Panel
        tipo="varios"
        titulo="Agua"
        subtitulo=""
        ambitos={muchos}
        soloTemas
        seleccion={muchos[0]!.temas[0]!.indicadores.map((i) => i.clave)}
        cambiar={() => {}}
        dibujados={null}
        ver={ver}
        abierto={false}
        cerrar={() => {}}
      />,
    )
    expect(screen.getByRole("status")).toHaveTextContent(`Máximo ${TOPE_GRAFICAS} a la vez; quita 2.`)
    expect(screen.getByRole("button", { name: "Ver gráficas (14)" })).toBeDisabled()
    await usuario.click(screen.getByRole("button", { name: /T/, expanded: true }))
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument()
  })

  it("el ámbito con lo elegido empieza abierto, pero se puede cerrar: todos pueden quedar plegados", async () => {
    const usuario = userEvent.setup()
    const dos: AmbitoPanel[] = [...AMBITOS, { clave: "campo", nombre: "Campo", temas: [{ clave: "t", nombre: "T", indicadores: [{ clave: "I-9", nombre: "Superficie sembrada", unidad: "hectareas" }] }] }]
    render(<Panel tipo="uno" titulo="Indicador" subtitulo="" ambitos={dos} seleccion="I-2" cambiar={() => {}} abierto={false} cerrar={() => {}} />)
    const agua = screen.getByRole("button", { name: /Agua y medio ambiente/ })
    const campo = screen.getByRole("button", { name: /Campo/ })
    expect(agua).toHaveAttribute("aria-expanded", "true")
    await usuario.click(agua)
    expect(agua).toHaveAttribute("aria-expanded", "false")
    expect(campo).toHaveAttribute("aria-expanded", "false")
    await usuario.click(campo)
    expect(campo).toHaveAttribute("aria-expanded", "true")
    expect(agua).toHaveAttribute("aria-expanded", "false")
    await usuario.click(campo)
    expect(screen.queryByRole("radio")).not.toBeInTheDocument()
  })

  it("los ámbitos se despliegan y el buscador abre los que coinciden", async () => {
    const usuario = userEvent.setup()
    const cambiar = vi.fn()
    render(<Panel tipo="uno" titulo="Indicador" subtitulo="" ambitos={AMBITOS} seleccion={null} cambiar={cambiar} abierto={false} cerrar={() => {}} />)
    const ambito = screen.getByRole("button", { name: /Agua y medio ambiente/ })
    expect(ambito).toHaveAttribute("aria-expanded", "false")
    await usuario.type(screen.getByRole("searchbox", { name: "Buscar indicador" }), "drenaje")
    await usuario.click(screen.getByRole("radio", { name: "Viviendas con drenaje" }))
    expect(cambiar).toHaveBeenCalledWith("I-2")
  })
})

// ---------------------------------------------------------------------------------- pantalla completa

const CIFRA = (clave: string, nombre: string, valor: string) => ({
  dato_id: Number(clave.replace(/\D/g, "")) || 1,
  indicador: { clave, nombre, definicion: "", unidad: "porcentaje", denominador: null, sentido: "neutro" },
  valor,
  valor_estatal: "70.2",
  diferencia_estatal: String(Number(valor) - 70.2),
  lugar_estatal: 3,
  total_lugares: 58,
  periodo: "2025",
  periodo_anterior: null,
  valor_anterior: null,
  cambio: null,
  marcas: [],
  cv: null,
  limite_inferior: null,
  limite_superior: null,
  fuente: "INEGI",
  fecha_corte: "2025-10-15",
  metodologia_version: "EIC-2025",
  nota_metodologia: null,
  distribucion: ["40.1", "75.7", "80"],
})

const FICHA = {
  territorio: { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio", padre: "32", area_km2: "4947", cabecera: "Fresnillo", localidades: 600 },
  ambitos: [
    {
      clave: "conectividad",
      nombre: "Conectividad",
      es_contexto: false,
      sin_dato: [],
      temas: [
        { clave: "internet", nombre: "Internet", cifras: [CIFRA("I-90", "Viviendas con internet", "75.7"), CIFRA("I-91", "Viviendas con computadora", "40.1")] },
        { clave: "telefonia", nombre: "Telefonía", cifras: [CIFRA("I-92", "Viviendas con celular", "90")] },
      ],
    },
  ],
}

const MENU = [
  {
    clave: "conectividad",
    nombre: "Conectividad",
    es_contexto: false,
    temas: [
      {
        clave: "internet",
        nombre: "Internet",
        indicadores: [{ clave: "I-90", nombre: "Viviendas con internet", definicion: "", unidad: "porcentaje", denominador: null, sentido: "neutro", con_datos: true, en_mapa: true, por_defecto: false }],
      },
    ],
  },
]

const SERIE = {
  indicador: { clave: "I-90", nombre: "Viviendas con internet", unidad: "porcentaje", ambito: "conectividad", tema: "internet", tema_nombre: "Internet" },
  fuente: "INEGI",
  fecha_corte: "2025-10-15",
  serie: {
    metodologia_version: "EIC-2025",
    periodos_omitidos: 0,
    puntos: [
      { periodo: "2020", valor: "60", valor_estatal: "58" },
      { periodo: "2025", valor: "75.7", valor_estatal: "70.2" },
    ],
  },
}

const TODOS = {
  indicador: SERIE.indicador,
  periodo: "2025",
  valor_estatal: "70.2",
  fuente: "INEGI",
  fecha_corte: "2025-10-15",
  metodologia_version: "EIC-2025",
  marcas: {},
  serie_estatal: SERIE.serie,
  municipios: [
    { cvegeo: "32010", nombre: "Fresnillo", valor: "75.7", lugar_estatal: 2, total_lugares: 2, cv: null, marcas: [], serie: SERIE.serie },
    { cvegeo: "32056", nombre: "Zacatecas", valor: "80", lugar_estatal: 1, total_lugares: 2, cv: null, marcas: [], serie: SERIE.serie },
  ],
}

function apiFalsa() {
  return {
    GET: vi.fn(async (ruta: string) => {
      if (ruta === "/api/tablero/indicadores") return { data: ["I-90"] }
      if (ruta === "/api/tablero/municipios") return { data: [{ cvegeo: "32010", nombre: "Fresnillo" }, { cvegeo: "32056", nombre: "Zacatecas" }] }
      if (ruta === "/api/ficha/{cvegeo}") return { data: FICHA }
      if (ruta === "/api/indicadores") return { data: MENU }
      if (ruta === "/api/tablero/series/{cvegeo}") return { data: [SERIE] }
      if (ruta === "/api/tablero/indicador/{clave}") return { data: TODOS }
      if (ruta === "/api/comparar")
        return {
          data: {
            territorios: [
              { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio" },
              { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad" },
            ],
            filas: [
              {
                indicador: "I-90",
                nombre: "Viviendas con internet",
                unidad: "porcentaje",
                periodo: "2025",
                es_estatal: false,
                fuente: "INEGI",
                motivo: null,
                valores: [
                  { territorio: "32010", valor: "75.7", presentacion: "municipal", motivo: null, fecha_corte: "2025-10-15", fuente: "INEGI", marcas: [] },
                  { territorio: "32", valor: "70.2", presentacion: "municipal", motivo: null, fecha_corte: "2025-10-15", fuente: "INEGI", marcas: [] },
                ],
              },
            ],
          },
        }
      return { data: null }
    }),
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
  } as any
}

const pedidas = (api: ReturnType<typeof apiFalsa>) => api.GET.mock.calls.map((c: unknown[]) => c[0])

describe("Tablero (Panorama, dic 2026)", () => {
  it("un municipio: nada se dibuja ni se pide hasta pulsar «Ver gráficas»; 1 por tema por omisión", async () => {
    const usuario = userEvent.setup()
    const api = apiFalsa()
    render(<Tablero api={api} />)
    await waitFor(() => expect(screen.getByRole("region", { name: "Lo que se va a dibujar" })).toBeInTheDocument())
    const previa = screen.getByRole("region", { name: "Lo que se va a dibujar" })
    expect(within(previa).getByText("Viviendas con internet")).toBeInTheDocument()
    expect(within(previa).getByText("Viviendas con celular")).toBeInTheDocument()
    expect(within(previa).queryByText("Viviendas con computadora")).not.toBeInTheDocument()
    expect(screen.queryByTestId("grafica")).not.toBeInTheDocument()
    expect(pedidas(api)).not.toContain("/api/tablero/series/{cvegeo}")

    await usuario.click(within(previa).getByRole("button", { name: "Ver gráficas (2)" }))
    // Con serie (I-90), «Evolución» en ECharts; sin serie (I-92), solo la franja SVG y «Solo 2025».
    await waitFor(() => expect(screen.getAllByTestId("grafica")).toHaveLength(1))
    expect(pedidas(api)).toContain("/api/tablero/series/{cvegeo}")
    expect(screen.getByText("Los demás municipios")).toBeInTheDocument()
    const tarjeta = screen.getByRole("article", { name: "Viviendas con internet" })
    expect(within(tarjeta).getByText("Más alto que el estado")).toBeInTheDocument()
    expect(within(tarjeta).getByText(/3\.º de 58/)).toBeInTheDocument()
    expect(within(tarjeta).getByTestId("grafica")).toHaveTextContent(/Gráfica de líneas: Viviendas con internet en Fresnillo/)
    await usuario.click(within(tarjeta).getByRole("button", { name: "Entre los 58" }))
    expect(within(tarjeta).getByRole("img", { name: /^Fresnillo: 75\.7/ })).toBeInTheDocument()
    expect(within(tarjeta).queryByTestId("grafica")).not.toBeInTheDocument()
    const celular = screen.getByRole("article", { name: "Viviendas con celular" })
    expect(within(celular).getByText("Solo 2025")).toBeInTheDocument()
    expect(within(celular).queryByRole("button", { name: "Evolución" })).not.toBeInTheDocument()
    expect(within(celular).getByRole("img", { name: /^Fresnillo: 90/ })).toBeInTheDocument()
    await usuario.click(within(tarjeta).getByRole("button", { name: "Ver tabla" }))
    expect(within(tarjeta).getByRole("table")).toBeInTheDocument()

    // Cambiar la selección no dibuja: el botón pasa a «Actualizar gráficas».
    await usuario.click(screen.getByRole("checkbox", { name: "Viviendas con computadora" }))
    expect(screen.getByRole("button", { name: "Actualizar gráficas (3)" })).toBeEnabled()
    expect(screen.getAllByRole("article")).toHaveLength(2)
  })

  it("«Ver los 58» de una tarjeta abre «Todos los municipios» con ese indicador y el municipio resaltado", async () => {
    const usuario = userEvent.setup()
    const api = apiFalsa()
    render(<Tablero api={api} />)
    await waitFor(() => expect(screen.getByRole("region", { name: "Lo que se va a dibujar" })).toBeInTheDocument())
    await usuario.click(within(screen.getByRole("region", { name: "Lo que se va a dibujar" })).getByRole("button", { name: "Ver gráficas (2)" }))
    const tarjeta = await screen.findByRole("article", { name: "Viviendas con internet" })
    await usuario.click(within(tarjeta).getByRole("button", { name: "Ver los 58" }))
    expect(screen.getByRole("button", { name: "Todos los municipios por indicador" })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByLabelText("Municipio a resaltar")).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId("grafica")).toHaveTextContent(/Fresnillo: 75\.7 %, 2\.º de 2/))
    expect(api.GET).toHaveBeenCalledWith("/api/tablero/indicador/{clave}", expect.objectContaining({ params: expect.objectContaining({ path: { clave: "I-90" } }) }))
  })

  it("todos los municipios: barras de los 58 con el municipio a resaltar", async () => {
    const usuario = userEvent.setup()
    const api = apiFalsa()
    render(<Tablero api={api} />)
    await usuario.click(screen.getByRole("button", { name: "Todos los municipios por indicador" }))
    expect(screen.getByLabelText("Municipio a resaltar")).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId("grafica")).toHaveTextContent(/Gráfica de barras horizontales: Viviendas con internet en los 2 municipios/))
    expect(screen.getByTestId("grafica")).toHaveTextContent(/Fresnillo: 75\.7 %, 2\.º de 2/)
    await usuario.click(screen.getByRole("button", { name: "Mosaico" }))
    expect(screen.getAllByRole("button", { name: /Pulsa para resaltarlo/ })).toHaveLength(2)
    await usuario.click(screen.getByRole("button", { name: /^Zacatecas: 80/ }))
    expect(screen.getByRole("button", { name: /^Zacatecas: 80/ })).toHaveAttribute("aria-pressed", "true")
  })

  it("comparar: Fresnillo contra el estado se pide al pulsar «Ver gráficas» y dice cuál es más alto", async () => {
    const usuario = userEvent.setup()
    const api = apiFalsa()
    render(<Tablero api={api} />)
    await usuario.click(screen.getByRole("button", { name: "Comparar municipios" }))
    await waitFor(() => expect(screen.getByRole("region", { name: "Lo que se va a dibujar" })).toBeInTheDocument())
    expect(pedidas(api)).not.toContain("/api/comparar")
    await usuario.click(within(screen.getByRole("region", { name: "Lo que se va a dibujar" })).getByRole("button", { name: "Ver gráficas (1)" }))
    const tarjeta = await screen.findByRole("article", { name: "Viviendas con internet" })
    expect(within(tarjeta).getByText("Más alto que el estado")).toBeInTheDocument()
    expect(await within(tarjeta).findByTestId("grafica")).toHaveTextContent(/A, Fresnillo: 75\.7 %; Estado, Zacatecas \(estado\): 70\.2 %/)
    expect(screen.getByRole("button", { name: "Exportar CSV" })).toBeEnabled()
  })
})

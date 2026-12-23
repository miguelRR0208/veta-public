/**
 * Capas de la campaña del mapa único (E4, commit 3; decisión del 5 nov): segmentos, prioridad y escenarios,
 * con la leyenda R10, las marcas junto al dato y el nombre de la campaña. Datos sintéticos de
 * `tests/datos-electorales.ts`; los valores esperados se calculan desde ellos.
 */
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { forwardRef, useImperativeHandle } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  claseCobertura,
  clasePorCortes,
  claseSegmento,
  COBERTURAS,
  coloresPrioridad,
  cortesQuintiles,
  formatearComponente,
  formatearIndice,
  formatearPuntos,
  formatearVotos,
  marcas,
  RESULTADOS_ESCENARIO,
  SEGMENTOS,
  tramasCategorias,
} from "../../src/campana/formato"
import { ESCENARIO, PRIORIDAD, responderCampana, responderElectoral, SEGMENTOS_MUNICIPIO } from "../datos-electorales"
import { CLASES_DEMANDA } from "../../src/demanda/datos"
import { cobertura } from "../datos-gira"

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

import { VistaTerritorial } from "../../src/territorial/VistaTerritorial"

let pedidos: string[] = []
let enviados: unknown[] = []
let escenarios: unknown[] = []

beforeEach(() => {
  pedidos = []
  enviados = []
  escenarios = [ESCENARIO]
  mapa.props = null
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const peticion = entrada instanceof Request ? entrada : new Request(new URL(String(entrada), "http://localhost"))
      const url = new URL(peticion.url, "http://localhost")
      pedidos.push(`${peticion.method} ${url.pathname}${url.search}`)
      if (peticion.method === "POST" && url.pathname === "/api/escenarios") {
        const cuerpo = (await peticion.json()) as { nombre: string }
        enviados.push(cuerpo)
        if (cuerpo.nombre === "Repetido") return Response.json({ detail: "Ya hay un escenario con ese nombre" }, { status: 422 })
        const nuevo = { ...ESCENARIO, ...cuerpo, id: 9, transferencias: {}, rivales_usados: [] }
        escenarios = [...escenarios, nuevo]
        return Response.json(nuevo, { status: 201 })
      }
      const respuesta = responderCampana(url, escenarios) ?? responderElectoral(url)
      return respuesta === null ? new Response("", { status: 404 }) : Response.json(respuesta)
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

type Zona = { properties: { cvegeo: string; clase: number | null } }
const clases = () =>
  Object.fromEntries(((mapa.props?.municipios as { features: Zona[] } | null)?.features ?? []).map((f) => [f.properties.cvegeo, f.properties.clase]))

// Desde el 12 nov (C-02) el mapa abre sin nada seleccionado: primero se toca el estado.
const tocarEstado = async () => userEvent.click(await screen.findByRole("button", { name: "estado" }))
const abrir = async (campanaId: number | null = 1) => {
  render(<VistaTerritorial campanaId={campanaId} campanaNombre={campanaId ? "Campaña A" : null} capaInicial="resultados" navegar={vi.fn()} />)
  await tocarEstado()
}

describe("formato de las capas de la campaña", () => {
  it("segmentos con icono y trama en el recuperable; escenario gana / no gana", () => {
    expect(SEGMENTOS.map((s) => s.clave)).toEqual(["base", "disputa", "recuperable", "perdida"])
    expect(tramasCategorias(SEGMENTOS)).toEqual([SEGMENTOS.findIndex((s) => s.trama)])
    expect(SEGMENTOS.every((s) => s.icono !== "")).toBe(true)
    expect(claseSegmento("disputa")).toBe(1)
    expect(claseSegmento(null)).toBeNull()
    expect(RESULTADOS_ESCENARIO.map((c) => c.nombre)).toEqual(["Gana", "No gana"])
  })
  it("prioridad: rampa gris → rojo y quintiles sin cortes repetidos", () => {
    expect(coloresPrioridad(2)).toEqual(["#E2E8F0", "#C8102E"])
    const valores = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    const { minimo, cortes } = cortesQuintiles(valores)
    expect(minimo).toBe(Math.min(...valores))
    expect(cortes).toHaveLength(5)
    // Cada clase reúne a la quinta parte de los valores.
    for (let i = 0; i < 5; i++) expect(valores.filter((v) => clasePorCortes(v, cortes) === i)).toHaveLength(valores.length / 5)
    expect(cortesQuintiles([5, 5, 5]).cortes).toEqual([5])
    expect(clasePorCortes(null, cortes)).toBeNull()
  })
  it("números y marcas", () => {
    expect(formatearPuntos("-2.5")).toBe("−2.5 puntos")
    expect(formatearPuntos("8")).toBe("+8.0 puntos")
    expect(formatearVotos("1200.4")).toBe("1,200")
    expect(formatearVotos(null)).toBe("Sin lista nominal")
    expect(formatearIndice(null)).toBe("Sin índice")
    expect(formatearComponente("0.5")).toBe("0.50")
    expect(marcas({ estimado: true, incompleto: true })).toEqual(["estimado", "incompleto"])
  })
})

/** «Ver en el mapa» va en dos listas desplegables (C-20): se abre la lista de la capa si está plegada. */
async function elegirCapa(usuario: ReturnType<typeof userEvent.setup>, nombre: string) {
  await screen.findByRole("group", { name: "Ver en el mapa" })
  for (const cabeza of screen.getAllByRole("button", { name: /^(Datos públicos|De la campaña)/ })) {
    if (cabeza.getAttribute("aria-expanded") === "false") await usuario.click(cabeza)
  }
  await usuario.click(screen.getByRole("radio", { name: nombre }))
}

describe("mapa único: selector de capa", () => {
  it("las capas públicas no muestran la campaña; las de la campaña sí", async () => {
    const usuario = userEvent.setup()
    await abrir()
    expect(await screen.findByRole("radio", { name: "Resultados" })).toBeChecked()
    expect(screen.queryByText(/Campaña:/)).not.toBeInTheDocument()
    await elegirCapa(usuario, "Segmentos")
    expect(screen.getByText("Campaña A")).toBeInTheDocument()
    await elegirCapa(usuario, "Indicadores")
    expect(screen.queryByText(/Campaña:/)).not.toBeInTheDocument()
  })

  it("sin campaña activa las capas de la campaña lo dicen y no piden datos", async () => {
    const usuario = userEvent.setup()
    await abrir(null)
    await elegirCapa(usuario, "Segmentos")
    expect(screen.getByText(/elige una campaña activa/)).toBeInTheDocument()
    expect(pedidos.some((p) => p.includes("/api/electoral/segmentos"))).toBe(false)
  })
})

describe("capa de segmentos", () => {
  it("colorea por segmento, con trama, leyenda R10 y conteo; un clic baja a las secciones", async () => {
    const usuario = userEvent.setup()
    await abrir()
    await elegirCapa(usuario, "Segmentos")
    await waitFor(() => expect(pedidos).toContain("GET /api/electoral/segmentos?nivel=municipio"))
    await waitFor(() => expect(clases()["32010"]).toBe(claseSegmento(SEGMENTOS_MUNICIPIO[0]?.segmento)))
    expect(mapa.props?.coloresClases).toEqual(SEGMENTOS.map((s) => s.color))
    expect(mapa.props?.tramas).toEqual(tramasCategorias(SEGMENTOS))
    expect(clases()["32034"]).toBeNull()
    expect(screen.getAllByText(/no es pronóstico ni encuesta/).length).toBeGreaterThan(0)
    const leyenda = screen.getByRole("region", { name: "Leyenda" })
    expect(within(leyenda).getByText(/Recuperable:/)).toBeInTheDocument()
    expect(screen.getByText(/Cuántos municipios hay en cada segmento/)).toBeInTheDocument()

    await usuario.click(screen.getByRole("button", { name: "zona Fresnillo" }))
    await waitFor(() => expect(pedidos).toContain("GET /api/electoral/segmentos?nivel=seccion&municipio=32010"))
    expect(await screen.findByRole("button", { name: /Fresnillo en conjunto/ })).toBeInTheDocument()
    await usuario.click(await screen.findByRole("button", { name: "zona Sección 100" }))
    const ventana = screen.getByRole("dialog", { name: "Sección 100" })
    expect(within(ventana).getByText("Base")).toBeInTheDocument()
    expect(within(ventana).getByText("estimado")).toBeInTheDocument()
    expect(within(ventana).getByText("+8.0 puntos")).toBeInTheDocument()
  })
})

describe("capa de prioridad", () => {
  it("rampa por quintiles, aviso de cobertura y componentes en la ventana con su ficha", async () => {
    const usuario = userEvent.setup()
    await abrir()
    await elegirCapa(usuario, "Prioridad")
    await waitFor(() => expect(pedidos).toContain("GET /api/prioridad"))
    const indices = PRIORIDAD.filas.flatMap((f) => (f.indice === null ? [] : [Number(f.indice)]))
    const { cortes } = cortesQuintiles(indices)
    await waitFor(() => expect(clases()["32010"]).toBe(clasePorCortes(80.5, cortes)))
    expect(clases()["32034"]).toBeNull()
    expect(mapa.props?.coloresClases).toEqual(coloresPrioridad(cortes.length))
    expect(screen.getByText(/Base de cobertura insuficiente: 3 documento/)).toBeInTheDocument()

    await usuario.click(screen.getByRole("button", { name: "zona Nochistlán de Mejía" }))
    const ventana = screen.getByRole("dialog", { name: "Nochistlán de Mejía" })
    expect(within(ventana).getByText(/falta Peso electoral/)).toBeInTheDocument()
    await usuario.click(screen.getByRole("button", { name: "zona Fresnillo" }))
    const fresnillo = screen.getByRole("dialog", { name: "Fresnillo" })
    expect(within(fresnillo).getByText(formatearIndice("80.5"))).toBeInTheDocument()
    expect(within(fresnillo).getByText(/Oportunidad electoral \(peso 40\)/)).toBeInTheDocument()
    await usuario.click(within(fresnillo).getByRole("button", { name: /Ver ficha/ }))
    await waitFor(() => expect(pedidos).toContain("GET /api/ficha/32010"))
    expect(screen.getByRole("button", { name: /Volver a la capa/ })).toBeInTheDocument()
  })
})

describe("capa de escenarios", () => {
  it("muestra la leyenda, el marcador y gana / no gana en el mapa", async () => {
    const usuario = userEvent.setup()
    await abrir()
    await elegirCapa(usuario, "Escenarios")
    expect(screen.getByText("Escenario: no es pronóstico ni encuesta.")).toBeInTheDocument()
    await usuario.selectOptions(await screen.findByRole("combobox", { name: "Escenario guardado" }), String(ESCENARIO.id))
    await waitFor(() => expect(pedidos).toContain(`GET /api/escenarios/${ESCENARIO.id}/resultado?nivel=municipio`))
    expect(await screen.findByText(/Gana en/)).toHaveTextContent("Gana en 1 de 2 municipios")
    await waitFor(() => expect(clases()).toMatchObject({ "32010": 0, "32056": 1 }))
    expect(mapa.props?.coloresClases).toEqual(RESULTADOS_ESCENARIO.map((c) => c.color))
    expect(screen.getByText("Supuesto de prueba")).toBeInTheDocument()
  })

  it("guarda un escenario nuevo con sus transferencias y explica el error de la API", async () => {
    const usuario = userEvent.setup()
    await abrir()
    await elegirCapa(usuario, "Escenarios")
    await usuario.click(await screen.findByRole("button", { name: "Nuevo escenario" }))
    const formulario = screen.getByRole("form", { name: "Nuevo escenario de alianza" })
    await usuario.type(within(formulario).getByRole("textbox", { name: "Nombre del escenario" }), "Repetido")
    await usuario.click(within(formulario).getByRole("checkbox", { name: "PRI" }))
    await usuario.click(within(formulario).getByRole("button", { name: "Guardar y calcular" }))
    expect(await within(formulario).findByRole("alert")).toHaveTextContent("Ya hay un escenario con ese nombre")

    const nombre = within(formulario).getByRole("textbox", { name: "Nombre del escenario" })
    await usuario.clear(nombre)
    await usuario.type(nombre, "Solo PRI")
    await usuario.click(within(formulario).getByRole("button", { name: "Guardar y calcular" }))
    await waitFor(() => expect(pedidos).toContain("GET /api/escenarios/9/resultado?nivel=municipio"))
    expect(enviados.at(-1)).toEqual({
      nombre: "Solo PRI",
      eleccion_id: 2,
      partidos: ["pri"],
      transferencias: { pri: 100 },
      reparto: null,
      supuestos: "",
    })
    expect(await screen.findByRole("combobox", { name: "Escenario guardado" })).toHaveValue("9")
  })
})

describe("capa de cobertura (E11)", () => {
  it("colorea por clase del candidato, no baja a secciones y abre la ventana con su ficha", async () => {
    const usuario = userEvent.setup()
    await abrir()
    await elegirCapa(usuario, "Cobertura")
    await waitFor(() => expect(pedidos).toContain("GET /api/gira/cobertura"))
    const datos = cobertura(null)
    await waitFor(() => expect(clases()).toMatchObject(Object.fromEntries(datos.filas.map((f) => [f.cvegeo, claseCobertura(f.clasificacion)]))))
    expect(mapa.props?.coloresClases).toEqual(COBERTURAS.map((c) => c.color))
    expect(screen.getByText("Campaña A")).toBeInTheDocument()
    const leyenda = screen.getByRole("region", { name: "Leyenda" })
    expect(within(leyenda).getByText(/Solo de palabra:/)).toBeInTheDocument()
    expect(within(leyenda).getByText(/no es la agenda de nadie/)).toBeInTheDocument()
    expect(screen.getByText(/Base insuficiente: 3 documentos/)).toBeInTheDocument()

    await usuario.click(screen.getByRole("button", { name: "zona Fresnillo" }))
    expect(pedidos.some((p) => p.includes("nivel=seccion"))).toBe(false)
    const ventana = screen.getByRole("dialog", { name: "Fresnillo" })
    expect(within(ventana).getByText("Solo de palabra")).toBeInTheDocument()
    expect(within(ventana).getByText(/hace 134 días \(fecha de la nota\)/)).toBeInTheDocument()

    await usuario.selectOptions(screen.getByRole("combobox", { name: "Actor" }), "actor_b")
    await waitFor(() => expect(pedidos).toContain("GET /api/gira/cobertura?actor=actor_b"))
    await waitFor(() => expect(clases()["32056"]).toBe(claseCobertura("ignorado")))
  })

  it("los prioritarios sin visita van en lista con barra y, al tocarlos, el mapa enfoca el municipio (C-13)", async () => {
    const usuario = userEvent.setup()
    await abrir()
    await elegirCapa(usuario, "Cobertura")
    const lista = await screen.findByRole("list", { name: "Prioritarios de la campaña sin visita de Actor A" })
    const primero = within(lista).getAllByRole("button")[0]!
    expect(primero).toHaveTextContent(/1.*Fresnillo.*Solo de palabra.*80[.,]5/)
    expect(screen.getByText("Toca uno para verlo en el mapa")).toBeInTheDocument()
    await usuario.click(primero)
    expect(mapa.control.enfocar).toHaveBeenCalledWith("32010")
    expect(screen.getByRole("dialog", { name: "Fresnillo" })).toBeInTheDocument()
  })

  it("abre con el actor que pide la dirección (desde UI-07)", async () => {
    render(<VistaTerritorial campanaId={1} campanaNombre="Campaña A" capaInicial="cobertura" actorCobertura="actor_b" navegar={vi.fn()} />)
    await tocarEstado()
    expect(await screen.findByRole("radio", { name: "Cobertura" })).toBeChecked()
    await waitFor(() => expect(pedidos).toContain("GET /api/gira/cobertura?actor=actor_b"))
  })
})

describe("capa «Lo que se pide» (E11, pública)", () => {
  it("abre en el tema de más documentos, clases 0 a 3+ y no muestra la campaña", async () => {
    const usuario = userEvent.setup()
    await abrir()
    await elegirCapa(usuario, "Lo que se pide")
    await waitFor(() => expect(pedidos).toContain("GET /api/demanda?meses=12"))
    // agua: Fresnillo 3 (clase 3), Zacatecas 1 (clase 1), Nochistlán 0 (clase 0).
    await waitFor(() => expect(clases()).toMatchObject({ "32010": 3, "32056": 1, "32034": 0 }))
    expect(mapa.props?.coloresClases).toEqual(CLASES_DEMANDA.map((c) => c.color))
    expect(screen.queryByText(/Campaña:/)).not.toBeInTheDocument()
    const leyenda = screen.getByRole("region", { name: "Leyenda" })
    expect(within(leyenda).getByText("Lo que se pide: Agua y presas")).toBeInTheDocument()
    expect(within(leyenda).getByText(/no encuesta/)).toBeInTheDocument()

    await usuario.selectOptions(screen.getByRole("combobox", { name: "Tema" }), "seguridad")
    await waitFor(() => expect(clases()).toMatchObject({ "32010": 0, "32056": 2 }))
    await usuario.click(screen.getByRole("button", { name: "zona Zacatecas" }))
    expect(within(screen.getByRole("dialog", { name: "Zacatecas" })).getByText("2 documentos")).toBeInTheDocument()
  })

  it("abre con el tema que pide la dirección (desde UI-14)", async () => {
    render(<VistaTerritorial campanaId={null} capaInicial="demanda" temaDemanda="seguridad" navegar={vi.fn()} />)
    await tocarEstado()
    expect(await screen.findByRole("radio", { name: "Lo que se pide" })).toBeChecked()
    expect(await screen.findByRole("combobox", { name: "Tema" })).toHaveValue("seguridad")
  })
})

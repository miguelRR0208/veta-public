import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import type { Serie } from "../../src/encuestas/datos"
import { Encuestas } from "../../src/encuestas/Encuestas"
import { filasSaldo, franjaEmpate, leyendas, opcionTendencia, puntosDe } from "../../src/encuestas/graficas"

// Sin canvas en jsdom: el doble deja ver la descripción que recibe la gráfica.
vi.mock("../../src/encuestas/Grafica", () => ({
  Grafica: ({ descripcion }: { descripcion: string }) => <div role="img" aria-label={descripcion} />,
}))

// Datos sintéticos: ningún actor, casa ni cifra sale de la campaña real.
const punto = (encuesta: string, casa: string, fecha: string, valor: string, margen: string | null, extra = {}) => ({
  encuesta_id: encuesta,
  casa,
  fecha,
  tipo_fecha: "levantamiento",
  valor,
  origen: "publicado",
  margen,
  inferior: margen === null ? null : String(Number(valor) - Number(margen)),
  superior: margen === null ? null : String(Number(valor) + Number(margen)),
  ...extra,
})
const serie = (actor: string, metrica: string, escenario: string, puntos: ReturnType<typeof punto>[], grupo = "candidato"): Serie => ({
  grupo,
  escenario,
  escenario_nombre: escenario,
  metrica,
  actor,
  actor_nombre: actor === "actor_a" ? "Actor A" : "Actor B",
  puntos,
})

const SERIES: Serie[] = [
  serie("actor_a", "intencion_bruta", "base", [punto("e1", "casa_x", "2026-09-01", "30", "3"), punto("e2", "casa_x", "2026-10-01", "32", "3"), punto("e3", "casa_y", "2026-10-05", "25", null)]),
  serie("actor_b", "intencion_bruta", "base", [punto("e1", "casa_x", "2026-09-01", "20", "3")]),
  serie("actor_a", "intencion_bruta", "sin_b", [punto("e1", "casa_x", "2026-09-01", "40", "3")]),
  serie("actor_a", "saldo", "base", [punto("e1", "casa_x", "2026-09-01", "12", null, { origen: "calculado" })], "opinion"),
  serie("actor_b", "saldo", "base", [punto("e3", "casa_y", "2026-10-05", "-4", null)], "opinion"),
  serie("actor_a", "conocimiento", "base", [punto("e1", "casa_x", "2026-09-01", "55", null)], "opinion"),
]

describe("gráficas de encuestas (funciones puras)", () => {
  it("no mezcla escenarios y une solo puntos de la misma casa", () => {
    const puntos = puntosDe(SERIES, { escenario: "base", metrica: "intencion_bruta", actores: ["actor_a", "actor_b"] })
    expect(puntos.map((p) => p.encuesta + p.actor)).toEqual(["e1actor_a", "e1actor_b", "e2actor_a", "e3actor_a"])
    const ley = leyendas([{ clave: "actor_a", nombre: "Actor A" }, { clave: "actor_b", nombre: "Actor B" }], puntos.map((p) => p.casa))
    const { opcion, descripcion } = opcionTendencia(puntos, ley, (c) => c.toUpperCase())
    const series = (opcion as { series: { type: string; name: string; data: unknown[] }[] }).series
    const lineas = series.filter((s) => s.type === "line")
    // Actor A en dos casas = dos líneas; nunca una línea entre casas ni un promedio.
    expect(lineas.map((s) => [s.name, s.data.length])).toEqual([
      ["Actor A · CASA_X", 2],
      ["Actor B · CASA_X", 1],
      ["Actor A · CASA_Y", 1],
    ])
    // La barra de margen solo donde la casa publicó margen.
    const barras = series.find((s) => s.type === "custom")
    expect(barras?.data).toHaveLength(puntos.filter((p) => p.margen !== null).length)
    expect(descripcion).toContain(`${puntos.filter((p) => p.margen === null).length} puntos sin margen publicado`)
  })

  it("el saldo se cruza con el conocimiento de la misma encuesta, escenario y actor", () => {
    const filas = filasSaldo(SERIES)
    expect(filas.map((f) => [f.actor, f.saldo, f.conocimiento, f.origen])).toEqual([
      ["actor_a", 12, 55, "calculado"],
      ["actor_b", -4, null, "publicado"],
    ])
  })
})

// ------------------------------------------------------------------------------------------- pantalla

const OPCIONES = {
  casas: [
    { clave: "casa_x", nombre: "Casa X" },
    { clave: "casa_y", nombre: "Casa Y" },
  ],
  escenarios: [
    { clave: "base", nombre: "Base" },
    { clave: "sin_b", nombre: "Sin B" },
  ],
  actores: [
    { clave: "actor_a", nombre: "Actor A", grupo: "contendiente" },
    { clave: "actor_b", nombre: "Actor B", grupo: "contendiente" },
  ],
  metricas: [
    { clave: "intencion_bruta", nombre: "Intención bruta", grupo: "candidato" },
    { clave: "conocimiento", nombre: "Conocimiento", grupo: "opinion" },
  ],
  metodos: [{ clave: "vivienda", nombre: "En vivienda" }],
  registros: [
    { clave: "por_verificar", nombre: "Por verificar" },
    { clave: "ieez", nombre: "IEEZ" },
  ],
  coincidencias: [{ clave: "por_verificar", nombre: "Por verificar" }],
}

const ficha = (id: string, extra = {}) => ({
  encuesta_id: id,
  casa: "casa_x",
  cliente: null,
  levantamiento_inicio: null,
  levantamiento_fin: null,
  fecha_publicacion: "2026-10-02",
  fecha_serie: "2026-10-02",
  tipo_fecha: "publicacion",
  muestra: null,
  metodo: null,
  margen_error: null,
  registrada_ante: "por_verificar",
  metodologia_publica: false,
  coincide_medio: "por_verificar",
  medio: "Medio Uno",
  medio_propio: true,
  url_nota: "https://ejemplo.mx/1",
  fuente_primaria_url: null,
  notas: "",
  avisos: [{ clave: "sin_margen", texto: "Sin margen de error publicado" }],
  fuera_de_tendencia: [{ escenario: "base", actor: "actor_a", metrica: "aprobacion", valor: "41" }],
  resultados: [
    { escenario: "base", actor: "actor_a", metrica: "intencion_bruta", valor: "30", pagina: null, nota: "" },
    { escenario: "base", actor: "actor_a", metrica: "aprobacion", valor: "41", pagina: null, nota: "" },
  ],
  origen: "paquete",
  doc_id: "d-1",
  registro_evidencia: "",
  estudio: null,
  ...extra,
})

const POSIBLE = {
  posible_id: 9,
  doc_id: "d-9",
  titulo: "Nota con encuesta",
  fecha: "2026-10-20",
  medio: "Medio Dos",
  medio_propio: false,
  url: "https://ejemplo.mx/9",
  terminos: ["encuesta"],
  casas: ["casa_y"],
  porcentajes: 4,
  estado: "pendiente",
  encuesta_id: null,
  motivo_descarte: "",
  misma_encuesta: [],
}

function json(cuerpo: unknown, status = 200): Response {
  return new Response(cuerpo === null ? null : JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/json" } })
}

/** API simulada por ruta: cada pantalla pide varias cosas a la vez. */
function simularApi(extra: Record<string, (r: Request) => Response> = {}) {
  const llamadas: { metodo: string; ruta: string; cuerpo: string }[] = []
  vi.stubGlobal(
    "fetch",
    vi.fn(async (peticion: Request) => {
      const url = new URL(peticion.url)
      const cuerpo = peticion.method === "GET" ? "" : await peticion.clone().text()
      llamadas.push({ metodo: peticion.method, ruta: url.pathname + url.search, cuerpo })
      const clave = `${peticion.method} ${url.pathname}`
      if (extra[clave]) return extra[clave](peticion)
      if (clave === "GET /api/encuestas") return json([ficha("e1"), ficha("e9", { origen: "veta", medio_propio: false, avisos: [] })])
      if (clave === "GET /api/encuestas/tendencia")
        return json({ series: SERIES, candidato_contra_partido: [], candidato_partido_no_comparables: [], sin_fecha: ["e0"] })
      if (clave === "GET /api/encuestas/captura/opciones") return json(OPCIONES)
      if (clave === "GET /api/encuestas/posibles") return json(url.searchParams.get("estado") === "pendiente" ? [POSIBLE] : [])
      throw new Error(`Petición no esperada: ${clave}`)
    }),
  )
  return llamadas
}

describe("pantalla de encuestas (UI-09)", () => {
  it("la tendencia trae su tabla con «sin margen publicado» y avisa las encuestas sin fecha", async () => {
    simularApi()
    render(<Encuestas api={crearCliente()} />)
    expect(await screen.findByRole("img", { name: /Cada línea une solo encuestas de la misma casa/ })).toBeInTheDocument()
    expect(screen.getByRole("tab", { name: "Posibles encuestas (1)" })).toBeInTheDocument()
    expect(screen.getByText(/1 encuestas sin ninguna fecha no entran/)).toBeInTheDocument()
    await userEvent.click(screen.getAllByText(/Ver los valores/)[0] as HTMLElement)
    const tabla = screen.getByRole("table", { name: "Valores de la tendencia" })
    expect(within(tabla).getAllByText("Sin margen publicado")).toHaveLength(1)
    // Sin vínculos no hay comparación, y se dice dónde registrarlos.
    expect(screen.getByText(/Sin comparaciones: ninguna encuesta publica/)).toBeInTheDocument()
  })

  it("candidato contra quien lo postula: dice contra quién, si cuenta y lo que no se pudo comparar", async () => {
    const fila = (escenario: string, valor: string, supera: boolean | null, contra: string) => ({
      encuesta_id: "e1", escenario, candidato: "actor_a", metrica: "intencion_bruta", valor_candidato: valor,
      partido: "partido_x", escenario_partido: "partidos", valor_partido: "20", diferencia: String(Number(valor) - 20),
      contra, margen: supera === null ? null : "3", supera_margen: supera,
    })
    simularApi({
      "GET /api/encuestas/tendencia": () =>
        json({
          series: SERIES,
          candidato_contra_partido: [fila("base", "27", true, "postulacion"), fila("otro", "21", false, "partido")],
          candidato_partido_no_comparables: [
            { encuesta_id: "e1", escenario: "alianza", candidato: "actor_a", partido: "partido_x", contra: "postulacion",
              motivo: "sin_preferencia_publicada", texto: "La encuesta no publica la preferencia por ese partido o coalición" },
          ],
          sin_fecha: [],
        }),
    })
    render(<Encuestas api={crearCliente()} />)
    const tabla = await screen.findByRole("table", { name: "Candidato contra quien lo postula" })
    expect(within(tabla).getByText("Lo postula según la encuesta")).toBeInTheDocument()
    expect(within(tabla).getByText(/Su partido \(la encuesta no dice/)).toBeInTheDocument()
    expect(within(tabla).getByText(/Sí: supera el margen/)).toBeInTheDocument()
    expect(within(tabla).getByText(/No: dentro del margen/)).toBeInTheDocument()
    // Fila compacta: la diferencia en grande y su veredicto en texto.
    expect(screen.getByText("+7 pts")).toBeInTheDocument()
    expect(screen.getByText("+1 pts")).toBeInTheDocument()
    expect(screen.getByText("Supera el margen (±3)")).toBeInTheDocument()
    expect(screen.getByText("No supera el margen (±3)")).toBeInTheDocument()
    await userEvent.click(screen.getByText(/No se pudieron comparar \(1\)/))
    expect(screen.getByText(/no publica la preferencia por ese partido o coalición/)).toBeInTheDocument()
  })

  it("el registro muestra una encuesta a la vez, con hechos, avisos y medio propio; la del paquete solo se anota", async () => {
    simularApi()
    render(<Encuestas api={crearCliente()} />)
    await userEvent.click(await screen.findByRole("tab", { name: "Encuestas (2)" }))
    const lista = await screen.findByRole("list", { name: "Encuestas registradas" })
    const items = within(lista).getAllByRole("button")
    expect(items).toHaveLength(2)
    // Abre la primera: la del paquete.
    expect(items[0]).toHaveAttribute("aria-current", "true")
    const ficha = screen.getByRole("article", { name: "Ficha de Casa X" })
    const t = within(ficha)
    expect(t.getAllByText("Medio propio").length).toBeGreaterThan(0)
    expect(t.getAllByText("Sin margen de error publicado").length).toBeGreaterThan(0)
    expect(t.getByText(/Otras preguntas/)).toBeInTheDocument()
    expect(t.getByText(/sus hechos no se corrigen en VETA/)).toBeInTheDocument()
    expect(t.queryByRole("button", { name: "Corregir" })).not.toBeInTheDocument()
    // Solo hay una ficha a la vez; al elegir la otra, la capturada en VETA sí se corrige y se retira.
    await userEvent.click(items[1] as HTMLElement)
    expect(screen.getAllByRole("article")).toHaveLength(1)
    expect(items[1]).toHaveAttribute("aria-current", "true")
    const segunda = within(screen.getByRole("article"))
    expect(segunda.getByRole("button", { name: "Corregir" })).toBeInTheDocument()
    expect(segunda.getByRole("button", { name: "Retirar" })).toBeInTheDocument()
  })

  it("el registro se filtra por casa y por mes con lo que ya llegó", async () => {
    simularApi({
      "GET /api/encuestas": () =>
        json([
          ficha("e1"),
          ficha("e2", { casa: "casa_y", fecha_serie: "2026-09-10", avisos: [] }),
          ficha("e3", { casa: "casa_y", fecha_serie: "2026-10-20", avisos: [] }),
        ]),
    })
    render(<Encuestas api={crearCliente()} />)
    await userEvent.click(await screen.findByRole("tab", { name: "Encuestas (3)" }))
    const lista = await screen.findByRole("list", { name: "Encuestas registradas" })
    expect(within(lista).getAllByRole("button")).toHaveLength(3)
    await userEvent.selectOptions(screen.getByLabelText("Casa"), "casa_y")
    expect(within(lista).getAllByRole("button")).toHaveLength(2)
    expect(screen.getByRole("status")).toHaveTextContent("2 de 3")
    await userEvent.selectOptions(screen.getByLabelText("Mes"), "2026-09")
    const unica = within(lista).getAllByRole("button")
    expect(unica).toHaveLength(1)
    expect(screen.getByRole("article", { name: "Ficha de Casa Y" })).toBeInTheDocument()
  })

  it("«La última de cada casa»: la encuesta más reciente de cada casa, con empate técnico y sin promediar", async () => {
    const s = (actor: string, nombre: string, puntos: ReturnType<typeof punto>[]): Serie => ({
      grupo: "candidato", escenario: "base", escenario_nombre: "Base", metrica: "intencion_bruta", actor, actor_nombre: nombre, puntos,
    })
    simularApi({
      "GET /api/encuestas/tendencia": () =>
        json({
          series: [
            // Casa X: la reciente es e2 (diferencia 2 dentro de ±3); e1 es vieja y no cuenta.
            s("actor_a", "Actor A", [punto("e1", "casa_x", "2026-08-01", "40", "3"), punto("e2", "casa_x", "2026-10-01", "30", "3")]),
            s("actor_b", "Actor B", [punto("e1", "casa_x", "2026-08-01", "20", "3"), punto("e2", "casa_x", "2026-10-01", "28", "3")]),
            // Casa Y: diferencia de 10 con margen 3, supera.
            s("actor_a", "Actor A", [punto("e3", "casa_y", "2026-09-15", "35", "3")]),
            s("actor_b", "Actor B", [punto("e3", "casa_y", "2026-09-15", "25", "3")]),
            // Casa Z: sin margen publicado.
            s("actor_a", "Actor A", [punto("e4", "casa_z", "2026-09-01", "33", null)]),
            s("actor_b", "Actor B", [punto("e4", "casa_z", "2026-09-01", "30", null)]),
          ],
          candidato_contra_partido: [],
          candidato_partido_no_comparables: [],
          sin_fecha: [],
        }),
    })
    render(<Encuestas api={crearCliente()} />)
    const franja = await screen.findByRole("region", { name: "La última de cada casa" })
    const f = within(franja)
    expect(f.getByText(/Cada casa por separado; VETA no promedia ni hace encuestas \(R10\)/)).toBeInTheDocument()
    expect(f.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Casa X", "Casa Y", "casa_z"])
    // Casa X usa su encuesta más reciente (30 y 28), no la de agosto (40 y 20); de mayor a menor.
    const x = within(f.getByRole("heading", { name: "Casa X" }).closest("li") as HTMLElement)
    expect(x.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Actor A30 % ±3", "Actor B28 % ±3"])
    expect(x.getByText("Empate técnico dentro del margen ±3")).toBeInTheDocument()
    const y = within(f.getByRole("heading", { name: "Casa Y" }).closest("li") as HTMLElement)
    expect(y.getByText(/Actor A adelante por 10 pts: supera el margen ±3/)).toBeInTheDocument()
    const z = within(f.getByRole("heading", { name: "casa_z" }).closest("li") as HTMLElement)
    expect(z.getByText(/Sin margen publicado: no se puede decir/)).toBeInTheDocument()

    // Al elegir una casa salen todas sus encuestas por separado, en la gráfica de rangos con la franja de empate.
    const casas = f.getByRole("group", { name: "Casa encuestadora" })
    expect(within(casas).getByRole("button", { name: "Todas las casas" })).toHaveAttribute("aria-pressed", "true")
    await userEvent.click(within(casas).getByRole("button", { name: /Casa X/ }))
    expect(within(casas).getByRole("button", { name: /Casa X/ })).toHaveAttribute("aria-pressed", "true")
    expect(f.getAllByRole("heading", { level: 3 })).toHaveLength(2)
    expect(f.getByText("Empate técnico dentro del margen ±3")).toBeInTheDocument()
    expect(f.getByText(/Actor A adelante por 20 pts: supera el margen ±3/)).toBeInTheDocument()
    // Solo en la de octubre el segundo cae dentro del margen del primero.
    expect(f.getAllByText("En empate con el primero")).toHaveLength(1)
    await userEvent.click(within(casas).getByRole("button", { name: "Todas las casas" }))
    expect(f.getAllByRole("heading", { level: 3 })).toHaveLength(3)
    // Desde la tarjeta también se abre la casa.
    await userEvent.click(f.getByRole("button", { name: "Ver su encuesta de Casa Y" }))
    expect(f.getAllByRole("heading", { level: 3 })).toHaveLength(1)
    // Filtro por mes: en agosto solo publicó Casa X; la casa elegida que no publicó ese mes vuelve a «todas».
    await userEvent.selectOptions(f.getByLabelText("Mes"), "2026-08")
    expect(f.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Casa X"])
    expect(f.getByText(/La más reciente de cada casa en agosto de 2026/)).toBeInTheDocument()
    expect(f.getByText(/Actor A adelante por 20 pts/)).toBeInTheDocument()
    await userEvent.selectOptions(f.getByLabelText("Mes"), "")
    expect(f.getAllByRole("heading", { level: 3 })).toHaveLength(3)
  })

  it("franjaEmpate marca a quien queda a no más del margen del primero, y nada sin margen", () => {
    const fila = (actor: string, valor: number) => ({ actor, nombre: actor, valor, margen: 3, inferior: valor - 3, superior: valor + 3 })
    const vista = {
      escenario: "base", escenarioNombre: "Base", metrica: "intencion_bruta", margen: 3, veredicto: "empate" as const, diferencia: 2,
      filas: [fila("a", 30), fila("b", 28), fila("c", 27), fila("d", 26.9)],
    }
    expect(franjaEmpate(vista)).toEqual({ desde: 27, hasta: 30, empatados: ["b", "c"] })
    expect(franjaEmpate({ ...vista, margen: null })).toBeNull()
    expect(franjaEmpate({ ...vista, filas: [fila("a", 30)] })).toBeNull()
  })

  it("candidato contra su partido se filtra por candidato y resume lo contado", async () => {
    const fila = (encuesta: string, candidato: string, valor: string, supera: boolean) => ({
      encuesta_id: encuesta, escenario: "base", candidato, metrica: "intencion_bruta", valor_candidato: valor,
      partido: "partido_x", escenario_partido: "partidos", valor_partido: "20", diferencia: String(Number(valor) - 20),
      contra: "postulacion", margen: "3", supera_margen: supera,
    })
    simularApi({
      "GET /api/encuestas/tendencia": () =>
        json({
          series: SERIES,
          candidato_contra_partido: [fila("e1", "actor_a", "27", true), fila("e3", "actor_a", "19", false), fila("e1", "actor_b", "22", false)],
          candidato_partido_no_comparables: [],
          sin_fecha: [],
        }),
    })
    render(<Encuestas api={crearCliente()} />)
    const grupo = await screen.findByRole("group", { name: "Candidato" })
    const filas = () => within(screen.getByRole("list", { name: /una fila por encuesta/ })).getAllByRole("listitem")
    expect(filas()).toHaveLength(3)
    await userEvent.click(within(grupo).getByRole("button", { name: /Actor A/ }))
    expect(filas()).toHaveLength(2)
    expect(screen.getByText("Actor A rinde más que quien lo postula en 1 de 2 encuestas; en 1 la diferencia supera el margen publicado.")).toBeInTheDocument()
    await userEvent.click(within(grupo).getByRole("button", { name: "Todos" }))
    expect(filas()).toHaveLength(3)
  })

  it("candidato contra su partido se filtra por mes (y el candidato que no aparece en ese mes vuelve a «Todos»)", async () => {
    const fila = (encuesta: string, candidato: string, valor: string) => ({
      encuesta_id: encuesta, escenario: "base", candidato, metrica: "intencion_bruta", valor_candidato: valor,
      partido: "partido_x", escenario_partido: "partidos", valor_partido: "20", diferencia: String(Number(valor) - 20),
      contra: "postulacion", margen: "3", supera_margen: true,
    })
    simularApi({
      "GET /api/encuestas": () =>
        json([ficha("e1"), ficha("e4", { fecha_serie: "2026-11-15", avisos: [] })]),
      "GET /api/encuestas/tendencia": () =>
        json({
          series: SERIES,
          candidato_contra_partido: [fila("e1", "actor_a", "27"), fila("e1", "actor_b", "22"), fila("e4", "actor_b", "25")],
          candidato_partido_no_comparables: [],
          sin_fecha: [],
        }),
    })
    render(<Encuestas api={crearCliente()} />)
    const seccion = (await screen.findByRole("heading", { name: "Candidato contra su partido" })).closest("section") as HTMLElement
    const filas = () => within(within(seccion).getByRole("list", { name: /una fila por encuesta/ })).getAllByRole("listitem")
    const mes = within(seccion).getByLabelText("Mes")
    expect(within(mes).getAllByRole("option").map((o) => o.textContent)).toEqual(["Todos los meses", "noviembre de 2026", "octubre de 2026"])
    expect(filas()).toHaveLength(3)
    await userEvent.click(within(within(seccion).getByRole("group", { name: "Candidato" })).getByRole("button", { name: /Actor A/ }))
    expect(filas()).toHaveLength(1)
    await userEvent.selectOptions(mes, "2026-11")
    // Actor A no tiene comparaciones en noviembre: se vuelve a todos los candidatos de ese mes.
    const [unica] = filas()
    expect(filas()).toHaveLength(1)
    expect(within(unica as HTMLElement).getByText(/Actor B/)).toBeInTheDocument()
    await userEvent.selectOptions(mes, "")
    expect(filas()).toHaveLength(3)
  })

  it("descartar una posible encuesta pide motivo en un cuadro propio", async () => {
    const llamadas = simularApi({ "POST /api/encuestas/posibles/9/resolver": () => json({ ...POSIBLE, estado: "descartada" }) })
    render(<Encuestas api={crearCliente()} />)
    await userEvent.click(await screen.findByRole("tab", { name: "Posibles encuestas (1)" }))
    await userEvent.click(await screen.findByRole("button", { name: "Descartar" }))
    const cuadro = await screen.findByRole("alertdialog")
    const boton = within(cuadro).getByRole("button", { name: "Descartar" })
    expect(boton).toBeDisabled()
    await userEvent.type(within(cuadro).getByLabelText("Motivo"), "No es encuesta")
    await userEvent.click(boton)
    await waitFor(() => expect(llamadas.some((l) => l.metodo === "POST" && l.ruta.endsWith("/resolver"))).toBe(true))
    const cuerpo = JSON.parse(llamadas.find((l) => l.ruta.endsWith("/resolver"))?.cuerpo ?? "{}")
    expect(cuerpo).toMatchObject({ accion: "descartar", motivo: "No es encuesta" })
  })

  it("capturar desde una nota: la propuesta de IA se acepta con su escenario, se guarda y se anota la decisión", async () => {
    const llamadas = simularApi({
      "GET /api/encuestas/propuestas": () =>
        json({
          propuestas: [
            { origen: "ia", referencia: "§3", valor: "27.5", actor: "actor_b", etiqueta: "Actor B", metrica: "intencion_bruta", contexto: "B con 27.5 %", bloque: "§3", pagina: null, encabezado: "", modelo: "falso-1" },
          ],
          avisos: [],
          uso_ia: 77,
        }),
      "POST /api/encuestas/captura": () => json({ encuesta_id: "enc_y_oct26", version_id: 3, avisos: [] }),
      "POST /api/encuestas/propuestas/uso-ia/77": () => json(null, 204),
    })
    render(<Encuestas api={crearCliente()} />)
    await userEvent.click(await screen.findByRole("tab", { name: "Posibles encuestas (1)" }))
    await userEvent.click(await screen.findByRole("button", { name: "Capturar" }))
    const panel = await screen.findByRole("dialog")
    expect(within(panel).getByLabelText("Casa encuestadora")).toHaveValue("casa_y")
    expect(within(panel).getByLabelText(/Nota que la difundió/)).toHaveValue("d-9")
    await userEvent.click(within(panel).getByRole("button", { name: "Siguiente" }))
    await userEvent.click(within(panel).getByRole("button", { name: "De la nota" }))
    const aceptar = await within(panel).findByRole("button", { name: "Aceptar" })
    expect(aceptar).toBeDisabled() // primero el escenario del bloque
    await userEvent.selectOptions(within(panel).getByLabelText(/Escenario de este bloque/), "base")
    await userEvent.click(aceptar)
    expect(within(panel).getByText("Propuesto por IA")).toBeInTheDocument()
    await userEvent.click(within(panel).getByRole("button", { name: "Siguiente" }))
    await userEvent.click(within(panel).getByRole("button", { name: "Guardar la encuesta" }))
    expect(await screen.findByText(/Se guardó enc_y_oct26/)).toBeInTheDocument()
    const guardada = JSON.parse(llamadas.find((l) => l.metodo === "POST" && l.ruta === "/api/encuestas/captura")?.cuerpo ?? "{}")
    expect(guardada).toMatchObject({ casa: "casa_y", documento: "d-9", posible_id: 9, margen_error: null })
    // Sin elegir «postulado por», la encuesta no lo dice: va nulo y se compara contra su partido.
    expect(guardada.resultados).toEqual([
      { escenario: "base", actor: "actor_b", metrica: "intencion_bruta", valor: "27.5", pagina: null, nota: "", postulado_por: null },
    ])
    const decision = llamadas.find((l) => l.ruta === "/api/encuestas/propuestas/uso-ia/77")
    expect(JSON.parse(decision?.cuerpo ?? "{}")).toEqual({ decision: "aceptado" })
  })
})

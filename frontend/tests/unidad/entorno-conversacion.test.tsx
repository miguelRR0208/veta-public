/**
 * UI-08 (conversación) y UI-01 (panorama), E9 sesión 5. Datos sintéticos de `tests/datos-conversacion.ts`; los
 * esperados salen de esos datos, no de la campaña real.
 */
import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { consultaPeriodo, filtrarTemas, nombreMes, type Serie, type Temas, tablaNarrativas } from "../../src/entorno/conversacion"
import { Entorno, escribirInicio, leerInicio } from "../../src/entorno/Entorno"
import { mesesIncompletos, nivelCalor, textoAlerta, vecesPromedio } from "../../src/entorno/General"
import { dichosExpuestos, temasSinPropuesta } from "../../src/entorno/Flancos"
import { frasesConSustancia } from "../../src/entorno/Portada"
import { opcionActividad } from "../../src/entorno/PorActor"
import { Panorama, porCaducar } from "../../src/panorama/Panorama"
import {
  ACTIVIDAD,
  ALERTAS,
  bandeja,
  CATALOGO,
  cita,
  hallazgo,
  LECTURA,
  MARCAS,
  menciones,
  NARRATIVAS,
  OPCIONES_ENCUESTA,
  percepcion,
  PROPUESTAS,
  RIVAL,
  TEMAS,
} from "../datos-conversacion"
import { VOLUMEN } from "../datos-volumen"

// Sin canvas en jsdom: el doble deja ver la descripción que recibe la gráfica de la ficha.
vi.mock("../../src/encuestas/Grafica", () => ({
  Grafica: ({ descripcion }: { descripcion: string }) => <div role="img" aria-label={descripcion} />,
}))

function json(cuerpo: unknown): Response {
  return new Response(JSON.stringify(cuerpo), { status: 200, headers: { "Content-Type": "application/json" } })
}

/** API simulada; guarda las direcciones pedidas (ruta y consulta). */
function simular(hoy = new Date(), sinHallazgos = false) {
  const pedidas: URL[] = []
  vi.stubGlobal(
    "fetch",
    vi.fn(async (peticion: Request) => {
      const url = new URL(peticion.url)
      pedidas.push(url)
      const ruta = url.pathname
      if (ruta === "/api/encuestas/captura/opciones") return json(OPCIONES_ENCUESTA)
      if (ruta === "/api/captura/opciones") return json(CATALOGO)
      if (ruta === "/api/entorno/menciones") return json(menciones(url.searchParams.get("actor") ?? "", url.searchParams.get("municipio")))
      if (ruta === "/api/entorno/alertas") return json(ALERTAS)
      if (ruta === "/api/entorno/temas") return json(TEMAS)
      if (ruta === "/api/entorno/narrativas") return json(NARRATIVAS)
      if (ruta === "/api/entorno/propuestas/actor_a") return json(PROPUESTAS)
      if (ruta === "/api/entorno/rivales/actor_b") return json(RIVAL)
      if (ruta === "/api/entorno/actividad/actor_b") return json(ACTIVIDAD)
      if (ruta === "/api/hallazgos") return json(sinHallazgos ? { ...bandeja(hoy), hallazgos: [] } : bandeja(hoy))
      if (ruta === "/api/entorno/volumen") return json(VOLUMEN)
      if (ruta === "/api/entorno/percepcion") return json(percepcion(url.searchParams.get("sobre")))
      if (ruta === "/api/entorno/lectura") return json(LECTURA)
      if (ruta === "/api/entorno/marcas") return peticion.method === "POST" ? json({ id: 1 }) : json(MARCAS)
      if (ruta === "/api/consistencia/actor_a") return json({ actor: "actor_a", nombre: "Actor A", por_estado: {}, cifras: [], citas: {} })
      throw new Error(`Petición no esperada: ${ruta}`)
    }),
  )
  return pedidas
}

afterEach(() => {
  vi.unstubAllGlobals()
  window.history.replaceState(null, "", "/")
})

describe("funciones puras de la conversación", () => {
  const hoy = new Date("2026-11-11T12:00:00Z")

  it("el periodo se arma según la elección y el personalizado incompleto o al revés no se pide", () => {
    expect(consultaPeriodo({ tipo: "ventana" }, hoy)).toEqual({})
    expect(consultaPeriodo({ tipo: "todo" }, hoy)).toEqual({ todo: true })
    expect(consultaPeriodo({ tipo: "dias30" }, hoy)).toEqual({ desde: "2026-10-12", hasta: "2026-11-11" })
    expect(consultaPeriodo({ tipo: "personalizado", desde: "2026-10-01", hasta: "2026-10-31" }, hoy)).toEqual({ desde: "2026-10-01", hasta: "2026-10-31" })
    expect(consultaPeriodo({ tipo: "personalizado", desde: "2026-10-31", hasta: "2026-10-01" }, hoy)).toBeNull()
    expect(consultaPeriodo({ tipo: "personalizado", desde: "", hasta: "2026-10-01" }, hoy)).toBeNull()
  })

  it("la tabla de narrativas junta los meses de todas las series y llena con cero", () => {
    const { meses, filas } = tablaNarrativas(NARRATIVAS.series as Serie[])
    const todos = [...new Set(NARRATIVAS.series.flatMap((s) => s.puntos.map((p) => p.mes)))].sort()
    expect(meses).toEqual(todos)
    const b = filas.find((f) => f.actor === "actor_b")
    expect(b?.celdas.map((c) => c.afirmaciones)).toEqual(todos.map((m) => NARRATIVAS.series[1]?.puntos.find((p) => p.mes === m)?.conteo.afirmaciones ?? 0))
    expect(nombreMes("2026-10")).toMatch(/oct/i)
  })

  it("la matriz se filtra por etiqueta", () => {
    const vacios = filtrarTemas((TEMAS as unknown as Temas).filas, "vacio")
    expect(vacios.map((f) => f.tema)).toEqual(TEMAS.filas.filter((f) => f.etiquetas.includes("vacio")).map((f) => f.tema))
  })

  it("los accesos directos abren la vista y la sección pedidas; lo desconocido cae en lo de siempre", () => {
    expect(leerInicio("?vista=conversacion&seccion=temas")).toEqual({
      lectura: false,
      vista: "conversacion",
      pestana: "dice",
      seccion: "temas",
      actor: null,
      periodo: { tipo: "ventana" },
      municipio: null,
    })
    expect(leerInicio("?pestana=nada&seccion=otra&actor=X%20Y&municipio=1")).toMatchObject({ vista: "actor", pestana: "dice", seccion: "percepcion", actor: null, municipio: null })
    expect(leerInicio("?vista=conversacion&seccion=volumen").seccion).toBe("volumen")
  })

  it("el estado de la pantalla se escribe en la dirección y se vuelve a leer igual", () => {
    const estado = { lectura: false, vista: "actor" as const, pestana: "verificador" as const, seccion: "percepcion" as const, actor: "actor_b", periodo: { tipo: "personalizado" as const, desde: "2026-10-01", hasta: "2026-10-31" }, municipio: "32010" }
    const q = escribirInicio(estado)
    expect(q).toBe("?actor=actor_b&pestana=verificador&periodo=personalizado&desde=2026-10-01&hasta=2026-10-31&municipio=32010")
    expect(leerInicio(q)).toEqual(estado)
    expect(escribirInicio({ ...estado, pestana: "dice", actor: null, periodo: { tipo: "ventana" }, municipio: null })).toBe("")
    expect(leerInicio("?modo=lectura").lectura).toBe(true)
    expect(escribirInicio({ ...estado, lectura: true, pestana: "dice", actor: null, periodo: { tipo: "ventana" }, municipio: null })).toBe("?modo=lectura")
  })

  it("los temas donde otro propone dejan fuera los que el actor ya propone y los excluidos de «vacío»", () => {
    const t = TEMAS as unknown as Temas
    const conExcluido = { ...t, filas: [...t.filas, { ...t.filas[0]!, tema: "alianza", descripcion: "Alianza", excluido_de_vacio: true, celdas: { actor_b: t.filas[0]!.celdas.actor_b! } }] }
    expect(temasSinPropuesta(conExcluido, "actor_b").map((x) => x.tema)).toEqual([])
    expect(temasSinPropuesta(conExcluido, "actor_a").map((x) => x.tema)).toEqual([])
    const soloB = { ...t, filas: [{ ...t.filas[0]!, celdas: { actor_b: t.filas[0]!.celdas.actor_b! } }] }
    expect(temasSinPropuesta(soloB, "actor_a")).toEqual([{ tema: "agua", descripcion: "Agua", quienes: [["actor_b", "idea"]] }])
  })

  it("los meses incompletos: el primero si no empieza el 1, el último si no acaba en fin de mes o es futuro", () => {
    expect([...mesesIncompletos("2026-09-10", "2026-12-09", "2026-12-09")]).toEqual(["2026-09", "2026-12"])
    expect([...mesesIncompletos("2026-09-01", "2026-11-30", "2026-12-09")]).toEqual([])
    expect([...mesesIncompletos("2024-02-01", "2024-02-29", "2026-12-09")]).toEqual([]) // bisiesto completo
    expect([...mesesIncompletos("2026-10-01", "2026-12-31", "2026-12-09")]).toEqual(["2026-12"]) // fin futuro
  })

  it("las frases de una alerta: primero las de sustancia y las citas directas", () => {
    const c = (clave: string, tipo: string, forma: string, fecha: string) => ({ ...cita(clave, "actor_a"), tipo, forma, fecha }) as never
    const r = frasesConSustancia([c("v", "vision", "cita_directa", "2026-11-08"), c("p", "propuesta", "parafrasis", "2026-11-01"), c("d", "dato_citado", "cita_directa", "2026-11-02")])
    expect(r.map((x: { clave: string }) => x.clave)).toEqual(["d", "p"])
  })

  it("los flancos agrupan las cifras por dicho y ponen primero lo que difiere del dato oficial", () => {
    const cf = (id: string, afirmacion: string, estado: string, fecha: string) => ({ cifra_id: id, afirmacion_id: afirmacion, estado, fecha_cita: fecha }) as never
    const g = dichosExpuestos([cf("1", "a", "inconsistente_consigo_mismo", "2026-11-01"), cf("2", "a", "inconsistente_consigo_mismo", "2026-11-01"), cf("3", "b", "difiere", "2026-01-01"), cf("4", "c", "coincide", "2026-12-01")])
    expect(g.map((x) => [x.afirmacion, x.cifras.length])).toEqual([["b", 1], ["a", 2]])
  })

  it("la alerta dice sus absolutos, lo previo y el promedio", () => {
    const [estatal, municipal] = ALERTAS.alertas
    const nombre = (k: string) => CATALOGO.actores.find((a) => a.clave === k)?.nombre ?? k
    const tema = (k: string) => CATALOGO.temas.find((t) => t.clave === k)?.nombre ?? k
    const municipio = (cv: string) => CATALOGO.municipios.find((m) => m.cvegeo === cv)?.nombre ?? cv
    expect(textoAlerta(estatal as never, nombre, tema, municipio)).toBe(
      `Lo que dicen de Actor A: ${estatal?.conteo} afirmaciones en la semana, contra ${estatal?.previos.join(" y ")} antes (promedio 1.5).`,
    )
    expect(textoAlerta(municipal as never, nombre, tema, municipio)).toContain("Tema «Agua» en Municipio Uno")
  })

  it("las veces del promedio se calculan con los datos y no se inventan sin promedio previo", () => {
    expect(vecesPromedio({ conteo: 6, promedio: "1.5" })).toBe(4)
    expect(vecesPromedio({ conteo: 3, promedio: "0" })).toBeNull()
  })

  it("el mapa de calor de narrativas tiene cuatro niveles proporcionales al máximo y el cero queda vacío", () => {
    expect([0, 1, 2, 3, 4].map((v) => nivelCalor(v, 4))).toEqual([0, 1, 2, 3, 4])
    expect(nivelCalor(5, 0)).toBe(0)
  })

  it("la gráfica de actividad apila lo de otras fuentes y el medio propio por semana", () => {
    const o = opcionActividad(ACTIVIDAD as never) as { series: { name: string; data: number[] }[] }
    expect(o.series.map((s) => s.name)).toEqual(["Otras fuentes", "Medio propio"])
    expect(o.series[0]?.data).toEqual(ACTIVIDAD.semanas.map((s) => s.conteo.afirmaciones - s.conteo.afirmaciones_medio_propio))
    expect(o.series[1]?.data).toEqual(ACTIVIDAD.semanas.map((s) => s.conteo.afirmaciones_medio_propio))
  })

  it("por caducar: solo borradores vigentes que caducan dentro de 7 días", () => {
    const lista = [hallazgo("h-1", "2026-11-14", "a"), hallazgo("h-2", "2026-12-30", "b"), { ...hallazgo("h-3", "2026-11-12", "c"), caducado: true }]
    expect(porCaducar(lista as never, hoy).map((h) => h.hallazgo_id)).toEqual(["h-1"])
  })
})

describe("UI-08: vista por actor", () => {
  it("abre en «Lo que se dice» del candidato: lo que dicen de él primero, con medio propio aparte y su base", async () => {
    const pedidas = simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    expect(await screen.findByRole("heading", { name: "Lo que dicen de Actor A" })).toBeInTheDocument()
    const m = menciones("actor_a")
    const cabecera = screen.getByRole("heading", { name: "Actor A", level: 2 }).closest("header") as HTMLElement
    expect(within(cabecera).getByText("Candidato de la campaña")).toBeInTheDocument()
    expect(within(cabecera).getByText("Lo nombran otros actores")).toBeInTheDocument()
    expect(within(cabecera).getByText(String(m.base.afirmaciones))).toBeInTheDocument()
    expect(screen.getAllByText(/no medición de opinión ni encuesta/).length).toBeGreaterThan(0)
    expect(screen.getByText(/1 afirmación del periodo no trae municipio/)).toBeInTheDocument()
    // La segunda voz: la percepción, con su tono escrito y quién lo dice.
    expect(await screen.findByText("«Juicio sintético 1»")).toBeInTheDocument()
    expect(screen.getAllByText("Su propio partido").length).toBeGreaterThan(0)
    const citas = screen.getByRole("list", { name: "Lo que dicen otros actores de Actor A" })
    expect(within(citas).getAllByRole("listitem")).toHaveLength(m.recientes_dicen_de.length)
    expect(within(citas).getByText("Medio propio")).toBeInTheDocument()
    expect(within(citas).getAllByRole("link", { name: /Ver el original/ })[0]).toHaveAttribute("href", m.recientes_dicen_de[0]?.enlace)
    expect(screen.getByText(/dirigidas a Partido X \(1\)/)).toBeInTheDocument()
    expect(screen.queryByRole("tab", { name: "Ficha del rival" })).toBeNull() // el candidato no tiene ficha de rival

    await userEvent.selectOptions(screen.getByLabelText("Municipio"), "32010")
    await screen.findByText(/no entran en este filtro/)
    expect(pedidas.some((u) => u.pathname === "/api/entorno/menciones" && u.searchParams.get("municipio") === "32010")).toBe(true)
  })

  it("el periodo «Todo» se pide con `todo` y el personalizado incompleto lo avisa sin pedir", async () => {
    const pedidas = simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    await screen.findByRole("heading", { name: "Lo que dicen de Actor A" })
    await userEvent.selectOptions(screen.getByLabelText("Periodo"), "todo")
    await screen.findByRole("heading", { name: "Lo que dicen de Actor A" })
    expect(pedidas.some((u) => u.pathname === "/api/entorno/menciones" && u.searchParams.get("todo") === "true")).toBe(true)
    await userEvent.selectOptions(screen.getByLabelText("Periodo"), "personalizado")
    expect(await screen.findByText(/Completa el periodo/)).toBeInTheDocument()
    // mientras se completa, se sigue viendo lo anterior
    expect(screen.getByRole("heading", { name: "Lo que dicen de Actor A" })).toBeInTheDocument()
  })

  it("las propuestas traen las consolidadas y las que faltan por consolidar", async () => {
    simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    await userEvent.click(await screen.findByRole("tab", { name: "Propuestas" }))
    expect(await screen.findByRole("heading", { name: `Propuestas de gobierno de Actor A (${PROPUESTAS.propuestas.length})` })).toBeInTheDocument()
    expect(screen.getByText("Riego sintético")).toBeInTheDocument()
    // cada propuesta dice de dónde salió
    expect(screen.getByRole("link", { name: /Ver de dónde salió/ })).toHaveAttribute("href", PROPUESTAS.respaldo["l-001"].enlace)
    expect(screen.getByText("«Propondré riego sintético»")).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: `Dichas pero sin consolidar (${PROPUESTAS.por_consolidar.length})` })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Lado a lado: quién propone qué" })).toBeInTheDocument()
  })

  it("la ficha del rival sigue el orden de la ficha impresa, avisa la comparación desigual y exporta", async () => {
    simular()
    const navegar = vi.fn()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" navegar={navegar} />)
    const tarjetas = await screen.findByRole("group", { name: "Contendientes: elige uno" })
    await userEvent.click(await within(tarjetas).findByRole("button", { name: "Actor B" }))
    expect(within(tarjetas).getByRole("button", { name: "Actor B" })).toHaveAttribute("aria-pressed", "true")
    await userEvent.click(await screen.findByRole("tab", { name: "Ficha del rival" }))
    await screen.findByRole("heading", { name: "Qué hizo en el periodo" })
    const titulos = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)
    expect(titulos.slice(titulos.indexOf("Actor B"))).toEqual([
      "Actor B",
      "Lo que dice",
      "Qué hizo en el periodo",
      "Actividad por semana",
      "Anuncios capturados",
      "Tema por tema frente a Actor A",
    ])
    expect(window.location.search).toBe("?actor=actor_b&pestana=rival")
    expect(screen.getAllByText(RIVAL.comparabilidad.texto, { exact: false }).length).toBeGreaterThan(0)
    expect(screen.getByRole("img", { name: /Barras de afirmaciones de Actor B por semana/ })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Exportar ficha del rival" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /Ver en la Biblioteca de Anuncios/ })).toHaveAttribute("href", ACTIVIDAD.anuncios[0]?.url_biblioteca)
    const comunes = TEMAS.filas.filter((f) => (f.celdas.actor_a?.afirmaciones ?? 0) > 0 && ((f.celdas as Record<string, { afirmaciones: number }>).actor_b?.afirmaciones ?? 0) > 0)
    const tabla = screen.getByRole("table", { name: "Temas con afirmaciones de los dos" })
    expect(within(tabla).getAllByRole("row")).toHaveLength(comunes.length + 1)
    await userEvent.click(screen.getByRole("button", { name: "Exportar ficha del rival" }))
    expect(navegar).toHaveBeenCalledWith("/entregables?tipo=ficha_rival&actor=actor_b")
  })
})

describe("UI-08: portada, flancos y marcas", () => {
  it("«Lo que se movió» dice qué se dijo, con su medio y su liga, no solo cuánto", async () => {
    simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    expect(await screen.findByText("«Frase sintética de la alerta»")).toBeInTheDocument()
    expect(screen.getAllByRole("link", { name: /Ver el original/ }).some((a) => a.getAttribute("href") === ALERTAS.citas["l-1"]?.enlace)).toBe(true)
  })

  it("los flancos juntan las cifras que no se sostienen, lo que dicen en contra y los temas donde otro propone", async () => {
    const pedidas = simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    await userEvent.click(await screen.findByRole("tab", { name: "Flancos" }))
    expect(await screen.findByRole("heading", { name: /Lo que dicen en contra \(1\)/ })).toBeInTheDocument()
    expect(screen.getByText("«Juicio sintético 2»")).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: /Temas donde otro propone y Actor A no/ })).toBeInTheDocument()
    expect(pedidas.some((u) => u.pathname === "/api/consistencia/actor_a")).toBe(true)
  })

  it("marcar una cita para revisión la guarda y la muestra «En revisión»", async () => {
    const pedidas = simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    const botones = await screen.findAllByRole("button", { name: /Marcar para revisión/ })
    await userEvent.click(botones[0] as HTMLElement)
    await userEvent.selectOptions(screen.getByLabelText("Por qué"), "cita_fuera_de_contexto")
    await userEvent.click(screen.getByRole("button", { name: "Marcar" }))
    expect(await screen.findByText("En revisión")).toBeInTheDocument()
    expect(pedidas.some((u) => u.pathname === "/api/entorno/marcas")).toBe(true)
  })

  it("sin campaña activa no ofrece marcar", async () => {
    simular()
    render(<Entorno api={crearCliente()} campanaId={null} candidato="actor_a" />)
    await screen.findByRole("heading", { name: "Lo que dicen de Actor A" })
    expect(screen.queryByRole("button", { name: /Marcar para revisión/ })).toBeNull()
  })
})

describe("UI-08: modo lectura", () => {
  it("se abre con ?modo=lectura, lee todo en una petición y esconde los controles del operador", async () => {
    window.history.replaceState(null, "", "/entorno?modo=lectura")
    const pedidas = simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    expect(await screen.findByRole("heading", { name: "Lo que se movió, en sus palabras" })).toBeInTheDocument()
    expect(screen.getByText("«Frase con sustancia»")).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "1 de 2 juicios en prensa te favorecen" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: /Empleados de sus empresas: lo has dicho de 2 formas/i })).toBeInTheDocument()
    expect(screen.getByText("Agua")).toBeInTheDocument() // donde te ganan la propuesta
    expect(screen.getByText(/no una encuesta/)).toBeInTheDocument() // R10 en el pie
    expect(screen.queryByRole("button", { name: /Marcar para revisión/ })).toBeNull()
    expect(screen.queryByRole("tab")).toBeNull()
    expect(pedidas.filter((u) => u.pathname.startsWith("/api/entorno/")).map((u) => u.pathname)).toEqual(["/api/entorno/lectura"])
  })

  it("el interruptor vuelve a la pantalla completa y lo guarda en la dirección", async () => {
    window.history.replaceState(null, "", "/entorno?modo=lectura")
    simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    await screen.findByRole("heading", { name: "Lo que se movió, en sus palabras" })
    await userEvent.click(screen.getByRole("button", { name: "Pantalla completa" }))
    expect(await screen.findByRole("heading", { name: "Lo que dicen de Actor A" })).toBeInTheDocument()
    expect(window.location.search).toBe("")
  })
})

describe("UI-08: toda la conversación", () => {
  it("alertas con absolutos, temas con el candidato primero y filtro, narrativas con su cambio", async () => {
    window.history.replaceState(null, "", "/entorno?vista=conversacion&seccion=alertas")
    simular()
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    expect(await screen.findByRole("heading", { name: "Lo que se disparó esta semana" })).toBeInTheDocument()
    expect(screen.getAllByText(/Lo que dicen de Actor A: 6 afirmaciones en la semana/).length).toBeGreaterThan(0)
    expect(screen.getAllByText("4× su promedio")).toHaveLength(ALERTAS.alertas.length)
    expect(screen.getByText(/Medio propio aparte: Medio P/)).toBeInTheDocument()
    expect(screen.queryByLabelText("Periodo")).toBeNull() // la alerta usa su semana cerrada

    await userEvent.click(screen.getByRole("tab", { name: "Temas" }))
    const matriz = await screen.findByRole("table", { name: /por tema y contendiente/ })
    const encabezados = within(matriz).getAllByRole("columnheader").map((c) => c.textContent)
    expect(encabezados[1]).toMatch(/^Actor A/)
    expect(screen.getByText(TEMAS.comparabilidad.texto, { exact: false })).toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText("Etiqueta"), "vacio")
    expect(within(screen.getByRole("table", { name: /por tema y contendiente/ })).getAllByRole("row")).toHaveLength(
      TEMAS.filas.filter((f) => f.etiquetas.includes("vacio")).length + 1,
    )

    await userEvent.click(screen.getByRole("tab", { name: "Narrativas" }))
    expect(await screen.findByText("1 más")).toBeInTheDocument()
    expect(screen.getByText("Más pozos")).toBeInTheDocument()
    expect(screen.getByLabelText("Municipio")).toBeInTheDocument()

    await userEvent.click(screen.getByRole("tab", { name: "Volumen" }))
    expect(await screen.findByRole("heading", { name: `Picos de volumen (${VOLUMEN.picos.length})` })).toBeInTheDocument()
    expect(screen.getByText(/Conteo automático de notas, no es una encuesta/)).toBeInTheDocument()
    expect(screen.queryByLabelText("Periodo")).toBeNull() // el volumen usa sus propias semanas
  })
})

describe("UI-01: panorama general", () => {
  it("dice qué requiere atención, con absolutos y accesos directos", async () => {
    const hoy = new Date()
    simular(hoy)
    const navegar = vi.fn()
    render(<Panorama api={crearCliente()} hayCampana navegar={navegar} />)
    const b = bandeja(hoy)
    expect(screen.getByRole("heading", { name: "¿Qué necesita tu atención hoy?" })).toBeInTheDocument()
    expect(await screen.findByRole("link", { name: `${b.conteos.borrador} hallazgos en borrador` })).toHaveAttribute("href", "/hallazgos")
    expect(screen.getByRole("link", { name: "1 caduca en 7 días" })).toHaveAttribute("href", "/hallazgos")
    expect(screen.getByText("Caduca en 3 días")).toBeInTheDocument()
    expect(screen.getByText("Hallazgo sintético que caduca pronto.")).toBeInTheDocument()
    expect(screen.queryByText("Hallazgo sintético con tiempo.")).toBeNull()
    expect(await screen.findByRole("link", { name: `${ALERTAS.alertas.length} alertas esta semana` })).toBeInTheDocument()
    expect(screen.getByText(/Lo que dicen de Actor A: 6 afirmaciones/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole("link", { name: "Ver todas las alertas" }))
    expect(navegar).toHaveBeenCalledWith("/entorno?vista=conversacion&seccion=alertas")
    expect(within(screen.getByRole("navigation", { name: "Accesos directos" })).getAllByRole("link")).toHaveLength(3)
    expect(screen.getByText(/^Actualizado a las /)).toBeInTheDocument()
  })

  it("sin hallazgos por caducar dice algo útil y deja la acción de revisar", async () => {
    simular(new Date(), true)
    render(<Panorama api={crearCliente()} hayCampana navegar={vi.fn()} />)
    expect(await screen.findByText(/Nada caduca esta semana/)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Revisar en la bandeja" })).toHaveAttribute("href", "/hallazgos")
  })

  it("sin campaña activa lo pide y no lee hallazgos ni alertas", async () => {
    const pedidas = simular()
    render(<Panorama api={crearCliente()} hayCampana={false} navegar={vi.fn()} />)
    expect(screen.getByText(/Elige una campaña activa/)).toBeInTheDocument()
    await screen.findByRole("navigation", { name: "Accesos directos" })
    expect(pedidas.some((u) => u.pathname === "/api/hallazgos" || u.pathname === "/api/entorno/alertas")).toBe(false)
  })
})

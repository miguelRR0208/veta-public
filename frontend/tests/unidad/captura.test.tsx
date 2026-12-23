import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { Captura } from "../../src/captura/Captura"
import { coberturaDeCita, normalizar, porcentaje } from "../../src/captura/coincidencia"

// Datos sintéticos: ningún actor, medio, municipio ni frase sale de la campaña real.
const P1 = "El aspirante dijo que construirá una presa en el municipio."
const P2 = "Vecinos se quejaron de la falta de agua."
const NOMBRE = "Ana Pérez Luna"

const opcion = (clave: string, nombre: string, grupo: string | null = null) => ({ clave, nombre, grupo })
const OPCIONES = {
  actores: [opcion("actor_a", "Actor A", "contendiente"), opcion("actor_b", "Actor B", "contendiente")],
  temas: [opcion("agua", "Agua", "Agua"), opcion("seguridad", "Seguridad", "Seguridad")],
  blancos: [opcion("gobierno_estatal", "Gobierno estatal", "gobierno")],
  formas: [opcion("cita_directa", "Cita directa"), opcion("parafrasis", "Paráfrasis")],
  tipos: [opcion("propuesta", "Propuesta"), opcion("ataque", "Ataque")],
  concreciones: [opcion("idea_general", "Idea general"), opcion("propuesta", "Propuesta")],
  confianzas: [opcion("alta", "Alta"), opcion("na", "No aplica")],
  tipos_senal: [opcion("queja", "Queja"), opcion("peticion", "Petición")],
  formulada_por: [opcion("ciudadania", "Ciudadanía"), opcion("no_se_sabe", "No se sabe")],
  asuntos: [opcion("Falta de agua", "Falta de agua", "agua"), opcion("Robos en la colonia", "Robos en la colonia", "seguridad")],
  tonos_percepcion: [opcion("favorable", "Favorable"), opcion("desfavorable", "Desfavorable")],
  quien_percepcion: [opcion("ciudadania", "Ciudadanía"), opcion("medio", "Medio")],
  sectores: [opcion("jovenes", "Jóvenes"), opcion("mujeres", "Mujeres")],
  municipios: [
    { cvegeo: "32010", nombre: "Municipio Uno" },
    { cvegeo: "32056", nombre: "Municipio Dos" },
  ],
  umbral_cita: 0.9,
}
const LOTE = {
  lote_id: "prensa-2026-0001",
  tipo: "prensa",
  estado: "pendiente",
  palabras: 20,
  documentos: 1,
  pendientes: 1,
  afirmaciones: 0,
  senales: 0,
  creado_en: "2026-11-09",
}
const documento = (extra: Record<string, unknown> = {}) => ({
  doc_id: "p-1",
  orden: 1,
  estado: "pendiente",
  solo_titular: false,
  tipo: "prensa",
  titulo: "Titular uno",
  fecha: "2026-11-02",
  fecha_dudosa: false,
  url: "https://medio.example/p-1",
  medio: "Medio P",
  medio_propio: true,
  palabras: 20,
  fragmentos: [
    { localizador: "titular", texto: "Titular uno", dudoso: false },
    { localizador: "§1", texto: P1, dudoso: false },
    { localizador: "§2", texto: `${P2} Lo dijo ${NOMBRE}.`, dudoso: false },
  ],
  marcas: [],
  afirmaciones: [],
  senales: [],
  percepciones: [],
  ...extra,
})

let respuestas: Record<string, (r: Request) => Response | Promise<Response>> = {}
let enviados: { ruta: string; cuerpo: unknown }[] = []

beforeEach(() => {
  enviados = []
  window.history.replaceState(null, "", "/captura")
  respuestas = {
    "GET /api/captura/lotes": () => Response.json([LOTE]),
    "GET /api/captura/opciones": () => Response.json(OPCIONES),
    "GET /api/captura/lotes/prensa-2026-0001": () => Response.json({ lote: LOTE, documentos: [documento()] }),
  }
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const peticion = entrada instanceof Request ? entrada : new Request(String(entrada))
      const url = new URL(peticion.url, "http://localhost")
      const clave = `${peticion.method} ${decodeURIComponent(url.pathname)}`
      if (peticion.method === "POST") {
        const texto = await peticion.clone().text()
        enviados.push({ ruta: decodeURIComponent(url.pathname), cuerpo: texto ? JSON.parse(texto) : null })
      }
      return (await respuestas[clave]?.(peticion)) ?? new Response("{}", { status: 404 })
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("coincidencia de una cita (mismo cálculo que el servidor)", () => {
  it("ignora acentos, signos y mayúsculas", () => {
    expect(normalizar("¡Construirá, UNA presa!")).toBe("construira una presa")
    expect(coberturaDeCita("construirá una presa", P1)).toBe(1)
  })
  it("cuenta la fracción de palabras de la cita que están en el fragmento", () => {
    const cita = "construirá dos presas nuevas"
    const palabras = normalizar(cita).split(" ")
    const presentes = palabras.filter((p) => normalizar(P1).split(" ").includes(p)).length
    expect(coberturaDeCita(cita, P1)).toBe(presentes / palabras.length)
    expect(coberturaDeCita("", P1)).toBe(0)
    expect(porcentaje(2 / 3)).toBe(67)
  })
})

const montar = () => render(<Captura api={crearCliente()} navegar={(r) => window.history.pushState(null, "", r)} />)

describe("Captura del discurso (UI-11 en la SPA)", () => {
  it("lista los lotes con su avance y arma lotes nuevos", async () => {
    respuestas["POST /api/captura/lotes/armar"] = () =>
      Response.json({ lotes: [], avisos: ["p-9: sin medio en el catálogo (clasifícalo para que entre a un lote)"] })
    montar()
    const lote = await screen.findByRole("button", { name: /prensa-2026-0001/ })
    expect(lote).toHaveTextContent("0 de 1 documento leído")
    await userEvent.click(screen.getByRole("button", { name: "Armar lotes con lo nuevo" }))
    expect(await screen.findByText("No hay notas nuevas para armar un lote.")).toBeInTheDocument()
    expect(screen.getByText(/p-9: sin medio/)).toBeInTheDocument()
  })

  it("agrupa los lotes en curso y pliega los terminados, con barra de avance y mini cifras", async () => {
    const terminado = { ...LOTE, lote_id: "prensa-2026-0000", estado: "revisado", pendientes: 0, afirmaciones: 3, senales: 1 }
    respuestas["GET /api/captura/lotes"] = () => Response.json([LOTE, terminado])
    montar()
    expect(await screen.findByRole("heading", { name: "Lotes por leer" })).toBeInTheDocument()
    expect(screen.getByText("¿Cómo funciona?")).toBeInTheDocument()
    const enCurso = screen.getByRole("list", { name: "Lotes de captura" })
    expect(within(enCurso).getByRole("button", { name: /prensa-2026-0001/ })).toHaveTextContent("0 %")
    expect(within(enCurso).getByRole("progressbar", { name: "Documentos leídos" })).toHaveAttribute("aria-valuenow", "0")
    expect(screen.getByText("Terminados (1)")).toBeInTheDocument()
    const hechos = screen.getByRole("list", { name: "Lotes terminados", hidden: true })
    expect(within(hechos).getByRole("button", { name: /prensa-2026-0000/, hidden: true })).toHaveTextContent("100 %")
  })

  it("abre el lote con el texto numerado, el medio propio marcado y el formulario", async () => {
    window.history.replaceState(null, "", "/captura?lote=prensa-2026-0001")
    montar()
    expect(await screen.findByRole("heading", { name: "prensa-2026-0001" })).toBeInTheDocument()
    const texto = screen.getByRole("article", { name: "Texto del documento" })
    expect(within(texto).getByText(/Medio propio/)).toBeInTheDocument()
    expect(within(texto).getByText(/Fecha de publicación/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Terminar lote" })).toBeDisabled()
    expect(screen.getByRole("progressbar", { name: "Documentos leídos" })).toHaveAttribute("aria-valuenow", "0")
    expect(screen.queryByText(/^LOTE /)).toBeNull()
  })

  it("muestra la coincidencia mientras se escribe y manda la afirmación completa", async () => {
    window.history.replaceState(null, "", "/captura?lote=prensa-2026-0001")
    respuestas["POST /api/captura/lotes/prensa-2026-0001/documentos/p-1/afirmaciones"] = () =>
      Response.json({
        afirmacion: {
          afirmacion_id: "prensa-2026-0001-001",
          actor: "actor_a",
          localizador: "§1",
          forma: "cita_directa",
          texto: "construirá dos presas",
          tema: "agua",
          tipo: "propuesta",
          concrecion: "propuesta",
          estado_verificacion: "por_verificar_fuente",
          coincidencia: 0.667,
          municipios: ["32010"],
          blancos: [],
          mencionados: [],
          propuestos: [],
          avisos: ["La cita coincide 67 % con el fragmento §1: se guarda por verificar."],
        },
        documento: documento({ estado: "capturado" }),
      })
    montar()
    await screen.findByRole("heading", { name: "prensa-2026-0001" })
    const formulario = screen.getByRole("complementary", { name: "Formulario de captura" })
    const f = within(formulario)
    await userEvent.selectOptions(f.getByLabelText("Actor que lo dice"), "actor_a")
    await userEvent.selectOptions(f.getByLabelText("Fragmento"), "§1")
    await userEvent.type(f.getByLabelText(/Cita \(textual/), "construirá dos presas")
    const esperado = porcentaje(coberturaDeCita("construirá dos presas", P1))
    expect(f.getByRole("status")).toHaveTextContent(`Coincide ${esperado} % con §1: se guardará por verificar`)
    await userEvent.selectOptions(f.getByLabelText("Tema"), "agua")
    await userEvent.selectOptions(f.getByLabelText("Tipo"), "propuesta")
    await userEvent.selectOptions(f.getByLabelText("Concreción"), "propuesta")
    await userEvent.selectOptions(f.getByLabelText("Agregar a Municipios"), "32010")
    await userEvent.type(f.getByLabelText("Proponer otro valor para Actores mencionados"), "Dirigente X")
    await userEvent.click(f.getAllByRole("button", { name: "Proponer" })[0]!)
    await userEvent.selectOptions(f.getByLabelText("Agregar a Sectores a los que se dirige (opcional)"), "jovenes")
    await userEvent.click(f.getByRole("button", { name: "Guardar afirmación" }))

    expect(await f.findByText("Guardada prensa-2026-0001-001.")).toBeInTheDocument()
    expect(enviados[0]?.cuerpo).toMatchObject({
      actor: "actor_a",
      localizador: "§1",
      forma: "cita_directa",
      texto: "construirá dos presas",
      tema: "agua",
      municipios: ["32010"],
      actores_mencionados: ["Dirigente X"],
      sectores: ["jovenes"],
      hablante_confianza: null,
    })
  })

  it("muestra todos los errores del servidor", async () => {
    window.history.replaceState(null, "", "/captura?lote=prensa-2026-0001")
    respuestas["POST /api/captura/lotes/prensa-2026-0001/documentos/p-1/senales"] = () =>
      Response.json({ detail: "Revisa lo capturado", errores: ["tema: «x» no está en el catálogo de temas"] }, { status: 422 })
    montar()
    await screen.findByRole("heading", { name: "prensa-2026-0001" })
    await userEvent.click(screen.getByRole("tab", { name: "Señal ciudadana" }))
    const f = within(screen.getByRole("complementary", { name: "Formulario de captura" }))
    await userEvent.click(f.getByRole("radio", { name: "Queja" }))
    await userEvent.selectOptions(f.getByLabelText("Tema"), "agua")
    await userEvent.type(f.getByLabelText(/^Asunto/), "Falta de agua")
    await userEvent.selectOptions(f.getByLabelText("Agregar a Municipios de la señal"), "32056")
    await userEvent.click(f.getByRole("button", { name: "Guardar señal" }))
    const alerta = await f.findByRole("alert")
    expect(alerta).toHaveTextContent("Revisa lo capturado")
    expect(alerta).toHaveTextContent("tema: «x» no está en el catálogo de temas")
    expect(enviados[0]?.cuerpo).toEqual({
      tipo: "queja",
      tema: "agua",
      municipios: ["32056"],
      formulada_por: "no_se_sabe",
      localizador: null,
      asunto: "Falta de agua",
    })
  })

  it("sugiere los asuntos del tema elegido y guarda una percepción con su cita", async () => {
    window.history.replaceState(null, "", "/captura?lote=prensa-2026-0001")
    const guardada = {
      percepcion_id: 7,
      localizador: "§2",
      cvegeo: null,
      sobre: "gobierno_estatal",
      tono: "desfavorable",
      quien: "ciudadania",
      tema: "agua",
      asunto: "Falta de agua",
      cita: "Vecinos se quejaron de la falta de agua",
      cita_coincide: true,
    }
    respuestas["POST /api/captura/lotes/prensa-2026-0001/documentos/p-1/percepciones"] = () =>
      Response.json({
        percepcion_id: 7,
        avisos: [],
        documento: documento({ estado: "capturado", percepciones: [guardada] }),
      })
    montar()
    await screen.findByRole("heading", { name: "prensa-2026-0001" })
    await userEvent.click(screen.getByRole("tab", { name: "Percepción" }))
    const f = within(screen.getByRole("complementary", { name: "Formulario de captura" }))
    await userEvent.selectOptions(f.getByLabelText("Sobre quién o qué"), "gobierno_estatal")
    await userEvent.click(f.getByRole("radio", { name: "Desfavorable" }))
    await userEvent.selectOptions(f.getByLabelText("Quién lo dice"), "ciudadania")
    await userEvent.selectOptions(f.getByLabelText("Tema"), "agua")
    const sugeridos = Array.from(document.querySelectorAll("#cap-asuntos-percepcion option")).map((o) => o.getAttribute("value"))
    expect(sugeridos).toEqual(["Falta de agua"])
    await userEvent.type(f.getByLabelText(/^Asunto/), "Falta de agua")
    await userEvent.selectOptions(f.getByLabelText("Fragmento"), "§2")
    await userEvent.type(f.getByLabelText("Cita del fragmento"), "Vecinos se quejaron de la falta de agua")
    expect(await f.findByText(/✓ Coincide 100 % con §2/)).toBeInTheDocument()
    await userEvent.click(f.getByRole("button", { name: "Guardar percepción" }))
    expect(await f.findByText("Percepción guardada.")).toBeInTheDocument()
    expect(enviados[0]?.cuerpo).toEqual({
      localizador: "§2",
      municipio: null,
      sobre: "gobierno_estatal",
      tono: "desfavorable",
      quien: "ciudadania",
      tema: "agua",
      asunto: "Falta de agua",
      cita: "Vecinos se quejaron de la falta de agua",
    })
    expect(f.getByRole("button", { name: "Quitar percepción" })).toBeInTheDocument()
  })

  it("con nombres marcados, pide resolverlos antes de capturar y manda solo la decisión", async () => {
    window.history.replaceState(null, "", "/captura?lote=prensa-2026-0001")
    const inicio = `${P2} Lo dijo `.length
    const marca = { localizador: "§2", inicio, fin: inicio + NOMBRE.length }
    respuestas["GET /api/captura/lotes/prensa-2026-0001"] = () =>
      Response.json({ lote: LOTE, documentos: [documento({ marcas: [marca] })] })
    respuestas["POST /api/captura/lotes/prensa-2026-0001/documentos/p-1/anonimizacion"] = () => Response.json(documento())
    montar()
    await screen.findByRole("heading", { name: "prensa-2026-0001" })
    expect(screen.getByText("Resuelve primero los nombres marcados.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Guardar afirmación" })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Persona del público" }))
    expect(enviados[0]?.cuerpo).toEqual({ ...marca, decision: "persona" })
    expect(await screen.findByRole("button", { name: "Guardar afirmación" })).toBeInTheDocument()
  })
})

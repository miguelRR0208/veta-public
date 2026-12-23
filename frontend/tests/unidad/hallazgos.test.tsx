import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { Bandeja } from "../../src/hallazgos/Bandeja"
import { ayudaTipo, coincide, ORDEN_TIPOS, rotuloConfianza, rotuloOrigen, rotuloTipo, tituloCorto } from "../../src/hallazgos/rotulos"
import { agruparTarjetas, bandaDe, cuerpoDe, subgrupoDe } from "../../src/hallazgos/tarjetas"

// Datos sintéticos: ninguna oración, actor ni cifra sale de la campaña real.
const resumen = (id: string, extra: Record<string, unknown> = {}) => ({
  hallazgo_id: id,
  fecha: "2026-11-01",
  oracion: `Oración del hallazgo ${id}.`,
  tipo: "extremo_estatal",
  confianza: "alta",
  estado: "borrador",
  origen: "regla",
  regla: "extremo_estatal",
  caducidad: "2027-05-01",
  caducado: false,
  motivo_caducidad: null,
  comparable: null,
  marcas: [],
  reemplaza: null,
  reemplazado_por: null,
  revisado_en: null,
  exportable: false,
  datos: {},
  atencion: null,
  atencion_en: null,
  atencion_detalle: {},
  ...extra,
})

const hoy = (dias: number) => {
  const d = new Date()
  d.setDate(d.getDate() - dias)
  return d.toISOString().slice(0, 10)
}

const BORRADORES = [
  resumen("r-00001", {
    fecha: hoy(2),
    datos: { unidad: "%", estatal: 10, municipios: [{ cvegeo: "32010", municipio: "Municipio Uno", valor: 12.5, lugar: 1 }] },
  }),
  resumen("r-00002", { confianza: "media", fecha: hoy(40) }),
  resumen("r-00003", { tipo: "tema_disputado", regla: "tema_disputado", comparable: false, confianza: "baja" }),
]
const REVISADOS = [
  resumen("r-00010", { estado: "revisado", exportable: true }),
  resumen("p-00011", { estado: "revisado", exportable: true, origen: "persona" }),
]
const CADUCADO = resumen("r-00000", { caducado: true, motivo_caducidad: "reemplazado" })
const CONTEOS = { borrador: BORRADORES.length, revisado: REVISADOS.length, descartado: 0, caducados: 1 }

const DETALLES: Record<string, Record<string, unknown>> = {
  "r-00001": {
    ...resumen("r-00001"),
    base_calculo: "Lugares entre 58 municipios con dato en 2020 (Fuente A).",
    evento_caducidad: "Llega un valor más reciente del indicador",
    evidencia: [{ tipo: "indicador_valor", clave: "77", referencia_id: 77 }],
    actores: [],
    temas: [],
    municipios: ["32010"],
    rastro: [{ hallazgo_id: "r-00000", fecha: "2026-10-01", origen: "regla", motivo_caducidad: "reemplazado" }],
  },
  "r-00003": {
    ...BORRADORES[2],
    base_calculo: "Actor A: 2 documentos; Actor B: 30 documentos.",
    evento_caducidad: "Llega un paquete nuevo del discurso",
    evidencia: [{ tipo: "afirmacion", clave: "lote_001-001", referencia_id: 5 }],
    actores: [{ clave: "actor_a", nombre: "Actor A" }],
    temas: [{ clave: "agua", nombre: "Agua y presas" }],
    municipios: [],
    rastro: [],
  },
  "r-00010": {
    ...REVISADOS[0],
    revisado_en: "2026-11-05T10:00:00-06:00",
    base_calculo: null,
    evento_caducidad: null,
    evidencia: [{ tipo: "indicador_valor", clave: "77", referencia_id: 77 }],
    actores: [],
    temas: [],
    municipios: [],
    rastro: [],
  },
}

// Los 14 tipos del dominio (hallazgos.dominio.hallazgo.TIPOS).
const TIPOS_DOMINIO = [
  "oportunidad", "riesgo", "contraste", "tema_vacio", "tema_exclusivo", "tema_disputado", "inconsistencia", "alerta",
  "cifra_titular", "extremo_estatal", "cambio_fuerte", "ataque_nuevo", "prioritario_sin_atencion", "coincidencia_demanda",
  "cambio_de_cifra", "ataque_intensificado",
  // 9 dic 2026: escucha social
  "dolor_sin_voz", "dolor_persistente", "dolor_que_crece", "discurso_contra_demanda", "percepcion_por_emisor",
  "le_disputan_su_tema", "vacio_del_actor", "casas_no_coinciden", "tendencia_misma_casa",
]

const DATO = {
  territorio: { cvegeo: "32010", nombre: "Municipio Uno", nivel: "municipio", padre: "32", area_km2: "10.0", cabecera: null, localidades: 3 },
  cifra: {
    dato_id: 77,
    indicador: { clave: "I-900.X", nombre: "Indicador de prueba", definicion: "Definición", sentido: "neutro", unidad: "porcentaje", denominador: null },
    valor: "12.5",
    valor_estatal: "10.0",
    diferencia_estatal: "2.5",
    lugar_estatal: 1,
    total_lugares: 58,
    marcas: [{ clave: "estimado", nombre: "Estimado" }],
    distribucion: [],
    periodo: "2020",
    periodo_anterior: null,
    valor_anterior: null,
    cambio: null,
    fuente: "Fuente A",
    fecha_corte: "2020-03-15",
    cv: "8.2",
    limite_inferior: null,
    limite_superior: null,
    nota_metodologia: null,
    metodologia_version: "1",
  },
  fuente: { clave: "fa", institucion: "Institución A", siglas: "IA", licencia: "Libre", atribucion: "IA" },
  archivo: null,
  metodologia: { version: "1", nota: null },
}

let peticiones: Request[] = []

beforeEach(() => {
  peticiones = []
  document.cookie = "csrftoken=token-de-prueba; path=/"
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const peticion = entrada instanceof Request ? entrada : new Request(String(entrada))
      peticiones.push(peticion)
      const url = new URL(peticion.url, "http://localhost")
      if (url.pathname === "/api/hallazgos") {
        const estado = url.searchParams.get("estado")
        const todos = url.searchParams.get("vigencia") === "todos"
        const lista = estado === "revisado" ? REVISADOS : estado === "descartado" ? [] : BORRADORES
        return Response.json({ conteos: CONTEOS, hallazgos: todos && estado === "borrador" ? [...lista, CADUCADO] : lista })
      }
      const accion = url.pathname.match(/^\/api\/hallazgos\/([^/]+)\/([a-z]+)$/)
      if (accion && peticion.method === "POST") {
        const base = DETALLES[accion[1] ?? ""] ?? DETALLES["r-00001"]
        return Response.json({ ...base, estado: accion[2] === "descartar" ? "descartado" : "revisado" })
      }
      const detalle = url.pathname.match(/^\/api\/hallazgos\/([^/]+)$/)
      if (detalle) {
        const d = DETALLES[detalle[1] ?? ""]
        return d ? Response.json(d) : new Response("{}", { status: 404 })
      }
      if (url.pathname === "/api/dato/77") return Response.json(DATO)
      return new Response("{}", { status: 404 })
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const tipos = () => screen.getByRole("navigation", { name: "Tipos de hallazgo" })

async function abrirTipo(user: ReturnType<typeof userEvent.setup>, nombre: string) {
  await screen.findByRole("tab", { name: /Borradores/ })
  await user.click(within(tipos()).getByRole("button", { name: new RegExp(`^${nombre}`) }))
}

const SUBGRUPO: Record<string, string> = { extremo_estatal: "Extremos estatales", tema_disputado: "Temas" }

const montar = (navegar = vi.fn(), hayCampana = true) =>
  render(<Bandeja api={crearCliente()} hayCampana={hayCampana} navegar={navegar} />)

const posts = () => peticiones.filter((p) => p.method === "POST").map((p) => new URL(p.url).pathname)

async function abrir(id: string, tipo = "extremo_estatal") {
  const user = userEvent.setup()
  await abrirTipo(user, SUBGRUPO[tipo] ?? tipo)
  const oracion = `Oración del hallazgo ${id}.`
  // La tarjeta (no «Lo más relevante hoy» de la portada, que también la enlaza).
  const botones = await screen.findAllByRole("button", { name: new RegExp(oracion.replace(".", "\\.")) })
  await user.click(botones.find((b) => b.classList.contains("hb-abrir")) ?? (botones[0] as HTMLElement))
  return { user, detalle: await screen.findByRole("article", { name: oracion }) }
}

describe("Bandeja de hallazgos (UI-10)", () => {
  it("pone una pestaña por estado y abre en la vista general: una fila por tipo con su conteo y sus nuevos", async () => {
    montar()
    for (const [estado, nombre] of [["borrador", "Borradores"], ["revisado", "Revisados"], ["descartado", "Descartados"]] as const) {
      expect(await screen.findByRole("tab", { name: `${nombre} (${CONTEOS[estado]})` })).toBeInTheDocument()
    }
    const discurso = screen.getByRole("region", { name: "Discurso" })
    expect(within(discurso).getByRole("button", { name: /^Temas/ })).toHaveTextContent("1 hallazgo")
    const territorio = screen.getByRole("region", { name: "Territorio" })
    const extremos = within(territorio).getByRole("button", { name: /^Extremos estatales/ })
    expect(within(extremos).getByText("hallazgos", { exact: false })).toHaveTextContent("2 hallazgos")
    expect(within(extremos).getByText("1 nuevos")).toBeInTheDocument()
    // La portada: las cifras de la pestaña y lo más relevante (lo nuevo, lo más fuerte de cada tipo).
    expect(screen.getByRole("heading", { name: "¿Qué cambió y qué falta revisar?" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: /Lo más relevante hoy/ })).toBeInTheDocument()
    // Cerrada por defecto: ninguna tarjeta todavía.
    expect(screen.queryAllByRole("listitem").filter((li) => li.classList.contains("hb-hal"))).toHaveLength(0)
  })

  it("el panel de tipos agrupa por familia y abre un tipo con sus bandas de antigüedad y la pieza de su regla", async () => {
    const user = userEvent.setup()
    montar()
    await abrirTipo(user, "Extremos estatales")
    const grupo = screen.getByRole("region", { name: "Extremos estatales (2)" })
    expect(within(grupo).getByRole("region", { name: "Extremos estatales: Nuevo" })).toBeInTheDocument()
    expect(within(grupo).getByRole("region", { name: "Extremos estatales: Con más tiempo" })).toBeInTheDocument()
    // La pieza del extremo: el municipio con su lugar y su valor, y el valor estatal.
    expect(within(grupo).getByText("Municipio Uno")).toBeInTheDocument()
    expect(within(grupo).getByRole("heading", { name: "Valor estatal" })).toBeInTheDocument()
    await user.click(screen.getAllByRole("button", { name: "Volver a la vista general" })[0] as HTMLElement)
    expect(screen.getByRole("region", { name: "Territorio" })).toBeInTheDocument()
  })

  it("los caducados se ocultan y el interruptor los trae", async () => {
    const user = userEvent.setup()
    montar()
    await abrirTipo(user, "Extremos estatales")
    expect(screen.queryByText(CADUCADO.oracion)).not.toBeInTheDocument()
    await user.click(screen.getByRole("checkbox", { name: "Mostrar caducados" }))
    expect(await screen.findByText(CADUCADO.oracion)).toBeInTheDocument()
    expect(peticiones.some((p) => new URL(p.url).searchParams.get("vigencia") === "todos")).toBe(true)
  })

  it("el detalle dice la regla, el origen, la confianza y la caducidad; la base y los reemplazos van plegados", async () => {
    montar()
    const { detalle } = await abrir("r-00001")
    const d = DETALLES["r-00001"] as { regla: string; origen: string; confianza: string; base_calculo: string }
    expect(within(detalle).getByText(`${rotuloTipo(d.regla)} (${d.regla})`)).toBeInTheDocument()
    expect(within(detalle).getByText(rotuloOrigen(d.origen))).toBeInTheDocument()
    expect(within(detalle).getByText(rotuloConfianza(d.confianza))).toBeInTheDocument()
    const base = within(detalle).getByText("Base de cálculo").closest("details")
    expect(base).not.toHaveAttribute("open")
    expect(within(detalle).getByText("Reemplazos").closest("details")).not.toHaveAttribute("open")
    expect(within(detalle).getByRole("button", { name: /Ver evidencia/ })).toBeInTheDocument()
  })

  it("muestra la confianza y la comparabilidad de un hallazgo del discurso", async () => {
    montar()
    const { detalle } = await abrir("r-00003", "tema_disputado")
    expect(within(detalle).getByText(rotuloConfianza("baja"))).toBeInTheDocument()
    expect(within(detalle).getByText("Bases no comparables")).toBeInTheDocument()
  })

  it("revisar, descartar y reemplazar piden confirmación (C-40)", async () => {
    montar()
    const { user, detalle } = await abrir("r-00001")
    await user.click(within(detalle).getByRole("button", { name: "Revisar" }))
    const revisar = await screen.findByRole("alertdialog", { name: "¿Marcar como revisado?" })
    expect(posts()).not.toContain("/api/hallazgos/r-00001/revisar")
    await user.click(within(revisar).getByRole("button", { name: "Marcar como revisado" }))
    await waitFor(() => expect(posts()).toContain("/api/hallazgos/r-00001/revisar"))
    const csrf = peticiones.find((p) => p.method === "POST")?.headers.get("X-CSRFToken")
    expect(csrf).toBe("token-de-prueba")

    const actual = await screen.findByRole("article", { name: "Oración del hallazgo r-00001." })
    await user.click(within(actual).getByRole("button", { name: "Descartar" }))
    const confirmar = await screen.findByRole("alertdialog")
    expect(posts()).not.toContain("/api/hallazgos/r-00001/descartar")
    await user.click(within(confirmar).getByRole("button", { name: "Descartar" }))
    await waitFor(() => expect(posts()).toContain("/api/hallazgos/r-00001/descartar"))
  })

  it("corregir manda la oración nueva con la misma evidencia", async () => {
    montar()
    const { user, detalle } = await abrir("r-00001")
    await user.click(within(detalle).getByRole("button", { name: "Corregir" }))
    const campo = within(detalle).getByRole("textbox", { name: "Oración" })
    await user.clear(campo)
    await user.type(campo, "Otra redacción.")
    await user.click(within(detalle).getByRole("button", { name: "Guardar corrección" }))
    await waitFor(() => expect(posts()).toContain("/api/hallazgos/r-00001/corregir"))
    const cuerpo = await peticiones.find((p) => p.url.endsWith("/corregir"))?.clone().json()
    expect(cuerpo).toMatchObject({ oracion: "Otra redacción." })
  })

  it("la evidencia de datos se abre en el visor con el valor, el CV, la fuente y «Ver en la ficha»", async () => {
    const navegar = vi.fn()
    montar(navegar)
    const { user, detalle } = await abrir("r-00001")
    await user.click(within(detalle).getByRole("button", { name: /Ver evidencia/ }))
    const visor = await screen.findByRole("dialog", { name: DATO.cifra.indicador.nombre })
    expect(await within(visor).findByText(DATO.territorio.nombre)).toBeInTheDocument()
    expect(within(visor).getByText("CV")).toBeInTheDocument()
    expect(within(visor).getByText(new RegExp(DATO.fuente.institucion))).toBeInTheDocument()
    await user.click(within(visor).getByRole("button", { name: "Ver en la ficha" }))
    expect(navegar).toHaveBeenCalledWith(`/territorial?ficha=${DATO.territorio.cvegeo}`)
  })

  it("«Exportar revisados» abre la exportación con los que estén marcados", async () => {
    const navegar = vi.fn()
    const user = userEvent.setup()
    montar(navegar)
    await user.click(await screen.findByRole("tab", { name: /Revisados/ }))
    await abrirTipo(user, "Extremos estatales")
    const primero = REVISADOS[0]?.hallazgo_id ?? ""
    await user.click(await screen.findByRole("checkbox", { name: `Marcar ${primero} para exportar` }))
    await user.click(screen.getByRole("button", { name: "Exportar revisados" }))
    expect(navegar).toHaveBeenCalledWith(`/entregables?tipo=hallazgos&hallazgos=${primero}`)
  })

  it("los 25 tipos tienen rótulo, lugar en el orden y ayuda", () => {
    expect([...ORDEN_TIPOS].sort()).toEqual([...TIPOS_DOMINIO].sort())
    for (const tipo of TIPOS_DOMINIO) {
      expect(rotuloTipo(tipo), tipo).not.toBe(tipo.replaceAll("_", " "))
      expect(ayudaTipo(tipo).length, tipo).toBeGreaterThan(20)
    }
    expect(rotuloTipo("ataque_nuevo")).toBe("Ataque nuevo")
    expect(rotuloTipo("prioritario_sin_atencion")).toBe("Prioritario sin atención")
    expect(rotuloTipo("coincidencia_demanda")).toBe("Coincidencia de demanda")
    expect(rotuloTipo("cambio_de_cifra")).toBe("La cifra cambió con el tiempo")
    // Una clave fuera del catálogo se muestra sin guiones y no tiene ayuda.
    expect(rotuloTipo("tipo_nuevo")).toBe("tipo nuevo")
    expect(ayudaTipo("tipo_nuevo")).toBe("")
  })

  it("el buscador filtra por texto, tipo, clave y confianza sin pedir nada a la API", async () => {
    const user = userEvent.setup()
    montar()
    const buscar = await screen.findByRole("searchbox", { name: "Buscar por texto, tipo o clave" })
    await screen.findByRole("region", { name: "Territorio" })
    const antes = peticiones.length
    const tarjetas = () => document.querySelectorAll(".hb-hal")

    // Al buscar, la vista general se abre en los tipos que coinciden.
    await user.type(buscar, "r-00003")
    expect(tarjetas()).toHaveLength(1)
    expect(screen.getByRole("region", { name: "Temas (1)" })).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: /Extremos estatales \(/ })).not.toBeInTheDocument()
    expect(screen.getByText("Coinciden 1 de 3 en esta pestaña.")).toBeInTheDocument()

    // Por el rótulo del tipo, sin acentos ni mayúsculas.
    await user.clear(buscar)
    await user.type(buscar, "EXTREMO estado")
    expect(screen.getByRole("region", { name: "Extremos estatales (2)" })).toBeInTheDocument()
    expect(tarjetas()).toHaveLength(2)

    // Texto y confianza se combinan.
    await user.selectOptions(screen.getByRole("combobox", { name: "Filtrar por confianza" }), "media")
    expect(screen.getByRole("region", { name: "Extremos estatales (1)" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /Oración del hallazgo r-00002\./ })).toBeInTheDocument()

    await user.clear(buscar)
    await user.type(buscar, "no existe")
    expect(screen.getByText("Ningún hallazgo de esta pestaña coincide con la búsqueda.")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Quitar filtros" }))
    expect(screen.getByRole("region", { name: "Territorio" })).toBeInTheDocument()
    expect(peticiones).toHaveLength(antes)
  })

  it("coincide() busca también en el sujeto cuando el hallazgo lo trae", () => {
    const base = { hallazgo_id: "r-00003", oracion: "Oración del hallazgo r-00003.", tipo: "tema_disputado", confianza: "baja" }
    const h = { ...base, actores: [{ nombre: "Actor A" }], temas: [{ nombre: "Agua y presas" }], municipios: ["32010"] }
    expect(coincide(h, "actor a", "")).toBe(true)
    expect(coincide(h, "presas disputado", "baja")).toBe(true)
    expect(coincide(h, "32010", "")).toBe(true)
    expect(coincide(h, "presas", "alta")).toBe(false)
    expect(coincide(base, "actor a", "")).toBe(false)
  })

  it("el título corto es el tipo y su sujeto, con la oración completa debajo", async () => {
    expect(tituloCorto({ tipo: "extremo_estatal" })).toBe("Extremo en el estado")
    expect(tituloCorto({ tipo: "tema_disputado", actores: [{ nombre: "Actor A" }], temas: [{ nombre: "Agua y presas" }] })).toBe(
      "Tema disputado: Actor A, Agua y presas",
    )
    montar()
    const { detalle } = await abrir("r-00003", "tema_disputado")
    expect(within(detalle).getByRole("heading", { level: 2, name: "Tema disputado: Actor A, Agua y presas" })).toBeInTheDocument()
    expect(within(detalle).getByText("Oración del hallazgo r-00003.")).toBeInTheDocument()
    // En la lista, la tarjeta lleva la clave, la oración y la confianza; el tipo ya lo dice su bloque (C-39).
    const item = screen.getByRole("button", { name: /Oración del hallazgo r-00003\./ })
    expect(within(item).queryByText(/Tema disputado/)).not.toBeInTheDocument()
    expect(within(item).getByText("r-00003")).toBeInTheDocument()
    expect(within(item).getByText(rotuloConfianza("baja"))).toBeInTheDocument()
    expect(screen.getByRole("region", { name: "Temas (1)" })).toContainElement(item)
  })

  it("cada pieza de evidencia se despliega con su resumen y se pliega", async () => {
    montar()
    const { user, detalle } = await abrir("r-00001")
    const pieza = within(detalle).getByRole("button", { name: "Valor de indicador 77" })
    expect(pieza).toHaveAttribute("aria-expanded", "false")
    const cuerpo = document.getElementById(pieza.getAttribute("aria-controls") ?? "")
    expect(cuerpo).not.toBeVisible()
    // Plegada no pide nada: el resumen se lee al desplegar.
    expect(peticiones.some((p) => new URL(p.url).pathname === "/api/dato/77")).toBe(false)

    await user.click(pieza)
    expect(pieza).toHaveAttribute("aria-expanded", "true")
    expect(cuerpo).toBeVisible()
    expect(await within(detalle).findByText(DATO.cifra.indicador.nombre)).toBeInTheDocument()
    expect(within(detalle).getByText(DATO.territorio.nombre)).toBeInTheDocument()
    expect(within(detalle).getByText(new RegExp(DATO.fuente.institucion))).toBeInTheDocument()

    await user.click(pieza)
    expect(pieza).toHaveAttribute("aria-expanded", "false")
    expect(cuerpo).not.toBeVisible()
    expect(within(detalle).queryByText(DATO.cifra.indicador.nombre)).not.toBeInTheDocument()
  })

  it("la pantalla no lleva encabezado propio: el título lo pone el armazón", async () => {
    montar()
    await screen.findByRole("tab", { name: /Borradores/ })
    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument()
    expect(screen.getByRole("region", { name: "Hallazgos" })).toBeInTheDocument()
    // La leyenda de alcance (R7, R10, R11) sigue a la vista, al pie de la lista.
    expect(screen.getByText(/Describen patrones agregados; nada sale de VETA sin la\s+revisión de una\s+persona/)).toBeInTheDocument()
  })

  it("lo revisado lleva su sello con la fecha de la revisión", async () => {
    const user = userEvent.setup()
    montar()
    await user.click(await screen.findByRole("tab", { name: /Revisados/ }))
    await abrirTipo(user, "Extremos estatales")
    await user.click(await screen.findByRole("button", { name: /Oración del hallazgo r-00010\./ }))
    const detalle = await screen.findByRole("article", { name: "Oración del hallazgo r-00010." })
    const sello = detalle.querySelector(".hal-sello")
    expect(sello).toHaveTextContent(/Revisado/)
    expect(sello?.querySelector("time")).toHaveAttribute("datetime", "2026-11-05")
    expect(within(detalle).queryByRole("button", { name: "Revisar" })).not.toBeInTheDocument()
    // C-40: lo revisado se puede devolver a borradores, con confirmación.
    await user.click(within(detalle).getByRole("button", { name: "Devolver a borradores" }))
    const cuadro = await screen.findByRole("alertdialog", { name: "¿Devolver a borradores?" })
    await user.click(within(cuadro).getByRole("button", { name: "Devolver a borradores" }))
    await waitFor(() => expect(posts()).toContain("/api/hallazgos/r-00010/devolver"))
  })

  it("sin campaña activa lo dice y no pide datos", () => {
    montar(vi.fn(), false)
    expect(screen.getByText(/Elige una campaña activa/)).toBeInTheDocument()
    expect(peticiones).toHaveLength(0)
  })
  it("un hallazgo con marca de atención lo dice en la tarjeta y en el detalle, con enlace a lo nuevo", async () => {
    const marcado = resumen("h-0001", {
      regla: null, origen: "importado", tipo: "riesgo", fecha: hoy(3), atencion: "informacion_nueva",
      atencion_en: "2026-12-08T04:30:00-06:00",
      atencion_detalle: { referencias: [{ tipo: "afirmacion", id: 9, clave: "lote_009-001" }], total: 1 },
    })
    BORRADORES.push(marcado)
    DETALLES["h-0001"] = { ...marcado, base_calculo: null, evento_caducidad: null, evidencia: [], actores: [], temas: [], municipios: [], rastro: [] }
    try {
      montar()
      const { detalle } = await abrir("h-0001", "Escritos por una persona o del paquete")
      expect(screen.getAllByText("Llegó información nueva").length).toBeGreaterThan(0)
      expect(within(detalle).getByRole("button", { name: "Afirmación lote_009-001" })).toBeInTheDocument()
      expect(within(detalle).getByText(/Compara lo nuevo con lo que dice el hallazgo/)).toBeInTheDocument()
    } finally {
      BORRADORES.pop()
      delete DETALLES["h-0001"]
    }
  })

  it("las alertas del mismo sujeto van en una tarjeta con su historial", () => {
    const datos = { alcance: "municipal", dimension: "actor", nombre: "Actor A", cvegeo: "32056", semanas: 4 }
    const a = resumen("r-00100", { regla: "alerta", tipo: "alerta", fecha: hoy(1), datos: { ...datos, conteo: 49 } })
    const b = resumen("r-00090", { regla: "alerta", tipo: "alerta", fecha: hoy(3), datos: { ...datos, conteo: 48 } })
    const c = resumen("r-00095", { regla: "alerta", tipo: "alerta", fecha: hoy(2), datos: { ...datos, nombre: "Actor B" } })
    const grupos = agruparTarjetas([b, c, a])
    expect(grupos.map((g) => g.map((h) => h.hallazgo_id))).toEqual([["r-00100", "r-00090"], ["r-00095"]])
    expect(subgrupoDe(a)).toBe("alertas")
    expect(subgrupoDe({ regla: null })).toBe("humano")
    expect([bandaDe(hoy(0)), bandaDe(hoy(7)), bandaDe(hoy(8)), bandaDe(hoy(31))]).toEqual(["nuevo", "nuevo", "vigente", "antiguo"])
  })
})

describe("tarjetas de ataques y de tema disputado (8 dic 2026)", () => {
  const conDatos = (regla: string, datos: Record<string, unknown>) =>
    ({ ...resumen("r-90001", { regla, tipo: regla }), datos }) as unknown as Parameters<typeof cuerpoDe>[0]

  it("distingue un ataque que vuelve de uno que es el primero registrado", () => {
    const vuelve = render(<>{cuerpoDe(conDatos("ataque_nuevo", { actor: "Actor A", blanco_nombre: "Partido X", fecha: "2026-09-26", ataque_anterior: "2026-05-11", completo: true }))}</>)
    expect(screen.getByText("Volvió a atacarlo tras 138 días")).toBeInTheDocument()
    vuelve.unmount()
    render(<>{cuerpoDe(conDatos("ataque_nuevo", { actor: "Actor B", blanco_nombre: "Partido X", fecha: "2026-09-17", ataque_anterior: null, completo: false, datos_desde: "2026-09-01" }))}</>)
    expect(screen.getByText(/Primer ataque registrado/)).toBeInTheDocument()
  })

  it("el ataque intensificado muestra las semanas anteriores y la evaluada", () => {
    render(<>{cuerpoDe(conDatos("ataque_intensificado", { actor: "Actor A", blanco_nombre: "Gobierno", inicio: "2026-11-16", fin: "2026-11-22", conteo: 5, previos: [0, 2], promedio: 1, completo: true }))}</>)
    expect(screen.getByText("5 ataques")).toBeInTheDocument()
    expect(screen.getByText("2 semanas antes")).toBeInTheDocument()
    expect(screen.getByText(/Promedio anterior: 1 por semana/)).toBeInTheDocument()
  })

  it("tema disputado pone lado a lado lo que propone cada uno", () => {
    render(
      <>
        {cuerpoDe(
          conDatos("tema_disputado", {
            tema: "Campo",
            actores: [],
            lado_a_lado: [
              { nombre: "Actor A", candidato: true, total: 1, propuestas: [{ clave: "p-1", texto: "Agricultura por contrato", concrecion: "propuesta" }] },
              { nombre: "Actor B", candidato: false, total: 3, propuestas: [{ clave: "p-2", texto: "Precio de garantía", concrecion: "idea_general" }] },
            ],
          }),
        )}
      </>,
    )
    const columnas = within(screen.getByRole("list", { name: "Lo que propone cada uno" }))
      .getAllByRole("listitem")
      .filter((c) => c.classList.contains("hb-lado-col"))
    expect(columnas.map((c) => c.querySelector("b")?.textContent)).toEqual(["Actor A", "Actor B"])
    expect(screen.getByText("Agricultura por contrato")).toBeInTheDocument()
    expect(screen.getByText("y 2 más")).toBeInTheDocument()
  })
})

import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import type { Ficha } from "../../src/territorial/datos"
import { FichaMunicipio } from "../../src/territorial/ficha/FichaMunicipio"

// Datos sintéticos: ningún nombre, medio ni frase sale de la campaña real.
const ACTOR_A = { clave: "actor_a", nombre: "Actor A", tipo: "contendiente" }
const ACTOR_B = { clave: "actor_b", nombre: "Actor B", tipo: "contendiente" }

const documento = (id: string, extra: Record<string, unknown> = {}) => ({
  doc_id: id,
  tipo: "prensa",
  titulo: `Titular ${id}`,
  fecha: "2026-10-02",
  fecha_dudosa: false,
  url: `https://medio.example/${id}`,
  formato: "nota",
  medio: "Medio A",
  medio_propio: false,
  texto_disponible: true,
  ...extra,
})

const DISCURSO = {
  cvegeo: "32010",
  afirmaciones: 3,
  documentos: 2,
  actores: 2,
  en_medio_propio: 1,
  primera_fecha: "2026-10-01",
  ultima_fecha: "2026-10-02",
  temas: [
    {
      clave: "agua",
      descripcion: "Agua y presas",
      afirmaciones: 3,
      actores: [
        { actor: ACTOR_A, afirmaciones: 2, en_medio_propio: 1, documentos: 2 },
        { actor: ACTOR_B, afirmaciones: 1, en_medio_propio: 0, documentos: 1 },
      ],
    },
  ],
  recientes: [
    {
      afirmacion_id: "lote_001-002",
      actor: ACTOR_A,
      tema: "agua",
      tipo: "propuesta",
      forma: "cita_directa",
      texto: "Vamos a rehabilitar las presas",
      localizador: "00:00:10",
      estado_verificacion: "por_verificar_audio",
      documento: documento("d-2", { medio: "Medio P", medio_propio: true, tipo: "video" }),
    },
    {
      afirmacion_id: "lote_001-001",
      actor: ACTOR_B,
      tema: "agua",
      tipo: "vision",
      forma: "parafrasis",
      texto: "El agua es un derecho",
      localizador: "§1",
      estado_verificacion: "por_verificar_fuente",
      documento: documento("d-1", { fecha: "2026-10-01" }),
    },
  ],
}

const VISITAS = {
  cvegeo: "32010",
  total: 2,
  con_fecha_del_evento: 1,
  con_fecha_de_publicacion: 1,
  primera_fecha: "2026-10-11",
  ultima_fecha: "2026-10-12",
  por_actor: [{ actor: ACTOR_A, visitas: 2 }],
  visitas: [
    {
      evento_id: "ev-0002",
      actor: ACTOR_A,
      fecha: "2026-10-12",
      fecha_es_publicacion: true,
      tipo: "gira",
      localidad: "Una localidad",
      con_quien: [],
      doc_id: "d-2",
      documento_titulo: "Titular d-2",
      documento_url: "https://medio.example/d-2",
      medio: "Medio P",
      medio_propio: true,
    },
    {
      evento_id: "ev-0001",
      actor: ACTOR_A,
      fecha: "2026-10-11",
      fecha_es_publicacion: false,
      tipo: "reunion",
      localidad: null,
      con_quien: ["Actor B"],
      doc_id: "d-1",
      documento_titulo: "Titular d-1",
      documento_url: "https://medio.example/d-1",
      medio: "Medio A",
      medio_propio: false,
    },
  ],
}

const evidencia = (tipo: string, clave: string, extra: Record<string, unknown> = {}) => ({
  tipo,
  clave,
  resumen: `Resumen de ${clave}`,
  vigente: true,
  fecha: "2026-10-02",
  actor: ACTOR_A,
  datos: [],
  documento: null,
  localizador: null,
  contexto: [],
  relacionadas: [],
  fuente_url: null,
  estado_verificacion: null,
  ...extra,
})

const EVIDENCIAS: Record<string, unknown> = {
  "afirmacion/lote_001-001": evidencia("afirmacion", "lote_001-001", {
    resumen: "El agua es un derecho",
    documento: documento("d-1"),
    localizador: "§1",
    estado_verificacion: "por_verificar_fuente",
    datos: [
      { clave: "forma", valor: "parafrasis" },
      { clave: "datos_citados", valor: null },
    ],
    contexto: [
      { localizador: "titular", texto: "Titular uno", dudoso: false, destacado: false },
      { localizador: "§1", texto: "El agua es un derecho y hay que cuidarla.", dudoso: false, destacado: true },
      { localizador: "§2", texto: "Segundo párrafo.", dudoso: true, destacado: false },
    ],
  }),
  "afirmacion/lote_001-002": evidencia("afirmacion", "lote_001-002", {
    documento: documento("d-2", { medio: "Medio P", medio_propio: true, tipo: "video" }),
    localizador: "00:00:10",
  }),
  "evento/ev-0001": evidencia("evento", "ev-0001", {
    documento: documento("d-1"),
    datos: [{ clave: "fecha_es_publicacion", valor: "no" }],
  }),
  "evento/ev-0002": evidencia("evento", "ev-0002", { documento: documento("d-2", { texto_disponible: false }) }),
  "encuesta_resultado/res_001": evidencia("encuesta_resultado", "res_001", {
    relacionadas: [{ tipo: "encuesta", clave: "enc_a" }],
    datos: [{ clave: "valor", valor: "33.1" }],
  }),
  "encuesta/enc_a": evidencia("encuesta", "enc_a", { actor: null, datos: [{ clave: "casa", valor: "Casa A" }] }),
  "trayectoria/t-1": evidencia("trayectoria", "t-1", { fuente_url: "https://gaceta.example/1", vigente: false }),
  "cifra_citada/cif-1": evidencia("cifra_citada", "cif-1", {
    documento: documento("d-1"),
    localizador: "§2",
    datos: [
      { clave: "valor", valor: "36" },
      { clave: "ubicacion", valor: "documento" },
    ],
    contexto: [{ localizador: "§2", texto: "Bajaron de 36 a 14.", dudoso: false, destacado: true }],
  }),
  "cifra_citada/cif-2": evidencia("cifra_citada", "cif-2", {
    documento: documento("d-1"),
    localizador: "§1",
    datos: [{ clave: "ubicacion", valor: "no_aparece" }],
    contexto: [{ localizador: "§1", texto: "El agua es un derecho.", dudoso: false, destacado: true }],
  }),
}

const FICHA = (nivel = "municipio", cvegeo = "32010"): Ficha => ({
  territorio: { cvegeo, nombre: nivel === "municipio" ? "Fresnillo" : "Zacatecas", nivel, padre: "32", area_km2: "10.0", cabecera: null, localidades: 3 },
  ambitos: [],
})

let respuestas: Record<string, () => Response> = {}

beforeEach(() => {
  respuestas = {
    "/api/ficha/32010/discurso": () => Response.json(DISCURSO),
    "/api/ficha/32010/visitas": () => Response.json(VISITAS),
  }
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      const evid = url.pathname.match(/^\/api\/evidencia\/([^/]+)\/([^/]+)$/)
      if (evid) {
        const e = EVIDENCIAS[`${evid[1]}/${evid[2]}`]
        return e ? Response.json(e) : new Response("{}", { status: 404 })
      }
      return respuestas[url.pathname]?.() ?? new Response("{}", { status: 404 })
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const montar = (ficha: Ficha = FICHA()) => render(<FichaMunicipio api={crearCliente()} ficha={ficha} />)

describe("«Lo que se dice» (UI-04)", () => {
  it("es la primera pestaña cuando el municipio no tiene cifras y cuenta lo que hay, con el medio propio aparte", async () => {
    montar()
    expect(screen.getByRole("tab", { name: "Lo que se dice" })).toHaveAttribute("aria-selected", "true")
    const resumen = await screen.findByText(/mencionan a Fresnillo/)
    expect(resumen).toHaveTextContent("3 afirmaciones mencionan a Fresnillo, en 2 documentos, de 2 actores")
    expect(resumen).toHaveTextContent("1 sale en medios propios del aspirante, que no cuentan como cobertura independiente")
    expect(screen.getByText(/no es una encuesta/)).toBeInTheDocument()
    const tema = screen.getByRole("region", { name: "Tema: Agua y presas" })
    expect(within(tema).getByText(/Actor A/).closest("li")).toHaveTextContent("2 afirmaciones (1 en medio propio)")
    expect(within(tema).getByText(/Actor B/).closest("li")).toHaveTextContent("1 afirmación")
  })

  it("muestra cada afirmación con su documento, su localizador y el medio propio marcado con texto", async () => {
    montar()
    const propia = await screen.findByRole("article", { name: "Afirmación de Actor A" })
    expect(within(propia).getByText("Vamos a rehabilitar las presas")).toBeInTheDocument()
    expect(within(propia).getByText(/Medio propio/)).toBeInTheDocument()
    expect(within(propia).getByText(/00:00:10/)).toBeInTheDocument()
    expect(within(propia).getByText("Cita directa")).toBeInTheDocument()
    expect(within(propia).getByText("Por verificar contra el audio")).toBeInTheDocument()
    const otra = screen.getByRole("article", { name: "Afirmación de Actor B" })
    expect(within(otra).queryByText(/Medio propio/)).not.toBeInTheDocument()
  })

  it("abre la evidencia hasta el párrafo citado, con sus vecinos y sin perder el contexto", async () => {
    const usuario = userEvent.setup()
    montar()
    const otra = await screen.findByRole("article", { name: "Afirmación de Actor B" })
    await usuario.click(within(otra).getByRole("button", { name: "Ver evidencia" }))

    const visor = await screen.findByRole("dialog", { name: "lote_001-001" })
    const fragmentos = await within(visor).findByRole("list", { name: /Texto del documento/ })
    const items = within(fragmentos).getAllByRole("listitem")
    expect(items).toHaveLength(3)
    expect(items[1]).toHaveAttribute("data-destacado", "true")
    expect(within(items[1] as HTMLElement).getByText("Fragmento citado")).toBeInTheDocument()
    expect(within(items[2] as HTMLElement).getByText("Este tramo se leyó con dudas.")).toBeInTheDocument()
    expect(within(visor).getByRole("link", { name: "Abrir el original" })).toHaveAttribute("href", "https://medio.example/d-1")
    expect(within(visor).getByText(/Por verificar contra la fuente/)).toBeInTheDocument()
    expect(within(visor).getByText(/no se republica/)).toBeInTheDocument()
    expect(within(visor).getByText("sin dato")).toBeInTheDocument()
  })

  it("marca el medio propio también en el visor y cierra con el botón o con Escape", async () => {
    const usuario = userEvent.setup()
    montar()
    const propia = await screen.findByRole("article", { name: "Afirmación de Actor A" })
    await usuario.click(within(propia).getByRole("button", { name: "Ver evidencia" }))
    const visor = await screen.findByRole("dialog", { name: "lote_001-002" })
    expect(await within(visor).findByText(/Medio propio/)).toBeInTheDocument()
    await usuario.click(within(visor).getByRole("button", { name: "Cerrar" }))
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()

    await usuario.click(within(screen.getByRole("article", { name: "Afirmación de Actor A" })).getByRole("button", { name: "Ver evidencia" }))
    await screen.findByRole("dialog", { name: "lote_001-002" })
    await usuario.keyboard("{Escape}")
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
  })

  it("dice cuando todavía no hay nada y cuando no se pudo leer", async () => {
    respuestas["/api/ficha/32010/discurso"] = () => Response.json({ ...DISCURSO, afirmaciones: 0, documentos: 0, actores: 0, en_medio_propio: 0, temas: [], recientes: [], primera_fecha: null, ultima_fecha: null })
    const { unmount } = montar()
    expect(await screen.findByText(/Todavía no hay afirmaciones registradas que mencionen a Fresnillo/)).toBeInTheDocument()
    unmount()

    respuestas["/api/ficha/32010/discurso"] = () => new Response("{}", { status: 500 })
    montar()
    expect(await screen.findByText(/No se pudo leer lo que se dice/)).toBeInTheDocument()
  })

  it("muestra solo las más recientes y deja ver todas", async () => {
    const muchas = Array.from({ length: 12 }, (_, i) => ({ ...DISCURSO.recientes[1], afirmacion_id: `x-${i}`, texto: `Texto ${i}` }))
    respuestas["/api/ficha/32010/discurso"] = () => Response.json({ ...DISCURSO, recientes: muchas })
    const usuario = userEvent.setup()
    montar()
    await screen.findByText("Texto 0")
    expect(screen.getAllByRole("article")).toHaveLength(8)
    await usuario.click(screen.getByRole("button", { name: "Mostrar las 12 más recientes" }))
    expect(screen.getAllByRole("article")).toHaveLength(12)
  })
})

describe("«Visitas» (UI-04)", () => {
  it("rotula la fecha de publicación de la nota y distingue las visitas con fecha del evento", async () => {
    const usuario = userEvent.setup()
    montar()
    await usuario.click(screen.getByRole("tab", { name: "Visitas" }))
    const resumen = await screen.findByText(/2 visitas registradas/)
    expect(resumen.closest("p")).toHaveTextContent("1 con la fecha del evento y 1 con la fecha de la nota")

    const publicada = screen.getByRole("article", { name: /Visita de Actor A, 12 de octubre de 2026/ })
    expect(within(publicada).getByText("Fecha de publicación de la nota")).toBeInTheDocument()
    expect(within(publicada).getByText(/Medio propio/)).toBeInTheDocument()
    expect(within(publicada).getByText(/Una localidad/)).toBeInTheDocument()

    const confirmada = screen.getByRole("article", { name: /Visita de Actor A, 11 de octubre de 2026/ })
    expect(within(confirmada).queryByText("Fecha de publicación de la nota")).not.toBeInTheDocument()
    expect(within(confirmada).getByText("Con: Actor B")).toBeInTheDocument()
    expect(within(confirmada).getByText("Reunión")).toBeInTheDocument()
  })

  it("abre el documento de un evento sin inventar un párrafo", async () => {
    const usuario = userEvent.setup()
    montar()
    await usuario.click(screen.getByRole("tab", { name: "Visitas" }))
    const confirmada = await screen.findByRole("article", { name: /Visita de Actor A, 11 de octubre de 2026/ })
    await usuario.click(within(confirmada).getByRole("button", { name: "Ver evidencia" }))
    const visor = await screen.findByRole("dialog", { name: "ev-0001" })
    expect(await within(visor).findByText("Un evento se respalda con el documento completo; no hay un párrafo específico.")).toBeInTheDocument()
    expect(within(visor).queryByRole("list", { name: /Texto del documento/ })).not.toBeInTheDocument()
  })

  it("avisa cuando el documento no tiene su texto guardado", async () => {
    const usuario = userEvent.setup()
    montar()
    await usuario.click(screen.getByRole("tab", { name: "Visitas" }))
    const publicada = await screen.findByRole("article", { name: /Visita de Actor A, 12 de octubre de 2026/ })
    await usuario.click(within(publicada).getByRole("button", { name: "Ver evidencia" }))
    expect(await screen.findByText("El texto de este documento no está guardado: solo se muestra su ficha.")).toBeInTheDocument()
  })

  it("dice cuando no hay visitas", async () => {
    respuestas["/api/ficha/32010/visitas"] = () => Response.json({ ...VISITAS, total: 0, visitas: [], por_actor: [], con_fecha_del_evento: 0, con_fecha_de_publicacion: 0, primera_fecha: null, ultima_fecha: null })
    const usuario = userEvent.setup()
    montar()
    await usuario.click(screen.getByRole("tab", { name: "Visitas" }))
    expect(await screen.findByText("Todavía no hay visitas registradas en Fresnillo.")).toBeInTheDocument()
  })
})

describe("visor de evidencia", () => {
  it("navega a lo relacionado y vuelve", async () => {
    // Se abre un resultado de encuesta (evidencia de un hallazgo) directamente con el visor.
    const { VisorEvidencia } = await import("../../src/discurso/VisorEvidencia")
    const usuario = userEvent.setup()
    render(<VisorEvidencia api={crearCliente()} inicial={{ tipo: "encuesta_resultado", clave: "res_001" }} cerrar={() => {}} />)
    const visor = await screen.findByRole("dialog", { name: "res_001" })
    await usuario.click(await within(visor).findByRole("button", { name: "Encuesta enc_a" }))
    expect(await screen.findByRole("dialog", { name: "enc_a" })).toBeInTheDocument()
    expect(await screen.findByText("Casa A")).toBeInTheDocument()
    await usuario.click(screen.getByRole("button", { name: "Volver" }))
    expect(await screen.findByRole("dialog", { name: "res_001" })).toBeInTheDocument()
    expect(await screen.findByText("33.1")).toBeInTheDocument()
  })

  it("avisa de un dato que ya no está vigente y ofrece el registro oficial", async () => {
    const { VisorEvidencia } = await import("../../src/discurso/VisorEvidencia")
    render(<VisorEvidencia api={crearCliente()} inicial={{ tipo: "trayectoria", clave: "t-1" }} cerrar={() => {}} />)
    expect(await screen.findByText("Este dato ya no está en el paquete vigente.")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Abrir el registro oficial" })).toHaveAttribute("href", "https://gaceta.example/1")
  })

  it("cita una cifra con el párrafo donde está escrita y sin listar su ubicación como dato", async () => {
    const { VisorEvidencia } = await import("../../src/discurso/VisorEvidencia")
    render(<VisorEvidencia api={crearCliente()} inicial={{ tipo: "cifra_citada", clave: "cif-1" }} cerrar={() => {}} />)
    expect(await screen.findByText(/el párrafo donde está escrita la cifra/)).toBeInTheDocument()
    expect(screen.getByText("Bajaron de 36 a 14.")).toBeInTheDocument()
    expect(screen.queryByText("documento", { exact: true })).not.toBeInTheDocument()
    expect(screen.queryByText(/no aparece en el documento/)).not.toBeInTheDocument()
  })

  it("advierte cuando la cifra no aparece en el documento citado", async () => {
    const { VisorEvidencia } = await import("../../src/discurso/VisorEvidencia")
    render(<VisorEvidencia api={crearCliente()} inicial={{ tipo: "cifra_citada", clave: "cif-2" }} cerrar={() => {}} />)
    expect(await screen.findByText(/La cifra no aparece en el documento citado/)).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Datos" })).not.toBeInTheDocument()
  })

  it("dice cuando no se pudo abrir", async () => {
    const { VisorEvidencia } = await import("../../src/discurso/VisorEvidencia")
    render(<VisorEvidencia api={crearCliente()} inicial={{ tipo: "afirmacion", clave: "no-existe" }} cerrar={() => {}} />)
    expect(await screen.findByText("No se pudo abrir esta evidencia.")).toBeInTheDocument()
  })

  it("no ofrece las pestañas del discurso en la ficha del estado", () => {
    montar(FICHA("entidad", "32"))
    expect(screen.queryByRole("tab", { name: "Lo que se dice" })).not.toBeInTheDocument()
    expect(screen.queryByRole("tab", { name: "Visitas" })).not.toBeInTheDocument()
  })
})

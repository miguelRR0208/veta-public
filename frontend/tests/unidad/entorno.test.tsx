import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { agruparCifras, type Cifra, fechaRegistro, temasOrdenados, type Trayectoria } from "../../src/entorno/datos"
import { enFecha } from "../../src/entorno/TrayectoriaCifras"
import { Entorno } from "../../src/entorno/Entorno"

// Datos sintéticos: ningún actor, voto ni cifra sale de la campaña real.
const registro = (id: string, tema: string, extra = {}) => ({
  registro_id: id,
  fecha: "2013-03-12",
  tipo: "votacion",
  descripcion: `Decreto ${id}`,
  autoria: null,
  resultado: null,
  sentido_voto: "a_favor",
  fuente_oficial_url: "https://sitl.ejemplo/1",
  estado_verificacion: "verificado",
  temas: [],
  tema_palabras: tema,
  fecha_precision: "dia",
  temas_fuente: [],
  tema: tema === "sin_tema" ? "Sin tema" : tema === "mineria" ? "Minería" : tema,
  tema_origen: tema === "sin_tema" ? "sin_tema" : "palabras",
  temas_catalogo: tema === "sin_tema" ? [] : [tema],
  ...extra,
})

const TRAYECTORIA: Trayectoria = {
  actor: "actor_a",
  nombre: "Actor A",
  por_tipo: { iniciativa: 1, votacion: 3 },
  por_autoria: { propia: 1, sin_autoria: 3 },
  por_tema: { sin_tema: 4 },
  por_tema_palabras: { mineria: 2, sin_tema: 2 },
  nombres_temas: { mineria: "Minería" },
  registros: [
    registro("v-1", "sin_tema"),
    registro("v-2", "mineria"),
    registro("i-1", "mineria", { tipo: "iniciativa", autoria: "propia", sentido_voto: null, fecha: "2013-05-01" }),
    registro("v-3", "sin_tema", { fuente_oficial_url: null, estado_verificacion: "por_verificar_fuente" }),
  ],
}

const valor = (fin: string, v: string) => ({
  indicador: "I-1",
  indicador_nombre: "Indicador uno",
  territorio: "32",
  periodo: fin.slice(0, 4),
  inicio: `${fin.slice(0, 4)}-01-01`,
  fin,
  valor: v,
  metodologia: "M-1",
  fuente: "F-1",
  conjunto: "Conjunto uno",
  fecha_corte: fin,
  fecha_publicacion: null,
})

const cifra = (id: string, extra: Partial<Cifra> = {}): Cifra => ({
  cifra_id: id,
  afirmacion_id: "a-1",
  doc_id: "d-1",
  fecha_cita: "2026-10-01",
  url: "https://ejemplo.mx/1",
  medio_propio: false,
  indicador_texto: "dato citado",
  valor: "100",
  valor_maximo: null,
  unidad: "millones",
  periodo_referido: "2025",
  periodo_inicio: null,
  periodo_fin: null,
  estado: "coincide",
  estado_origen: "calculado",
  motivo: null,
  indicador: "I-1",
  valor_oficial: "101",
  fuente_oficial: "F-1",
  marcas: [],
  diferencia_relativa: "0.0099",
  inconsistente_con: [],
  estado_calculado: "coincide",
  valores_oficiales: [valor("2024-12-31", "90"), valor("2025-12-31", "101")],
  ...extra,
})

const CIFRAS = [
  cifra("c-1"),
  cifra("c-2", { estado: "difiere", fecha_cita: "2026-10-05", valores_oficiales: [valor("2025-12-31", "101")] }),
  cifra("c-3", { indicador: null, estado: "sin_fuente_oficial", motivo: "sin_registro_publico", valor_oficial: null, valores_oficiales: [] }),
]

describe("entorno político (funciones puras)", () => {
  it("la trayectoria se agrupa por tema de más a menos registros y «sin tema» al final", () => {
    const grupos = temasOrdenados({ ...TRAYECTORIA, registros: [...TRAYECTORIA.registros, registro("v-4", "sin_tema")] })
    expect(grupos.map((g) => [g.tema, g.registros.length])).toEqual([
      ["Minería", 2],
      ["sin_tema", 3],
    ])
  })

  it("el tema de la fuente oficial manda y el grupo dice de dónde salió", () => {
    const sil = (id: string) => registro(id, "sin_tema", { temas_fuente: ["Salud"], tema: "Salud", tema_origen: "fuente", temas_catalogo: ["salud"] })
    const grupos = temasOrdenados({ ...TRAYECTORIA, registros: [...TRAYECTORIA.registros, sil("i-2"), sil("i-3"), sil("i-4")] })
    expect(grupos.map((g) => [g.tema, g.origen, g.registros.length])).toEqual([
      ["Salud", "fuente", 3],
      ["Minería", "palabras", 2],
      ["sin_tema", "sin_tema", 2],
    ])
  })

  it("la fecha se muestra con la precisión que da la fuente", () => {
    const completa = (f: string) => `día ${f}`
    expect(fechaRegistro("2016-01-01", "anio", completa)).toBe("2016")
    expect(fechaRegistro("2012-09-01", "mes", completa)).toBe("sep 2012")
    expect(fechaRegistro("2013-03-12", "dia", completa)).toBe("día 2013-03-12")
  })

  it("el verificador agrupa por indicador con su valor oficial más reciente y deja aparte las que no tienen", () => {
    const { grupos, sinIndicador } = agruparCifras(CIFRAS)
    expect(grupos.map((g) => [g.indicador, g.cifras.map((c) => c.cifra_id), g.oficial?.fin])).toEqual([["I-1", ["c-2", "c-1"], "2025-12-31"]])
    expect(sinIndicador.map((c) => c.cifra_id)).toEqual(["c-3"])
  })
})

function json(cuerpo: unknown): Response {
  return new Response(JSON.stringify(cuerpo), { status: 200, headers: { "Content-Type": "application/json" } })
}

describe("filtro de fecha de la trayectoria", () => {
  const regs = [registro("a", "x", { fecha: "2013-03-12" }), registro("b", "x", { fecha: "2025-12-20" }), registro("c", "x", { fecha: "2026-11-30" })]
  it("los atajos cuentan hacia atrás desde hoy y el rango incluye sus extremos", () => {
    const ids = (r: { registro_id: string }[]) => r.map((x) => x.registro_id)
    expect(ids(enFecha(regs, "todo", "", "", "2026-12-09"))).toEqual(["a", "b", "c"])
    expect(ids(enFecha(regs, "anio", "", "", "2026-12-09"))).toEqual(["b", "c"])
    expect(ids(enFecha(regs, "cinco", "", "", "2026-12-09"))).toEqual(["b", "c"])
    expect(ids(enFecha(regs, "rango", "2013-03-12", "2025-12-20", "2026-12-09"))).toEqual(["a", "b"])
    expect(ids(enFecha(regs, "rango", "2026-01-01", "", "2026-12-09"))).toEqual(["c"])
  })
})

describe("pantalla de entorno político (UI-08)", () => {
  it("abre en el candidato de la campaña, con trayectoria por tema y verificador por indicador", async () => {
    const pedidas: string[] = []
    vi.stubGlobal(
      "fetch",
      vi.fn(async (peticion: Request) => {
        const ruta = new URL(peticion.url).pathname
        pedidas.push(ruta)
        if (ruta === "/api/encuestas/captura/opciones")
          return json({
            casas: [],
            escenarios: [],
            metricas: [],
            metodos: [],
            registros: [],
            coincidencias: [],
            actores: [
              { clave: "actor_b", nombre: "Actor B", grupo: "contendiente" },
              { clave: "actor_a", nombre: "Actor A", grupo: "contendiente" },
              { clave: "partido_x", nombre: "Partido X", grupo: "partido" },
            ],
          })
        if (ruta === "/api/trayectoria/actor_a") return json(TRAYECTORIA)
        if (ruta === "/api/consistencia/actor_a")
          return json({ actor: "actor_a", nombre: "Actor A", por_estado: { coincide: 1, difiere: 1, sin_fuente_oficial: 1 }, cifras: CIFRAS, citas: {} })
        // Lo demás de la pantalla (portada, tarjetas, lo que se dice) no es lo que mide esta prueba: lecturas vacías.
        if (ruta.startsWith("/api/entorno/") || ruta === "/api/captura/opciones") return new Response("{}", { status: 404 })
        throw new Error(`Petición no esperada: ${ruta}`)
      }),
    )
    render(<Entorno api={crearCliente()} campanaId={1} candidato="actor_a" />)
    // Abre en el candidato de la campaña (solo contendientes, nunca partidos).
    const cabecera = (await screen.findByRole("heading", { name: "Actor A", level: 2 })).closest("header") as HTMLElement
    expect(within(cabecera).getByText("Candidato de la campaña")).toBeInTheDocument()
    expect(screen.queryByText("Partido X")).toBeNull()
    await userEvent.click(screen.getByRole("tab", { name: "Trayectoria" }))
    expect(await screen.findByText("Minería")).toBeInTheDocument()
    // filtro por tipo con su conteo; los registros por tema, plegados
    await userEvent.click(screen.getByRole("button", { name: /^Iniciativa/ }))
    expect(screen.getByRole("heading", { name: /Registros por tema \(1 de 4\)/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: /^Todos/ }))
    // el filtro de fecha aplica a toda la pestaña (registros sintéticos de 2013)
    await userEvent.click(screen.getByRole("button", { name: "Último año" }))
    expect(screen.getByText("Ningún registro en esas fechas.")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Todo" }))
    expect(screen.getByText(/A favor: 3 \(100 %\)/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole("tab", { name: "Verificador de cifras" }))
    expect(await screen.findByRole("heading", { name: /Indicador uno/ })).toBeInTheDocument()
    expect(screen.getByText(/Valor oficial más reciente usado/)).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Sin indicador oficial ligado (1)" })).toBeInTheDocument()
    expect(screen.getByText(/No hay registro oficial público de ese dato/)).toBeInTheDocument()
    // el semáforo filtra: solo las que difieren
    await userEvent.click(screen.getByRole("button", { name: /Difiere/ }))
    expect(screen.getAllByRole("listitem").filter((li) => li.classList.contains("ento-cifra"))).toHaveLength(1)
    expect(pedidas).not.toContain("/api/trayectoria/actor_b")
  })
})

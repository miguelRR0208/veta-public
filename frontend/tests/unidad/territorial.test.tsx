import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { forwardRef, useImperativeHandle } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { Sesion } from "../../src/api/cliente"

// --- Doble del mapa: sin WebGL en jsdom. Guarda las últimas props y simula clics en municipios.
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
            polígono {f.properties.nombre}
          </button>
        ))}
      </div>
    )
  }),
}))

// --- Doble de la franja de ECharts (sin canvas en jsdom): deja ver qué datos recibió.
vi.mock("../../src/territorial/ficha/GraficaFranja", () => ({
  GraficaFranja: (props: { valores: string[]; valor: string | null }) => (
    <p data-testid="franja">
      franja {props.valor} de {props.valores.join(",")}
    </p>
  ),
}))

import { VistaTerritorial } from "../../src/territorial/VistaTerritorial"

const CAMPANA = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa" }
const SESION: Sesion = { usuario: { id: 7, nombre_usuario: "operador" }, campana_activa: CAMPANA, campanas: [CAMPANA] }

const indicador = (clave: string, nombre: string, por_defecto = false) => ({
  clave,
  nombre,
  definicion: `Definición de ${nombre}`,
  unidad: "porcentaje",
  denominador: "viviendas",
  sentido: clave.includes("DESP") ? "mas_es_peor" : "mas_es_mejor",
  con_datos: true,
  en_mapa: true,
  por_defecto,
})

const INDICADORES = [
  { clave: "conectividad", nombre: "Conectividad", es_contexto: false, temas: [{ clave: "internet", nombre: "Internet", indicadores: [indicador("I-090.PCN_VPH_INTER", "Viviendas con internet", true)] }] },
  { clave: "seguridad", nombre: "Seguridad", es_contexto: false, temas: [{ clave: "desplazamiento", nombre: "Desplazamiento", indicadores: [indicador("I-047.PCN_DESP_INSEG", "Hogares desplazados")] }] },
]

const municipio = (cvegeo: string, nombre: string, valor: string | null, clase: number | null, lugar: number | null, marcas: string[] = []) => ({
  type: "Feature",
  id: cvegeo,
  geometry: { type: "MultiPolygon", coordinates: [[[[-103, 22], [-102.9, 22], [-102.9, 22.1], [-103, 22]]]] },
  properties: { cvegeo, nombre, valor, clase, lugar_estatal: lugar, total_lugares: 2, marcas, dato_id: lugar },
})

function mapaDe(clave: string) {
  return {
    type: "FeatureCollection",
    features: [
      municipio("32010", "Fresnillo", "75.7", 1, 1),
      municipio("32002", "Apulco", "40.1", 0, 2, ["precision_baja"]),
      municipio("32003", "Atolinga", null, null, null),
    ],
    metadatos: {
      indicador: { ...indicador(clave, clave === "I-090.PCN_VPH_INTER" ? "Viviendas con internet" : "Hogares desplazados") },
      periodo: "2025",
      fuente: "INEGI",
      fecha_corte: "2025-10-15",
      fecha_publicacion: null,
      valor_estatal: "70.2",
      metodologia_version: "EIC-2025",
      nota_metodologia: "Estimación por muestra de la Encuesta Intercensal 2025.",
      leyenda: { metodo: "cuantiles", minimo: "40.1", cortes: ["40.1", "75.7"] },
      marcas: [{ clave: "precision_baja", nombre: "Precisión baja (CV de 30% o más)" }],
    },
  }
}

const cifraFicha = (clave: string, nombre: string, valor: string, extra: Record<string, unknown> = {}) => ({
  dato_id: 7,
  distribucion: ["40.1", "75.7"],
  indicador: { ...indicador(clave, nombre) },
  periodo: "2025",
  valor,
  cv: "12.0",
  limite_inferior: null,
  limite_superior: null,
  marcas: [],
  valor_estatal: "70.2",
  diferencia_estatal: String(Number(valor) - 70.2),
  lugar_estatal: 2,
  total_lugares: 2,
  periodo_anterior: null,
  valor_anterior: null,
  cambio: null,
  fuente: "INEGI",
  fecha_corte: "2025-10-15",
  metodologia_version: "EIC-2025",
  nota_metodologia: "Sin comparación con 2020: la base oficial de la cifra 2020 está por confirmar.",
  ...extra,
})

const FICHA = {
  territorio: { cvegeo: "32002", nombre: "Apulco", nivel: "municipio", padre: "32", area_km2: "329.6", cabecera: null, localidades: null },
  ambitos: [
    { clave: "conectividad", nombre: "Conectividad", es_contexto: false, temas: [{ clave: "internet", nombre: "Internet", cifras: [
      cifraFicha("I-090.PCN_VPH_INTER", "Viviendas con internet", "40.1", {
        marcas: [{ clave: "precision_baja", nombre: "Precisión baja (CV de 30% o más)" }],
      }),
    ] }] },
    { clave: "poblacion", nombre: "Población", es_contexto: true, temas: [{ clave: "demografia", nombre: "Demografía", cifras: [
      { ...cifraFicha("I-002.VIVPARHAB", "Viviendas particulares habitadas", "1234"), dato_id: 8, indicador: { ...indicador("I-002.VIVPARHAB", "Viviendas particulares habitadas"), unidad: "conteo", denominador: null } },
    ] }] },
    { clave: "seguridad", nombre: "Seguridad", es_contexto: false, temas: [{ clave: "desplazamiento", nombre: "Desplazamiento", cifras: [
      cifraFicha("I-047.PCN_DESP_INSEG", "Hogares desplazados", "1.5"),
    ] }] },
  ],
}

// Ficha estatal (C-09): población, remesas e internet; el PIB no viene, así que no se pinta.
const FICHA_ESTADO = {
  territorio: { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad", padre: null, area_km2: "75284.0", cabecera: null, localidades: null },
  ambitos: [
    { clave: "poblacion", nombre: "Población", es_contexto: true, temas: [{ clave: "total", nombre: "Total", cifras: [
      { ...cifraFicha("I-001.POBTOT", "Población", "1681468"), indicador: { ...indicador("I-001.POBTOT", "Población"), unidad: "personas" } },
    ] }] },
    { clave: "migracion", nombre: "Migración", es_contexto: false, temas: [{ clave: "remesas", nombre: "Remesas", cifras: [
      { ...cifraFicha("I-061", "Ingresos por remesas", "536.4524"), periodo: "2026-T3", fuente: "Banxico", indicador: { ...indicador("I-061", "Ingresos por remesas"), unidad: "otro" } },
    ] }] },
    { clave: "conectividad", nombre: "Conectividad", es_contexto: false, temas: [{ clave: "internet", nombre: "Internet", cifras: [
      cifraFicha("I-090.PCN_VPH_INTER", "Viviendas con internet", "75.74"),
    ] }] },
  ],
}

const DATO = {
  cifra: cifraFicha("I-090.PCN_VPH_INTER", "Viviendas con internet", "40.1"),
  territorio: FICHA.territorio,
  metodologia: { version: "EIC-2025", nota: null },
  fuente: { clave: "F-01", institucion: "Instituto Nacional de Estadística y Geografía", siglas: "INEGI", licencia: "Términos de libre uso de la información del INEGI", atribucion: null },
  archivo: {
    conjunto: "Encuesta Intercensal 2025", nombre_original: "conjunto_de_datos_eic2025.zip", sha256: "ab12cd34ef56" + "0".repeat(52),
    bytes: 100, mecanismo: "M-08", fecha_publicacion: "2026-09-22", fecha_corte: "2025-10-15", fecha_obtencion: "2026-10-30T12:00:00Z",
  },
}

const CONTORNO = {
  entidades: { type: "FeatureCollection", features: [{ type: "Feature", id: "32", geometry: mapaDe("").features[0]?.geometry, properties: { cvegeo: "32", nombre: "Zacatecas" } }] },
  municipios: {
    type: "FeatureCollection",
    features: mapaDe("").features.map((f) => ({ type: "Feature", id: f.id, geometry: f.geometry, properties: { cvegeo: f.properties.cvegeo, nombre: f.properties.nombre } })),
  },
}

let pedidos: string[] = []
let conMapaBase = false

const capaBase = (archivo: string, atribucion: string) => ({
  archivo, sha256: "a".repeat(64), bytes: 1, origen: "x", fuente: "f", licencia: "l", atribucion, zoom_maximo: 12,
})
const MANIFIESTO = {
  version: 1,
  generado: "2026-11-03T18:00:00+00:00",
  caja: [-105.4, 20.0, -99.7, 26.1],
  capas: {
    vectorial: capaBase("vectorial.pmtiles", "© colaboradores de OpenStreetMap · Protomaps"),
    relieve: capaBase("relieve.pmtiles", "Relieve: INEGI, Continuo de Elevaciones Mexicano"),
    satelite: capaBase("satelite.pmtiles", "Imagen: NASA Earth Observatory"),
  },
}

beforeEach(() => {
  pedidos = []
  conMapaBase = false
  mapa.props = null
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidos.push(url.pathname + url.search)
      if (url.pathname === "/api/indicadores") return Response.json(INDICADORES)
      if (url.pathname === "/api/mapa/municipios") return Response.json(mapaDe(url.searchParams.get("indicador") ?? ""))
      if (url.pathname === "/api/mapa/contorno") return Response.json(CONTORNO)
      if (url.pathname === "/api/territorios") {
        const q = url.searchParams.get("q") ?? ""
        return Response.json(q.startsWith("fres") ? [{ cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio", padre: "32" }] : [])
      }
      if (url.pathname === "/api/ficha/32002") return Response.json(FICHA)
      // C-25: «Gobierna» en la ficha, con la planilla del ayuntamiento más reciente.
      if (url.pathname === "/api/electoral/elecciones") {
        return Response.json([
          { id: 3, cargo: "ayuntamiento", cargo_nombre: "Ayuntamiento", anio: 2021, partidos: [], independientes: [], fuente: "IEEZ" },
          { id: 4, cargo: "ayuntamiento", cargo_nombre: "Ayuntamiento", anio: 2024, partidos: [], independientes: [], fuente: "IEEZ" },
        ])
      }
      if (url.pathname === "/api/electoral/ganadores" && url.searchParams.get("eleccion") === "4") {
        return Response.json({
          eleccion_id: 4, nivel: "municipio", nota: "",
          filas: [{ clave: "32002", partidos: ["pri", "pan", "prd"], principal: "pri", independiente: false, votos: 10, porcentaje: "0.503" }],
        })
      }
      if (url.pathname === "/api/ficha/32") return Response.json(FICHA_ESTADO)
      if (url.pathname === "/api/dato/7") return Response.json(DATO)
      if (url.pathname === "/tiles/base/manifiesto.json") {
        return conMapaBase ? Response.json(MANIFIESTO) : new Response("", { status: 404 })
      }
      return new Response("", { status: 404 })
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

function montar() {
  const navegar = vi.fn()
  render(<VistaTerritorial campanaId={SESION.campana_activa?.id ?? null} navegar={navegar} />)
  return { navegar }
}

/** Desde el 12 nov (C-02) no hay indicador por omisión: se elige en el panel de ámbitos. */
async function montarConIndicador() {
  const resultado = montar()
  const usuario = userEvent.setup()
  await usuario.click(await screen.findByRole("button", { name: /Conectividad/ }))
  await usuario.click(screen.getByRole("radio", { name: "Viviendas con internet" }))
  await screen.findByRole("region", { name: "Leyenda" })
  return resultado
}

describe("vista territorial (UI-03)", () => {
  it("abre sin nada seleccionado: el estado conserva el color del mapa base y se toca para seleccionarlo (C-02, C-15)", async () => {
    conMapaBase = true
    const usuario = userEvent.setup()
    montar()
    await waitFor(() => expect((mapa.props?.entidades as { features: unknown[] } | null)?.features).toHaveLength(1))
    // Sin botón «Seleccionar» (C-15): se toca el estado en el mapa.
    expect(screen.queryByRole("button", { name: /Seleccionar/ })).not.toBeInTheDocument()
    expect(mapa.props?.estadoActivo).toBe(false)
    expect(mapa.props?.municipios).toBeNull()
    expect((mapa.props?.entidades as { features: unknown[] }).features).toHaveLength(1)
    // Se explora libremente (C-03 corregido): el mapa ya no recibe una caja que lo limite.
    expect(mapa.props).not.toHaveProperty("cobertura")
    expect(mapa.props?.relieve).toBe(false)
    expect(mapa.props?.limites).toBe(false)
    expect(screen.queryByRole("region", { name: "Leyenda" })).not.toBeInTheDocument()
    expect(pedidos.some((p) => p.startsWith("/api/mapa/municipios"))).toBe(false)

    // Al tocar el estado: relieve, límites y municipios, todavía sin color.
    await usuario.click(screen.getByRole("button", { name: "estado" }))
    expect(mapa.props?.estadoActivo).toBe(true)
    expect(mapa.props?.relieve).toBe(true)
    expect(mapa.props?.limites).toBe(true)
    expect(mapa.props?.relleno).toBe(false)
    expect((mapa.props?.municipios as { features: unknown[] }).features).toHaveLength(3)
    expect(screen.queryByRole("region", { name: "Leyenda" })).not.toBeInTheDocument()
    expect(pedidos.some((p) => p.startsWith("/api/mapa/municipios"))).toBe(false)
  })

  it("relieve y límites se encienden al seleccionar el estado aunque se hubieran apagado antes (C-15)", async () => {
    conMapaBase = true
    const usuario = userEvent.setup()
    montar()
    const relieve = await screen.findByRole("button", { name: "Relieve" })
    const limites = screen.getByRole("button", { name: "Límites municipales" })
    // Sin estado no hay relieve ni límites que mostrar: los botones no dicen lo contrario.
    expect(relieve).toBeDisabled()
    expect(relieve).toHaveAttribute("aria-pressed", "false")
    expect(limites).toBeDisabled()
    await usuario.click(await screen.findByRole("button", { name: "estado" }))
    expect(mapa.props?.relieve).toBe(true)
    expect(relieve).toHaveAttribute("aria-pressed", "true")
    await usuario.click(relieve)
    await usuario.click(limites)
    expect(mapa.props?.relieve).toBe(false)
    // Limpiar dos veces deselecciona el estado; al volver a tocarlo, relieve y límites regresan.
    await usuario.click(screen.getByRole("button", { name: "Limpiar selección" }))
    expect(mapa.props?.estadoActivo).toBe(false)
    await usuario.click(screen.getByRole("button", { name: "estado" }))
    expect(mapa.props?.relieve).toBe(true)
    expect(mapa.props?.limites).toBe(true)
  })

  it("al elegir un indicador pinta su leyenda con fuente, fecha y sentido", async () => {
    await montarConIndicador()
    const leyenda = await screen.findByRole("region", { name: "Leyenda" })
    expect(within(leyenda).getByText("Viviendas con internet")).toBeInTheDocument()
    expect(within(leyenda).getByText(/INEGI/)).toBeInTheDocument()
    expect(within(leyenda).getByText(/15 de octubre de 2025/)).toBeInTheDocument()
    expect(within(leyenda).getByText("Más alto es mejor")).toBeInTheDocument()
    expect(within(leyenda).getByText("Sin dato")).toBeInTheDocument()
    expect(pedidos).toContain("/api/mapa/municipios?indicador=I-090.PCN_VPH_INTER&detalle=1")
    expect(mapa.props?.coloresClases).toEqual(["#E2E8F0", "#2B6CB0"])
    expect(mapa.props?.relleno).toBe(true)
    expect(mapa.props?.estadoActivo).toBe(true)
  })

  it("abre el indicador de la dirección si el catálogo lo tiene; si no, el mapa abre como siempre (desde «Mi estado»)", async () => {
    const navegar = vi.fn()
    const { unmount } = render(
      <VistaTerritorial campanaId={null} indicadorInicial="I-047.PCN_DESP_INSEG" navegar={navegar} />,
    )
    await waitFor(() => expect(pedidos).toContain("/api/mapa/municipios?indicador=I-047.PCN_DESP_INSEG&detalle=1"))
    expect(pedidos).not.toContain("/api/mapa/municipios?indicador=I-090.PCN_VPH_INTER&detalle=1")
    expect(mapa.props?.estadoActivo).toBe(true)
    unmount()
    pedidos = []
    render(<VistaTerritorial campanaId={null} indicadorInicial="I-999.NO_EXISTE" navegar={navegar} />)
    await waitFor(() => expect(pedidos).toContain("/api/indicadores"))
    expect(pedidos.some((p) => p.startsWith("/api/mapa/municipios"))).toBe(false)
    expect(mapa.props?.estadoActivo).toBe(false)
  })

  it("el panel de ámbitos cambia el indicador del mapa", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await screen.findByRole("region", { name: "Leyenda" })
    await usuario.click(screen.getByRole("button", { name: /Seguridad/ }))
    await usuario.click(screen.getByRole("radio", { name: "Hogares desplazados" }))
    await waitFor(() => expect(pedidos).toContain("/api/mapa/municipios?indicador=I-047.PCN_DESP_INSEG&detalle=1"))
    expect(await screen.findByText("Más alto es peor")).toBeInTheDocument()
  })

  it("al tocar un municipio muestra valor, lugar, marcas y fuente", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await usuario.click(await screen.findByRole("button", { name: "polígono Apulco" }))
    const ventana = screen.getByRole("dialog", { name: "Apulco" })
    expect(within(ventana).getByText("40.1 %")).toBeInTheDocument()
    expect(within(ventana).getByText("Lugar 2 de 2")).toBeInTheDocument()
    expect(within(ventana).getByText("Precisión baja (CV de 30% o más)")).toBeInTheDocument()
    expect(within(ventana).getByText(/INEGI/)).toBeInTheDocument()
    // C-07: el total del municipio sale del mapa de viviendas (aquí, el doble devuelve 40.1): 40.1 % de 40.1 ≈ 16.
    await waitFor(() => expect(pedidos).toContain("/api/mapa/municipios?indicador=I-002.VIVPARHAB&detalle=1"))
    expect(await within(ventana).findByText("≈ 16 viviendas")).toBeInTheDocument()
    expect(mapa.props?.seleccionado).toBe("32002")
    await usuario.click(within(ventana).getByRole("button", { name: "Cerrar" }))
    expect(screen.queryByRole("dialog", { name: "Apulco" })).not.toBeInTheDocument()
  })

  it("el buscador encuentra un municipio sin acentos y el mapa lo enfoca", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await screen.findByRole("region", { name: "Leyenda" })
    await usuario.click(screen.getByRole("button", { name: "Buscar un municipio" }))
    await usuario.type(screen.getByRole("searchbox", { name: "Municipio" }), "fres")
    await usuario.click(await screen.findByRole("button", { name: "Fresnillo" }))
    expect(mapa.control.enfocar).toHaveBeenCalledWith("32010")
    expect(mapa.props?.seleccionado).toBe("32010")
  })

  it("los botones de la derecha controlan el mapa", async () => {
    conMapaBase = true
    const usuario = userEvent.setup()
    await montarConIndicador()
    await screen.findByRole("region", { name: "Leyenda" })
    await usuario.click(screen.getByRole("button", { name: "Orientar al norte" }))
    expect(mapa.control.alNorte).toHaveBeenCalled()
    await usuario.click(screen.getByRole("button", { name: "Restaurar la vista" }))
    expect(mapa.control.restaurarVista).toHaveBeenCalled()
    const limites = screen.getByRole("button", { name: "Límites municipales" })
    expect(limites).toHaveAttribute("aria-pressed", "true")
    await usuario.click(limites)
    expect(mapa.props?.limites).toBe(false)
    const relieve = screen.getByRole("button", { name: "Relieve" })
    await waitFor(() => expect(relieve).toBeEnabled())
    await usuario.click(relieve)
    expect(mapa.props?.relieve).toBe(false)
    const estilo = screen.getByRole("button", { name: "Cambiar a imagen satelital" })
    await usuario.click(estilo)
    expect(screen.getByRole("button", { name: "Cambiar a mapa verde" })).toBeInTheDocument()
    expect((mapa.props?.estiloBase as { sources: Record<string, unknown> }).sources.satelite).toBeDefined()
    expect(screen.getByText(/NASA Earth Observatory/)).toBeInTheDocument()
  })

  it("sin mapa base preparado lo dice en «Acerca del mapa» y desactiva estilo y relieve", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await screen.findByRole("region", { name: "Leyenda" })
    expect(screen.queryByText(/mapa base aún no está preparado/)).not.toBeInTheDocument()
    await usuario.click(screen.getByRole("button", { name: "Acerca del mapa y las fuentes" }))
    expect(await screen.findByText(/mapa base aún no está preparado/)).toBeInTheDocument()
    await usuario.keyboard("{Escape}")
    expect(screen.getByRole("button", { name: /Cambiar a/ })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Relieve" })).toBeDisabled()
    expect(mapa.props?.estiloBase).toBeNull()
  })

  it("la vista de tabla dice lo mismo que el mapa", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await screen.findByRole("region", { name: "Leyenda" })
    await usuario.click(screen.getByRole("button", { name: "Ver como tabla" }))
    const tabla = await screen.findByRole("table", { name: /Viviendas con internet/ })
    const filas = within(tabla).getAllByRole("row").slice(1)
    expect(filas.map((f) => within(f).getAllByRole("cell")[0]?.textContent)).toEqual(["Fresnillo", "Apulco", "Atolinga"])
    expect(within(filas[2] as HTMLElement).getByText("Sin dato")).toBeInTheDocument()
  })

  it("limpiar quita la selección y el indicador; limpiar otra vez deselecciona el estado", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await usuario.click(await screen.findByRole("button", { name: "polígono Apulco" }))
    await usuario.click(screen.getByRole("button", { name: "Limpiar selección" }))
    expect(screen.queryByRole("dialog", { name: "Apulco" })).not.toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Leyenda" })).not.toBeInTheDocument()
    const datos = mapa.props?.municipios as { features: { properties: { clase: number | null } }[] }
    expect(datos.features).toHaveLength(3)
    expect(datos.features.every((f) => f.properties.clase === null)).toBe(true)
    expect(mapa.props?.relleno).toBe(false)
    expect(screen.getByRole("radio", { name: "Viviendas con internet", hidden: true })).not.toBeChecked()
    await usuario.click(screen.getByRole("button", { name: "Limpiar selección" }))
    expect(mapa.props?.estadoActivo).toBe(false)
    expect(mapa.props?.municipios).toBeNull()
    // Con teclado o lector de pantalla, elegir un indicador vuelve a seleccionar el estado (C-15).
    await usuario.click(screen.getByRole("radio", { name: "Viviendas con internet", hidden: true }))
    expect(mapa.props?.estadoActivo).toBe(true)
  })

  it("la vista territorial no muestra la campaña (decisión del 3 nov, excepción a RT-05)", async () => {
    await montarConIndicador()
    await screen.findByRole("region", { name: "Leyenda" })
    expect(screen.queryByLabelText("Campaña activa")).not.toBeInTheDocument()
  })

  it("la leyenda se pliega y se despliega, y la fuente con su fecha siempre se ve", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    const leyenda = await screen.findByRole("region", { name: "Leyenda" })
    const cabeza = within(leyenda).getByRole("button", { name: /Viviendas con internet/ })
    expect(cabeza).toHaveAttribute("aria-expanded", "true")
    await usuario.click(cabeza)
    expect(cabeza).toHaveAttribute("aria-expanded", "false")
    expect(within(leyenda).queryByText("Más alto es mejor")).not.toBeVisible()
    expect(within(leyenda).getByText(/15 de octubre de 2025/)).toBeVisible()
  })

  it("el buscador del panel elige el indicador sin acentos y abre su ámbito (C-10)", async () => {
    const usuario = userEvent.setup()
    montar()
    const campo = await screen.findByRole("searchbox", { name: "Indicador" })
    await usuario.type(campo, "desplazados")
    const resultados = screen.getByRole("list", { name: "Indicadores encontrados" })
    // Mientras se busca, la lista de ámbitos se oculta.
    expect(screen.queryByRole("button", { name: /Conectividad/ })).not.toBeInTheDocument()
    await usuario.click(within(resultados).getByRole("button", { name: /Hogares desplazados.*Seguridad · Desplazamiento/ }))
    await waitFor(() => expect(pedidos).toContain("/api/mapa/municipios?indicador=I-047.PCN_DESP_INSEG&detalle=1"))
    expect(screen.getByRole("button", { name: /Seguridad/ })).toHaveAttribute("aria-expanded", "true")
    expect(screen.getByRole("radio", { name: "Hogares desplazados" })).toBeChecked()
    expect(screen.getByRole("radio", { name: "Hogares desplazados" })).toHaveFocus()
    expect(campo).toHaveValue("")
    // Por ámbito y sin acentos; Enter elige el primero.
    await usuario.type(campo, "CONECTIVIDAD{Enter}")
    await waitFor(() => expect(pedidos).toContain("/api/mapa/municipios?indicador=I-090.PCN_VPH_INTER&detalle=1"))
    await usuario.type(campo, "zzz")
    expect(screen.getByText("Sin coincidencias.")).toBeInTheDocument()
  })

  it("«Ver en el mapa» va en dos listas desplegables; abre la de la capa elegida (C-20)", async () => {
    const usuario = userEvent.setup()
    montar()
    const publicos = screen.getByRole("button", { name: /^Datos públicos/ })
    const campana = screen.getByRole("button", { name: /^De la campaña/ })
    expect(publicos).toHaveAttribute("aria-expanded", "true")
    expect(campana).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByRole("radio", { name: "Segmentos" })).not.toBeInTheDocument()
    await usuario.click(campana)
    await usuario.click(screen.getByRole("radio", { name: "Segmentos" }))
    // Al plegar la lista, su cabeza dice qué capa está elegida.
    await usuario.click(campana)
    expect(campana).toHaveTextContent("De la campañaSegmentos")
    await usuario.click(publicos)
    expect(screen.queryByRole("radio", { name: "Indicadores" })).not.toBeInTheDocument()
  })

  it("«Zacatecas en cifras» es una ventana aparte que abre su botón y lleva a la ficha estatal (C-09, C-26)", async () => {
    const usuario = userEvent.setup()
    montar()
    // Sin estado seleccionado el botón está deshabilitado; seleccionado, la ventana no se abre sola.
    await screen.findByRole("searchbox", { name: "Indicador" })
    const boton = screen.getByRole("button", { name: "Zacatecas en cifras" })
    expect(boton).toBeDisabled()
    await usuario.click(screen.getByRole("button", { name: "estado" }))
    expect(boton).toBeEnabled()
    expect(screen.queryByRole("dialog", { name: "Zacatecas en cifras" })).not.toBeInTheDocument()
    await usuario.click(boton)
    expect(boton).toHaveAttribute("aria-pressed", "true")
    const tarjeta = await screen.findByRole("dialog", { name: "Zacatecas en cifras" })
    expect(within(tarjeta).getByText("1,681,468")).toBeInTheDocument()
    expect(within(tarjeta).getByText("536.5")).toBeInTheDocument()
    expect(within(tarjeta).getByText("millones de dólares de remesas en el trimestre")).toBeInTheDocument()
    expect(within(tarjeta).getByText("75.7 %")).toBeInTheDocument()
    expect(within(tarjeta).queryByText(/minería/)).not.toBeInTheDocument() // sin dato, no se pinta (R11)
    expect(within(tarjeta).getByText(/Fuentes: .*Banxico 2026-T3/)).toBeInTheDocument()
    await usuario.click(within(tarjeta).getByRole("button", { name: /Ver ficha completa de Zacatecas/ }))
    expect(pedidos).toContain("/api/ficha/32")
    expect(await screen.findByRole("region", { name: "Ficha de Zacatecas" })).toBeInTheDocument()
    expect(screen.queryByRole("dialog", { name: "Zacatecas en cifras" })).not.toBeInTheDocument()
  })

  it("el panel de ámbitos dice que se despliega", async () => {
    montar()
    const cabeza = await screen.findByRole("button", { name: /Ámbitos/ })
    expect(cabeza).toHaveAttribute("aria-expanded", "true")
    expect(cabeza.querySelector("svg")).not.toBeNull()
  })

  it("el menú lleva a las demás pantallas", async () => {
    const usuario = userEvent.setup()
    const { navegar } = montar()
    await usuario.click(screen.getByRole("button", { name: "Abrir menú" }))
    await usuario.click(await screen.findByRole("link", { name: "Encuestas" }))
    expect(navegar).toHaveBeenCalledWith("/encuestas")
  })

  it("«Ver ficha» abre la ficha del municipio en el panel, con resumen y una pestaña por ámbito", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await usuario.click(await screen.findByRole("button", { name: "polígono Apulco" }))
    await usuario.click(within(screen.getByRole("dialog", { name: "Apulco" })).getByRole("button", { name: "Ver ficha" }))
    const ficha = await screen.findByRole("region", { name: "Ficha de Apulco" })
    expect(within(ficha).getByText("329.6 km²")).toBeInTheDocument()
    expect(await within(ficha).findByText("Gobierna (Ayuntamiento 2024)")).toBeInTheDocument()
    expect(within(ficha).getByText("PRI · PAN · PRD, 50.3 %")).toBeInTheDocument()
    expect(within(ficha).getByText("Localidades").nextSibling?.textContent).toBe("sin dato")
    expect(within(ficha).getByRole("tab", { name: "Conectividad" })).toHaveAttribute("aria-selected", "true")
    const cifra = within(ficha).getByRole("article", { name: "Viviendas con internet" })
    expect(within(cifra).getByText("40.1 %")).toBeInTheDocument()
    expect(within(cifra).getByText("(Zacatecas: 70.2 %)")).toBeInTheDocument()
    expect(within(cifra).getByText("−30.1 puntos frente al estado")).toBeInTheDocument()
    // C-07: 40.1 % de 1,234 viviendas ≈ 490.
    expect(within(cifra).getByText("≈ 490 viviendas")).toBeInTheDocument()
    expect(within(cifra).getByText(/Lugar 2 de 2/)).toBeInTheDocument()
    expect(within(cifra).getByText("Precisión baja (CV de 30% o más)")).toBeInTheDocument()
    expect(within(cifra).getByTestId("franja")).toHaveTextContent("franja 40.1 de 40.1,75.7")
    expect(within(ficha).getByText(/la base oficial de la cifra 2020 está por confirmar/)).toBeInTheDocument()
    expect(screen.queryByRole("dialog", { name: "Apulco" })).not.toBeInTheDocument()
    expect(mapa.props?.seleccionado).toBe("32002")

    await usuario.click(within(ficha).getByRole("tab", { name: "Seguridad" }))
    expect(within(ficha).getByRole("article", { name: "Hogares desplazados" })).toBeInTheDocument()
  })

  it("el buscador de la ficha muestra las cifras de cualquier ámbito sin acentos y Escape regresa a las pestañas (C-27)", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await usuario.click(await screen.findByRole("button", { name: "polígono Apulco" }))
    await usuario.click(screen.getByRole("button", { name: "Ver ficha" }))
    const ficha = await screen.findByRole("region", { name: "Ficha de Apulco" })
    const campo = within(ficha).getByRole("searchbox", { name: "Buscar una cifra en la ficha" })
    // «desplazamiento» está en la pestaña de Seguridad, que no es la abierta; se encuentra igual.
    await usuario.type(campo, "DESPLAZAMIENTO")
    const encontradas = within(ficha).getByRole("region", { name: "Cifras encontradas" })
    expect(within(encontradas).getByRole("status")).toHaveTextContent("1 cifra")
    expect(within(encontradas).getByRole("article", { name: "Hogares desplazados" })).toBeInTheDocument()
    expect(within(ficha).queryByRole("tab", { name: "Conectividad" })).not.toBeInTheDocument()
    // Por ámbito, sin acentos: «poblacion» da la cifra de Población.
    await usuario.clear(campo)
    await usuario.type(campo, "poblacion viviendas")
    expect(within(ficha).getByRole("article", { name: "Viviendas particulares habitadas" })).toBeInTheDocument()
    await usuario.clear(campo)
    await usuario.type(campo, "frijol")
    expect(within(ficha).getByRole("status")).toHaveTextContent("Sin coincidencias en la ficha.")
    await usuario.type(campo, "{Escape}")
    expect(within(ficha).getByRole("tab", { name: "Conectividad" })).toBeInTheDocument()
  })

  it("cada cifra dice de dónde sale: fuente, licencia, archivo, huella y fechas", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await usuario.click(await screen.findByRole("button", { name: "polígono Apulco" }))
    await usuario.click(screen.getByRole("button", { name: "Ver ficha" }))
    const cifra = await screen.findByRole("article", { name: "Viviendas con internet" })
    await usuario.click(within(cifra).getByRole("button", { name: "De dónde sale este dato" }))
    const origen = await screen.findByRole("dialog", { name: "De dónde sale este dato" })
    expect(await within(origen).findByText(/Términos de libre uso/)).toBeInTheDocument()
    expect(within(origen).getByText("conjunto_de_datos_eic2025.zip")).toBeInTheDocument()
    expect(within(origen).getByText("ab12cd34ef56…")).toBeInTheDocument()
    expect(within(origen).getByText(/22 de septiembre de 2026/)).toBeInTheDocument()
    expect(pedidos).toContain("/api/dato/7")
  })

  it("«Ámbitos» regresa del panel de la ficha a los indicadores", async () => {
    const usuario = userEvent.setup()
    await montarConIndicador()
    await usuario.click(await screen.findByRole("button", { name: "polígono Apulco" }))
    await usuario.click(screen.getByRole("button", { name: "Ver ficha" }))
    await screen.findByRole("region", { name: "Ficha de Apulco" })
    await usuario.click(screen.getByRole("button", { name: "Volver a ámbitos" }))
    expect(screen.queryByRole("region", { name: "Ficha de Apulco" })).not.toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Viviendas con internet" })).toBeChecked()
  })
})

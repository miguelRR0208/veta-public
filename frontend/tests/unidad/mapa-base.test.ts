import { describe, expect, it, vi } from "vitest"

import { estiloMapaBase, tiposDisponibles } from "../../src/mapa/estilos"
import { veloFueraDe } from "../../src/territorial/velo"
import { cargarManifiesto, leerManifiesto, type ManifiestoMapaBase } from "../../src/mapa/manifiesto"

const ORIGEN = "http://127.0.0.1:5173"

function capa(archivo: string, atribucion: string) {
  return {
    archivo,
    sha256: "a".repeat(64),
    bytes: 10,
    origen: "x",
    fuente: "f",
    licencia: "l",
    atribucion,
    zoom_maximo: 12,
  }
}

const COMPLETO = {
  version: 1,
  generado: "2026-11-03T18:00:00+00:00",
  caja: [-105.42, 20.04, -99.74, 26.13],
  capas: {
    vectorial: capa("vectorial.pmtiles", "© OpenStreetMap · Protomaps"),
    relieve: capa("relieve.pmtiles", "Relieve: INEGI, Continuo de Elevaciones Mexicano"),
    satelite: capa("satelite.pmtiles", "Imagen: NASA Earth Observatory (Blue Marble: Next Generation)"),
    recursos: { ...capa("recursos", "Tipografías Noto Sans (OFL)"), zoom_maximo: null },
  },
}

const manifiesto = (): ManifiestoMapaBase => leerManifiesto(structuredClone(COMPLETO))

describe("manifiesto del mapa base", () => {
  it("acepta el que escribe preparar_mapa_base", () => {
    expect(manifiesto().caja).toEqual([-105.42, 20.04, -99.74, 26.13])
  })

  it.each([
    ["otra versión", { ...COMPLETO, version: 2 }],
    ["caja incompleta", { ...COMPLETO, caja: [1, 2, 3] }],
    ["capa sin crédito", { ...COMPLETO, capas: { vectorial: { archivo: "v.pmtiles" } } }],
    ["capa desconocida", { ...COMPLETO, capas: { calles: capa("c.pmtiles", "x") } }],
    ["archivo con ruta", { ...COMPLETO, capas: { vectorial: capa("../v.pmtiles", "x") } }],
    ["no es objeto", "texto"],
  ])("rechaza uno inválido: %s", (_, datos) => {
    expect(() => leerManifiesto(datos)).toThrow()
  })

  it("sin mapa base preparado (404) devuelve null", async () => {
    const pedir = vi.fn().mockResolvedValue(new Response("", { status: 404 }))
    await expect(cargarManifiesto(pedir)).resolves.toBeNull()
    expect(pedir).toHaveBeenCalledWith("/tiles/base/manifiesto.json", { credentials: "same-origin" })
  })

  it("con el mapa base preparado lo lee", async () => {
    const pedir = vi.fn().mockResolvedValue(new Response(JSON.stringify(COMPLETO), { status: 200 }))
    await expect(cargarManifiesto(pedir)).resolves.toMatchObject({ version: 1 })
  })

  it("un error del servidor no se confunde con «no hay mapa»", async () => {
    const pedir = vi.fn().mockResolvedValue(new Response("", { status: 500 }))
    await expect(cargarManifiesto(pedir)).rejects.toThrow("500")
  })
})

describe("estilos del mapa base (ADR-042)", () => {
  it("los dos estilos están disponibles solo con sus capas", () => {
    expect(tiposDisponibles(manifiesto())).toEqual(["verde", "real"])
    const sinSatelite = leerManifiesto({ ...COMPLETO, capas: { ...COMPLETO.capas, satelite: undefined } })
    expect(tiposDisponibles(sinSatelite)).toEqual(["verde"])
    expect(tiposDisponibles(leerManifiesto({ ...COMPLETO, capas: {} }))).toEqual([])
  })

  it("verde: Protomaps claro, en español, con el relieve debajo del agua y todo servido en local", () => {
    const estilo = estiloMapaBase("verde", manifiesto(), ORIGEN)
    expect(estilo.sources.protomaps).toMatchObject({
      type: "vector",
      url: `pmtiles://${ORIGEN}/tiles/base/vectorial.pmtiles`,
    })
    expect(estilo.sources.relieve).toMatchObject({ type: "raster", url: `pmtiles://${ORIGEN}/tiles/base/relieve.pmtiles` })
    expect(estilo.sources.satelite).toBeUndefined()
    expect(estilo.glyphs).toBe(`${ORIGEN}/tiles/base/recursos/fuentes/{fontstack}/{range}.pbf`)
    expect(estilo.sprite).toBe(`${ORIGEN}/tiles/base/recursos/iconos/light`)
    const ids = estilo.layers.map((c) => c.id)
    expect(ids.indexOf("relieve")).toBeGreaterThan(ids.indexOf("earth"))
    expect(ids.indexOf("relieve")).toBeLessThan(ids.indexOf("water"))
    const agua = estilo.layers.find((c) => c.id === "water")
    expect(agua && "paint" in agua ? agua.paint : undefined).toMatchObject({ "fill-color": "#80deea" })
    expect(JSON.stringify(estilo.layers.find((c) => c.id === "places_locality"))).toContain("name:es")
  })

  it("verde: fuera de las teselas el fondo es del color de la tierra, no gris (C-03)", () => {
    const capas = estiloMapaBase("verde", manifiesto(), ORIGEN).layers
    const fondo = capas.find((c) => c.type === "background") as { paint: { "background-color": unknown } }
    const tierra = capas.find((c) => c.id === "earth") as { paint: { "fill-color": unknown } }
    expect(fondo.paint["background-color"]).toEqual(tierra.paint["fill-color"])
  })

  it("real: imagen satelital con relieve y solo los nombres de lugares y agua encima", () => {
    const estilo = estiloMapaBase("real", manifiesto(), ORIGEN)
    const ids = estilo.layers.map((c) => c.id)
    expect(ids.slice(0, 3)).toEqual(["fondo", "satelite", "relieve"])
    expect(ids.some((id) => id.startsWith("roads"))).toBe(false)
    expect(ids).toContain("places_locality")
    expect(estilo.sprite).toBe(`${ORIGEN}/tiles/base/recursos/iconos/dark`)
  })

  it("cada fuente lleva su crédito (OpenStreetMap, INEGI y NASA)", () => {
    const creditos = Object.values(estiloMapaBase("real", manifiesto(), ORIGEN).sources)
      .map((f) => ("attribution" in f ? f.attribution : ""))
      .join(" ")
    expect(creditos).toContain("OpenStreetMap")
    expect(creditos).toContain("INEGI")
    expect(creditos).toContain("NASA Earth Observatory")
  })

  it("sin relieve el estilo se arma igual", () => {
    const sinRelieve = leerManifiesto({ ...COMPLETO, capas: { ...COMPLETO.capas, relieve: undefined } })
    const estilo = estiloMapaBase("verde", sinRelieve, ORIGEN)
    expect(estilo.sources.relieve).toBeUndefined()
    expect(estilo.layers.some((c) => c.id === "relieve")).toBe(false)
  })

  it("no arma un estilo sin sus capas", () => {
    const sinSatelite = leerManifiesto({ ...COMPLETO, capas: { ...COMPLETO.capas, satelite: undefined } })
    expect(() => estiloMapaBase("real", sinSatelite, ORIGEN)).toThrow("satelite")
  })
})

describe("protocolo pmtiles", () => {
  it("se registra una sola vez en MapLibre, con el worker publicado por Vite", async () => {
    const addProtocol = vi.fn()
    const setWorkerUrl = vi.fn()
    vi.doMock("maplibre-gl", () => ({ addProtocol, setWorkerUrl }))
    const { registrarPmtiles } = await import("../../src/mapa/protocolo")
    registrarPmtiles()
    registrarPmtiles()
    expect(addProtocol).toHaveBeenCalledTimes(1)
    expect(addProtocol.mock.calls[0]?.[0]).toBe("pmtiles")
    expect(setWorkerUrl).toHaveBeenCalledTimes(1)
    expect(String(setWorkerUrl.mock.calls[0]?.[0])).toContain("maplibre-gl-worker")
    vi.doUnmock("maplibre-gl")
  })
})

describe("velo fuera del estado seleccionado", () => {
  const area = (anillo: number[][]) =>
    anillo.slice(1).reduce((suma, [x2 = 0, y2 = 0], i) => {
      const [x1 = 0, y1 = 0] = anillo[i] ?? []
      return suma + (x2 - x1) * (y2 + y1)
    }, 0)

  it("es el mundo con cada polígono de la entidad como hueco, en sentido contrario al exterior", () => {
    const horario = [[-103, 22], [-103, 23], [-102, 23], [-102, 22], [-103, 22]]
    const antihorario = [...horario].reverse()
    const velo = veloFueraDe({
      features: [
        { geometry: { type: "Polygon", coordinates: [horario] } },
        { geometry: { type: "MultiPolygon", coordinates: [[antihorario], [horario]] } },
      ],
    })
    const [exterior = [], ...huecos] = velo.features[0]?.geometry.coordinates ?? []
    expect(huecos).toHaveLength(3)
    for (const hueco of huecos) expect(Math.sign(area(hueco))).toBe(-Math.sign(area(exterior)))
  })

  it("sin entidades queda solo el rectángulo", () => {
    expect(veloFueraDe(null).features[0]?.geometry.coordinates).toHaveLength(1)
  })
})

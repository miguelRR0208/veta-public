/**
 * El mapa de MapLibre de la vista territorial: mapa base (ADR-042) más la coropleta de los municipios.
 *
 * Las capas propias van debajo de los nombres del mapa base, para que se sigan leyendo. Al cambiar de estilo
 * (verde o real) MapLibre borra todo lo agregado; por eso se vuelve a poner en cada `style.load`.
 * Sin WebGL no hay mapa: se avisa con `onError` y la vista de tabla sigue sirviendo.
 *
 * El estado (C-02, 12 nov 2026): antes de seleccionarlo, el mapa solo dibuja su contorno al pasar el cursor; un
 * clic o un toque lo selecciona (`onSeleccionarEstado`). Con `relleno` en falso los municipios no se pintan
 * (sin indicador elegido), pero se pueden tocar. Con el estado seleccionado, lo de fuera se atenúa con un velo
 * (`entidades-velo`) y su perímetro lleva un halo blanco: así resalta frente al resto del país.
 *
 * Seleccionado (C-15, 13 nov 2026), el contorno del estado y la división municipal van en negro. Solo se tocan las
 * entidades que manda la API (hoy, Zacatecas): las demás son parte del mapa base y no se seleccionan.
 *
 * El mapa se explora libremente (C-03, corregido el 12 nov 2026): sin `maxBounds`. El fondo gris de fuera de
 * las teselas se evita en el estilo (ver `mapa/estilos.ts`).
 */
import {
  type ExpressionSpecification,
  type GeoJSONSource,
  LngLatBounds,
  type MapGeoJSONFeature,
  Map as MapaMaplibre,
  type StyleSpecification,
} from "maplibre-gl"

import { veloFueraDe } from "./velo"
import "maplibre-gl/dist/maplibre-gl.css"
import { forwardRef, useEffect, useImperativeHandle, useRef } from "react"

import { registrarPmtiles } from "../mapa/protocolo"
import { COLOR_SIN_DATO } from "./formato"

export interface ControlMapa {
  restaurarVista(): void
  alNorte(): void
  enfocar(cvegeo: string): void
}

export interface ColeccionTerritorios {
  type: "FeatureCollection"
  features: { type: "Feature"; id?: string; geometry: unknown; properties: { cvegeo: string; nombre: string } }[]
}

export interface ColeccionMunicipios {
  type: "FeatureCollection"
  features: { type: "Feature"; id?: string; geometry: unknown; properties: { cvegeo: string; nombre: string; clase: number | null } }[]
}

export interface CapaVisible {
  /** Nombre de la capa en la tesela (localidades, cobertura_movil, red_carretera). */
  id: string
  /** URL pmtiles:// de la tesela, con el origen. */
  url: string
  tipo: "circulo" | "relleno" | "linea"
  color: string
  /** Opacidad de 0 a 1. */
  opacidad: number
  visible: boolean
}

interface Props {
  estiloBase: StyleSpecification | null
  municipios: ColeccionMunicipios | null
  /** Contorno de las entidades: se resalta al pasar el cursor y, al tocarlo, selecciona el estado. */
  entidades?: ColeccionTerritorios | null
  /** Con el estado seleccionado su contorno queda fijo y ya no se puede tocar para seleccionarlo. */
  estadoActivo?: boolean
  /** Falso = municipios sin color (todavía no hay indicador). */
  relleno?: boolean
  onSeleccionarEstado?: () => void
  /** Contornos sin relleno encima de las zonas (distritos locales en UI-06). */
  contornos?: { type: "FeatureCollection"; features: unknown[] } | null
  /** Si cambia, el mapa vuelve a encuadrar las zonas (al bajar del estado a las secciones de un municipio). */
  claveEncuadre?: string
  etiqueta?: string
  coloresClases: string[]
  /** Clases que llevan trama diagonal encima del color (segmento «recuperable»). */
  tramas?: number[]
  relieve: boolean
  limites: boolean
  seleccionado: string | null
  /** Teselas PMTiles de E7 (PanelCapas): se ponen debajo de los nombres, como las propias. */
  capas?: CapaVisible[]
  onSeleccionar: (cvegeo: string | null, punto: { x: number; y: number } | null) => void
  onError: (mensaje: string) => void
}

const FUENTE = "municipios"
const RELLENO = "municipios-relleno"
const BORDE = "municipios-borde"
const SELECCION = "municipios-seleccion"
const TRAMA = "municipios-trama"
const IMAGEN_TRAMA = "trama-diagonal"
const CONTORNOS = "contornos"
const CONTORNOS_LINEA = "contornos-linea"
const ENTIDADES = "entidades"
const ENTIDADES_TOQUE = "entidades-toque"
const ENTIDADES_BORDE = "entidades-borde"
const ENTIDADES_HALO = "entidades-halo"
const ENTIDADES_VELO = "entidades-velo"
const OPACIDAD_VELO = 0.5
const OPACIDAD_RELLENO = 0.72
const SELECCIONADO = "#C8102E"
const TINTA = "#1A222D"
const NEGRO = "#000000"
const ESTILO_SIN_BASE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: "fondo", type: "background", paint: { "background-color": "#EEF2F6" } }],
}
// Encuadre que deja libres los paneles: en escritorio, el de ámbitos a la izquierda, los botones a la derecha y
// la leyenda abajo; en el teléfono, la tarjeta de arriba, los botones y la hoja inferior.
export function margenDelEncuadre(ancho: number) {
  return ancho >= 768 ? { top: 40, left: 380, right: 80, bottom: 200 } : { top: 128, left: 16, right: 64, bottom: 220 }
}

function colorPorClase(colores: string[]): ExpressionSpecification | string {
  if (colores.length === 0) return COLOR_SIN_DATO
  const pares = colores.flatMap((color, clase) => [clase, color])
  return ["match", ["coalesce", ["get", "clase"], -1], ...pares, COLOR_SIN_DATO] as unknown as ExpressionSpecification
}

/** Trama diagonal de 8 × 8 px: líneas blancas semitransparentes sobre el color de la clase. */
function imagenTrama() {
  const lado = 8
  const datos = new Uint8Array(lado * lado * 4)
  for (let y = 0; y < lado; y++)
    for (let x = 0; x < lado; x++) {
      const linea = (x + y) % lado < 2
      datos.set(linea ? [255, 255, 255, 200] : [0, 0, 0, 0], (y * lado + x) * 4)
    }
  return { width: lado, height: lado, data: datos }
}

function cajaDe(coordenadas: unknown, caja: LngLatBounds | null = null): LngLatBounds | null {
  if (!Array.isArray(coordenadas)) return caja
  if (typeof coordenadas[0] === "number" && typeof coordenadas[1] === "number") {
    const punto: [number, number] = [coordenadas[0], coordenadas[1]]
    return caja ? caja.extend(punto) : new LngLatBounds(punto, punto)
  }
  return coordenadas.reduce<LngLatBounds | null>((acumulada, parte) => cajaDe(parte, acumulada), caja)
}

const PINTURA_OPACIDAD: Record<CapaVisible["tipo"], "circle-opacity" | "fill-opacity" | "line-opacity"> = {
  circulo: "circle-opacity",
  relleno: "fill-opacity",
  linea: "line-opacity",
}

/**
 * Pone (o actualiza) las teselas PMTiles en el mapa, debajo de los nombres del mapa base, como las
 * capas propias. La capa de la tesela se llama como la capa (Tippecanoe `-l <capa>`, Sesión 3).
 * Al cambiar de estilo MapLibre borra todo lo agregado, así que se vuelve a poner en cada `style.load`.
 */
function aplicarCapas(mapa: MapaMaplibre, capas: CapaVisible[], aplicadas: Set<string>) {
  const vigentes = new Set(capas.map((c) => c.id))
  for (const id of [...aplicadas]) {
    if (vigentes.has(id)) continue
    const capaId = `tesela-${id}-capa`
    if (mapa.getLayer(capaId)) mapa.removeLayer(capaId)
    if (mapa.getSource(`tesela-${id}`)) mapa.removeSource(`tesela-${id}`)
    aplicadas.delete(id)
  }
  for (const capa of capas) {
    const fuenteId = `tesela-${capa.id}`
    const capaId = `${fuenteId}-capa`
    const nombres = mapa.getStyle().layers.find((c) => c.type === "symbol")?.id
    if (!mapa.getSource(fuenteId)) {
      mapa.addSource(fuenteId, { type: "vector", url: capa.url })
      if (capa.tipo === "circulo") {
        mapa.addLayer(
          { id: capaId, type: "circle", source: fuenteId, "source-layer": capa.id, paint: { "circle-color": capa.color, "circle-radius": 3, "circle-opacity": capa.opacidad } },
          nombres,
        )
      } else if (capa.tipo === "relleno") {
        mapa.addLayer(
          { id: capaId, type: "fill", source: fuenteId, "source-layer": capa.id, paint: { "fill-color": capa.color, "fill-opacity": capa.opacidad } },
          nombres,
        )
      } else {
        mapa.addLayer(
          { id: capaId, type: "line", source: fuenteId, "source-layer": capa.id, paint: { "line-color": capa.color, "line-width": 2, "line-opacity": capa.opacidad } },
          nombres,
        )
      }
      aplicadas.add(capa.id)
    }
    mapa.setLayoutProperty(capaId, "visibility", capa.visible ? "visible" : "none")
    mapa.setPaintProperty(capaId, PINTURA_OPACIDAD[capa.tipo], capa.opacidad)
  }
}

export const MapaTerritorial = forwardRef<ControlMapa, Props>(function MapaTerritorial(props, ref) {
  const contenedor = useRef<HTMLDivElement>(null)
  const mapa = useRef<MapaMaplibre | null>(null)
  const actuales = useRef(props)
  actuales.current = props
  const encuadrado = useRef<string | boolean>(false)
  // Teselas que ya se pusieron en el mapa: al quitar una de las props se borra su fuente y su capa.
  const capasAplicadas = useRef<Set<string>>(new Set())
  const estiloAplicado = useRef(props.estiloBase)
  // Listo desde `style.load` hasta el siguiente setStyle. (isStyleLoaded() también es falso mientras una
  // fuente carga, y entonces los datos que llegan en ese momento no se aplicarían nunca.)
  const estiloListo = useRef(false)

  const margen = () => margenDelEncuadre(contenedor.current?.clientWidth ?? 1024)

  // Encuadra las zonas dibujadas o, si aún no hay (estado sin seleccionar), las entidades.
  const encuadre = (): LngLatBounds | null => {
    const p = actuales.current
    const datos = p.municipios && p.municipios.features.length > 0 ? p.municipios : p.entidades
    return datos ? datos.features.reduce<LngLatBounds | null>((c, f) => cajaDe((f.geometry as { coordinates?: unknown }).coordinates, c), null) : null
  }
  // Entidad bajo el cursor mientras el estado no está seleccionado.
  const encima = useRef<string | null>(null)

  useImperativeHandle(ref, () => ({
    restaurarVista() {
      const caja = encuadre()
      if (caja) mapa.current?.fitBounds(caja, { padding: margen(), bearing: 0, pitch: 0 })
    },
    alNorte() {
      mapa.current?.resetNorthPitch()
    },
    enfocar(cvegeo: string) {
      const municipio = actuales.current.municipios?.features.find((f) => f.properties.cvegeo === cvegeo)
      const caja = municipio ? cajaDe((municipio.geometry as { coordinates?: unknown }).coordinates) : null
      if (caja) mapa.current?.fitBounds(caja, { padding: margen(), maxZoom: 11 })
    },
  }))

  // Pone (o vuelve a poner) la fuente y las capas propias y aplica las props actuales.
  const aplicar = () => {
    const m = mapa.current
    if (!m || !estiloListo.current) return
    const p = actuales.current
    const datos = (p.municipios ?? { type: "FeatureCollection", features: [] }) as unknown as Parameters<GeoJSONSource["setData"]>[0]
    const fuente = m.getSource<GeoJSONSource>(FUENTE)
    if (fuente) {
      fuente.setData(datos)
    } else {
      m.addSource(FUENTE, { type: "geojson", data: datos, promoteId: "cvegeo" })
      const nombres = m.getStyle().layers.find((c) => c.type === "symbol")?.id
      m.addLayer({ id: RELLENO, type: "fill", source: FUENTE, paint: { "fill-opacity": OPACIDAD_RELLENO } }, nombres)
      if (!m.hasImage(IMAGEN_TRAMA)) m.addImage(IMAGEN_TRAMA, imagenTrama())
      m.addLayer({ id: TRAMA, type: "fill", source: FUENTE, paint: { "fill-pattern": IMAGEN_TRAMA } }, nombres)
      m.addLayer({ id: BORDE, type: "line", source: FUENTE, paint: { "line-color": "#1A222D", "line-width": 0.8, "line-opacity": 0.7 } }, nombres)
      m.addLayer({ id: SELECCION, type: "line", source: FUENTE, paint: { "line-color": SELECCIONADO, "line-width": 2.5 } }, nombres)
    }
    const contornos = (p.contornos ?? { type: "FeatureCollection", features: [] }) as unknown as Parameters<GeoJSONSource["setData"]>[0]
    const fuenteContornos = m.getSource<GeoJSONSource>(CONTORNOS)
    if (fuenteContornos) {
      fuenteContornos.setData(contornos)
    } else {
      m.addSource(CONTORNOS, { type: "geojson", data: contornos })
      const nombres = m.getStyle().layers.find((c) => c.type === "symbol")?.id
      m.addLayer(
        { id: CONTORNOS_LINEA, type: "line", source: CONTORNOS, paint: { "line-color": "#1A222D", "line-width": 2, "line-dasharray": [2, 1.5] } },
        nombres,
      )
    }
    const entidades = (p.entidades ?? { type: "FeatureCollection", features: [] }) as unknown as Parameters<GeoJSONSource["setData"]>[0]
    const fuenteEntidades = m.getSource<GeoJSONSource>(ENTIDADES)
    const velo = veloFueraDe(p.entidades) as unknown as Parameters<GeoJSONSource["setData"]>[0]
    if (fuenteEntidades) {
      fuenteEntidades.setData(entidades)
      m.getSource<GeoJSONSource>(ENTIDADES_VELO)?.setData(velo)
    } else {
      m.addSource(ENTIDADES, { type: "geojson", data: entidades, promoteId: "cvegeo" })
      m.addSource(ENTIDADES_VELO, { type: "geojson", data: velo })
      const nombres = m.getStyle().layers.find((c) => c.type === "symbol")?.id
      // El velo va debajo de los municipios: atenúa el mapa base fuera del estado, no los datos.
      m.addLayer({ id: ENTIDADES_VELO, type: "fill", source: ENTIDADES_VELO, paint: { "fill-color": "#FFFFFF", "fill-opacity": OPACIDAD_VELO } }, RELLENO)
      m.addLayer({ id: ENTIDADES_HALO, type: "line", source: ENTIDADES, paint: { "line-color": "#FFFFFF", "line-width": 7, "line-opacity": 0.85 } }, nombres)
      // Relleno invisible: solo sirve para tocar el estado (MapLibre consulta capas con opacidad 0).
      m.addLayer({ id: ENTIDADES_TOQUE, type: "fill", source: ENTIDADES, paint: { "fill-color": "#1A222D", "fill-opacity": 0 } }, nombres)
      m.addLayer({ id: ENTIDADES_BORDE, type: "line", source: ENTIDADES, paint: { "line-color": "#1A222D", "line-width": 3, "line-opacity": 0.95 } }, nombres)
    }
    const activo = p.estadoActivo ?? true
    m.setLayoutProperty(ENTIDADES_TOQUE, "visibility", activo ? "none" : "visible")
    m.setLayoutProperty(ENTIDADES_VELO, "visibility", activo && (p.entidades?.features.length ?? 0) > 0 ? "visible" : "none")
    const filtroBorde: ExpressionSpecification | null = activo ? null : ["==", ["get", "cvegeo"], encima.current ?? ""]
    m.setFilter(ENTIDADES_BORDE, filtroBorde)
    m.setFilter(ENTIDADES_HALO, filtroBorde)
    m.setPaintProperty(ENTIDADES_BORDE, "line-color", activo ? NEGRO : TINTA)
    m.setPaintProperty(BORDE, "line-color", activo ? NEGRO : TINTA)
    m.setPaintProperty(BORDE, "line-opacity", activo ? 0.9 : 0.7)
    m.setPaintProperty(RELLENO, "fill-opacity", (p.relleno ?? true) ? OPACIDAD_RELLENO : 0)
    m.setPaintProperty(RELLENO, "fill-color", colorPorClase(p.coloresClases))
    aplicarCapas(m, p.capas ?? [], capasAplicadas.current)
    m.setFilter(TRAMA, ["in", ["coalesce", ["get", "clase"], -1], ["literal", p.tramas ?? []]])
    m.setLayoutProperty(BORDE, "visibility", p.limites ? "visible" : "none")
    m.setFilter(SELECCION, ["==", ["get", "cvegeo"], p.seleccionado ?? ""])
    if (m.getLayer("relieve")) m.setLayoutProperty("relieve", "visibility", p.relieve ? "visible" : "none")
    const objetivo = p.claveEncuadre ?? true
    // Con el estado seleccionado se encuadra solo con las zonas ya dibujadas (C-26): al tocar un municipio las zonas
    // se vacían mientras llegan sus secciones, y encuadrar entonces con el estado dejaba el mapa lejos.
    const hayQueEncuadrar = activo
      ? (p.municipios?.features.length ?? 0) > 0
      : (p.entidades?.features.length ?? 0) > 0
    if (encuadrado.current !== objetivo && hayQueEncuadrar) {
      const caja = encuadre()
      if (caja) {
        m.fitBounds(caja, { padding: margen(), animate: encuadrado.current !== false })
        encuadrado.current = objetivo
      }
    }
  }

  useEffect(() => {
    if (!contenedor.current) return
    registrarPmtiles()
    let instancia: MapaMaplibre
    try {
      instancia = new MapaMaplibre({
        container: contenedor.current,
        style: actuales.current.estiloBase ?? ESTILO_SIN_BASE,
        center: [-102.6, 23.3],
        zoom: 6.3,
        attributionControl: false,
        maxPitch: 0,
        renderWorldCopies: false,
        minZoom: 3,
      })
    } catch {
      actuales.current.onError("No se pudo iniciar el mapa: el navegador necesita WebGL. La vista de tabla sigue disponible.")
      return
    }
    mapa.current = instancia
    instancia.on("style.load", () => {
      estiloListo.current = true
      aplicar()
    })
    instancia.on("click", (evento) => {
      if (!(actuales.current.estadoActivo ?? true)) {
        const estado = instancia.queryRenderedFeatures(evento.point, { layers: [ENTIDADES_TOQUE] })[0]
        if (estado) actuales.current.onSeleccionarEstado?.()
        return
      }
      const elegido: MapGeoJSONFeature | undefined = instancia.queryRenderedFeatures(evento.point, { layers: [RELLENO] })[0]
      const cvegeo = elegido?.properties?.cvegeo
      actuales.current.onSeleccionar(typeof cvegeo === "string" ? cvegeo : null, typeof cvegeo === "string" ? evento.point : null)
    })
    instancia.on("mousemove", RELLENO, () => (instancia.getCanvas().style.cursor = "pointer"))
    instancia.on("mouseleave", RELLENO, () => (instancia.getCanvas().style.cursor = ""))
    instancia.on("mousemove", ENTIDADES_TOQUE, (evento) => {
      const cvegeo = evento.features?.[0]?.properties?.cvegeo
      instancia.getCanvas().style.cursor = "pointer"
      if (typeof cvegeo === "string" && cvegeo !== encima.current) {
        encima.current = cvegeo
        aplicar()
      }
    })
    instancia.on("mouseleave", ENTIDADES_TOQUE, () => {
      instancia.getCanvas().style.cursor = ""
      encima.current = null
      aplicar()
    })
    return () => {
      instancia.remove()
      mapa.current = null
    }
    // El mapa se crea una vez; los cambios llegan por los efectos de abajo.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (estiloAplicado.current === props.estiloBase) return
    estiloAplicado.current = props.estiloBase
    estiloListo.current = false
    mapa.current?.setStyle(props.estiloBase ?? ESTILO_SIN_BASE)
  }, [props.estiloBase])

  useEffect(aplicar, [
    props.municipios,
    props.entidades,
    props.estadoActivo,
    props.relleno,
    props.contornos,
    props.claveEncuadre,
    props.coloresClases,
    props.tramas,
    props.relieve,
    props.limites,
    props.seleccionado,
    props.capas,
  ])

  // Con teclado o lector de pantalla (C-15): el mapa se enfoca y Enter o la barra espaciadora seleccionan el estado.
  // También llega desde el lienzo de MapLibre, que se enfoca por su cuenta (el evento sube hasta aquí).
  const nombreEstado = props.entidades?.features[0]?.properties.nombre
  const porSeleccionar = props.estadoActivo === false && nombreEstado !== undefined
  const etiqueta = props.etiqueta ?? "Mapa de los municipios"
  return (
    <div
      ref={contenedor}
      className="mapa-lienzo"
      role="region"
      aria-label={porSeleccionar ? `${etiqueta}. Pulsa Enter para seleccionar ${nombreEstado}` : etiqueta}
      tabIndex={porSeleccionar ? 0 : undefined}
      onKeyDown={(evento) => {
        if (!porSeleccionar || (evento.key !== "Enter" && evento.key !== " ")) return
        evento.preventDefault()
        props.onSeleccionarEstado?.()
      }}
    />
  )
})


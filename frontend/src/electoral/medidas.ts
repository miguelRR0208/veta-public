/**
 * Qué se ve en el mapa de Resultados (C-23, 13 nov 2026): el porcentaje de un partido (como siempre), la
 * participación, la lista nominal o la planilla más votada (en el ayuntamiento, quién gobierna). Todo sale del
 * cómputo publicado; aquí solo se clasifica y se colorea.
 *
 * - Participación y lista nominal: cinco grupos por quintiles de los territorios del mapa, de gris a verde.
 * - Planilla: un color por el partido que la encabeza (el de más votos propios), con los colores con que se
 *   identifica a cada partido. El color nunca va solo: la leyenda y la ventana dicen el nombre (RT-17).
 */
import { cortesQuintiles, clasePorCortes } from "../campana/formato"
import type { Esquemas } from "../api/cliente"
import type { MapaElectoral } from "./datos"
import { coloresElectorales, type Eleccion, formatearEntero, formatearPorcentaje, nombreColumna } from "./formato"

export type Medida = "partido" | "participacion" | "lista" | "ganador"
export type Ganadores = Esquemas["GanadoresSalida"]
type Ganador = Ganadores["filas"][number]

export const MEDIDAS: { clave: Medida; nombre: string }[] = [
  { clave: "partido", nombre: "Votos de un partido" },
  { clave: "participacion", nombre: "Participación" },
  { clave: "lista", nombre: "Lista nominal" },
  { clave: "ganador", nombre: "Planilla más votada" },
]

/** Colores con que se identifica a cada partido; los locales y los demás, en gris. */
export const COLORES_PARTIDO: Record<string, string> = {
  morena: "#A3123A",
  pan: "#0B4EA2",
  pri: "#008C45",
  prd: "#E0B000",
  pt: "#D7261E",
  pvem: "#8CC63F",
  mc: "#F58025",
  naz: "#18A9B8",
  pes: "#5B2C83",
}
export const COLOR_OTRO = "#64748B"
export const COLOR_INDEPENDIENTE = "#334155"

export function colorPlanilla(g: Pick<Ganador, "principal" | "independiente">): string {
  if (g.independiente) return COLOR_INDEPENDIENTE
  return COLORES_PARTIDO[g.principal] ?? COLOR_OTRO
}

/** «PRI · PAN · PRD» con los nombres de la elección. */
export function nombrePlanilla(g: Pick<Ganador, "partidos">, eleccion: Eleccion | null): string {
  return g.partidos.map((p) => nombreColumna(p, eleccion)).join(" · ")
}

export function nombreMedida(medida: Medida, eleccion: Eleccion | null): string {
  if (medida === "ganador" && eleccion?.cargo === "ayuntamiento") return "Quién gobierna (planilla ganadora)"
  return MEDIDAS.find((m) => m.clave === medida)?.nombre ?? ""
}

export interface Clasificacion {
  colores: string[]
  clases: Map<string, number | null>
  muestras: { color: string; texto: string }[]
  titulo: string
  subtitulo: string
  nota: string | null
}

type Zona = MapaElectoral["features"][number]["properties"]

const UN_DECIMAL = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

function porQuintiles(zonas: Zona[], valor: (z: Zona) => number | null, texto: (n: number) => string) {
  const valores = zonas.flatMap((z) => (valor(z) === null ? [] : [valor(z) as number]))
  const { minimo, cortes } = cortesQuintiles(valores)
  const colores = coloresElectorales(cortes.length)
  const clases = new Map(zonas.map((z) => [z.clave, clasePorCortes(valor(z), cortes)]))
  const muestras = cortes.map((c, i) => ({
    color: colores[i] ?? COLOR_OTRO,
    texto: i === 0 ? `${texto(minimo ?? c)} a ${texto(c)}` : `más de ${texto(cortes[i - 1] ?? c)} a ${texto(c)}`,
  }))
  return { colores, clases, muestras }
}

/** Colores, clases y leyenda de una medida distinta del porcentaje de un partido. */
export function clasificar(medida: Exclude<Medida, "partido">, mapa: MapaElectoral, ganadores: Ganadores | null): Clasificacion {
  const zonas = mapa.features.map((f) => f.properties)
  const { eleccion, nivel } = mapa.metadatos
  const donde = nivel === "seccion" ? "secciones" : "municipios"
  if (medida === "participacion") {
    const q = porQuintiles(
      zonas,
      (z) => (z.resumen?.participacion ? Number(z.resumen.participacion) * 100 : null),
      (n) => `${UN_DECIMAL.format(n)} %`,
    )
    return {
      ...q,
      titulo: `Participación · ${eleccion.cargo_nombre} ${eleccion.anio}`,
      subtitulo: `Votos entre la lista nominal de la jornada, por ${donde.slice(0, -1)}; cinco grupos`,
      nota: "Sin casillas especiales ni anuladas, como el IEEZ.",
    }
  }
  if (medida === "lista") {
    const q = porQuintiles(zonas, (z) => z.resumen?.lista_nominal ?? null, (n) => formatearEntero(n))
    return {
      ...q,
      titulo: `Lista nominal · ${eleccion.cargo_nombre} ${eleccion.anio}`,
      subtitulo: `Personas en la lista nominal de la jornada, por ${donde.slice(0, -1)}; cinco grupos`,
      nota: null,
    }
  }
  const filas = new Map((ganadores?.filas ?? []).map((g) => [g.clave, g]))
  // Una clase por partido que encabeza alguna planilla ganadora, de la que gana más territorios a la que menos.
  const cuenta = new Map<string, { n: number; muestra: Ganador }>()
  for (const g of filas.values()) {
    const clave = g.independiente ? "independiente" : g.principal
    const previo = cuenta.get(clave)
    cuenta.set(clave, { n: (previo?.n ?? 0) + 1, muestra: previo?.muestra ?? g })
  }
  const orden = [...cuenta.entries()].sort((a, b) => b[1].n - a[1].n || a[0].localeCompare(b[0]))
  const indice = new Map(orden.map(([clave], i) => [clave, i]))
  const clases = new Map(
    zonas.map((z) => {
      const g = filas.get(z.clave)
      return [z.clave, g ? (indice.get(g.independiente ? "independiente" : g.principal) ?? null) : null]
    }),
  )
  return {
    colores: orden.map(([, { muestra }]) => colorPlanilla(muestra)),
    clases,
    muestras: orden.map(([clave, { n, muestra }]) => ({
      color: colorPlanilla(muestra),
      texto: `${clave === "independiente" ? "Candidatura independiente" : `${nombreColumna(clave, eleccion)} y sus coaliciones`}: ${n} ${donde}`,
    })),
    titulo: `${nombreMedida("ganador", eleccion)} · ${eleccion.cargo_nombre} ${eleccion.anio}`,
    subtitulo: "Color del partido que encabeza la planilla (el de más votos propios)",
    nota: ganadores?.nota ?? null,
  }
}

/** Texto de la planilla de una zona para la ventana: «PRI · PAN · PRD, 50.3 %». */
export function textoGanador(g: Ganador | undefined, eleccion: Eleccion | null): string | null {
  return g ? `${nombrePlanilla(g, eleccion)}, ${formatearPorcentaje(g.porcentaje)}` : null
}

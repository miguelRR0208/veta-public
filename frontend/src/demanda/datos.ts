/**
 * Lecturas y funciones puras de «Dolor y demanda» (UI-14, E11, sesión 5) y de la capa «Lo que se pide» del mapa.
 *
 * `/api/demanda` cuenta documentos públicos en los que se reporta una queja, una petición o un problema, por tema
 * y por municipio. El medio propio cuenta como cualquier otro medio, sin desglose (C-19, decisión del usuario del
 * 13 nov 2026: separarlo o quitarlo sería perder información). Es señal de quien publica, nunca encuesta (R10, R11); no trae
 * nombres de personas ni texto de las notas (R5). Con campaña activa trae además el cruce con los indicadores que
 * la campaña asignó a cada tema («coincidencia, no causa»). Conteos siempre absolutos (decisión 13).
 */
import { useEffect, useState } from "react"

import type { crearCliente, Esquemas } from "../api/cliente"
import { formatearFecha } from "../territorial/formato"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type DemandaEstatal = Esquemas["DemandaEstatalSalida"]
export type GrupoDemanda = Esquemas["GrupoSalida"]
export type CruceDemanda = Esquemas["CruceSalida"]
export type ProblemaDemanda = Esquemas["ProblemaSalida"]
export type ResumenMunicipio = Esquemas["ResumenMunicipioSalida"]
export type RedesDemanda = Esquemas["RedesSalida"]
export type PercepcionSobre = Esquemas["PercepcionSobreSalida"]

/** Filtro «Quién lo dice» (rediseño del 3 dic 2026). Es un filtro, no un apartado. */
export const QUIEN_DEMANDA = ["todos", "gente", "organizaciones", "medios_autoridades"] as const
export type QuienDemanda = (typeof QUIEN_DEMANDA)[number]
export const NOMBRE_QUIEN: Record<QuienDemanda, string> = {
  todos: "Todos",
  gente: "La gente",
  organizaciones: "Organizaciones",
  medios_autoridades: "Medios y autoridades",
}
/** Filtro «Fuente»: prensa (notas, videos y registros), redes (grupos públicos) o todas. */
export const FUENTES_DEMANDA = ["todas", "prensa", "redes"] as const
export type FuenteDemanda = (typeof FUENTES_DEMANDA)[number]
export const NOMBRE_FUENTE: Record<FuenteDemanda, string> = { todas: "Todas", prensa: "Prensa", redes: "Redes" }

/** Quién plantea las señales (formulada_por), en el orden en que se muestra el desglose. */
const NOMBRE_FORMULA: Record<string, string> = {
  ciudadania: "ciudadanía",
  organizacion: "organizaciones",
  autoridad: "autoridades",
  medio: "medios",
  no_se_sabe: "sin dato",
}

/** Periodos en meses hacia atrás; 0 es todo el historial. 12 por omisión (`meses_demanda`). */
export const PERIODOS_DEMANDA = [3, 6, 12, 0] as const
export type PeriodoDemanda = (typeof PERIODOS_DEMANDA)[number]
export const NOMBRE_PERIODO_DEMANDA: Record<PeriodoDemanda, string> = { 3: "3 meses", 6: "6 meses", 12: "12 meses", 0: "Todo" }
export const PERIODO_POR_OMISION: PeriodoDemanda = 12

/** `activa` falso = no se lee nada (la capa del mapa es otra). La clave incluye la campaña: el cruce es suyo. */
export function useDemandaEstatal(
  api: Api,
  activa: boolean,
  meses: PeriodoDemanda,
  campana: number | null = null,
  quien: QuienDemanda = "todos",
  fuente: FuenteDemanda = "todas",
): Lectura<DemandaEstatal> | null {
  const clave = activa ? `demanda|${meses}|${campana ?? ""}|${quien}|${fuente}` : null
  // Los filtros solo viajan si no son los de omisión (la capa del mapa pide sin ellos).
  const query = { meses, ...(quien === "todos" ? {} : { quien }), ...(fuente === "todas" ? {} : { fuente }) }
  const lectura = usePorClave(clave, () =>
    clave === null ? null : api.GET("/api/demanda", { params: { query } }).then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

/** Escritorio (≥ 768 px) con escucha: las tablas pasan a tarjetas en el teléfono. Sin `matchMedia`, escritorio. */
export function useEscritorio(): boolean {
  const consulta = "(min-width: 768px)"
  const [ancho, setAncho] = useState(() => window.matchMedia?.(consulta).matches ?? true)
  useEffect(() => {
    const m = window.matchMedia?.(consulta)
    if (!m) return
    const cambiar = () => setAncho(m.matches)
    m.addEventListener("change", cambiar)
    return () => m.removeEventListener("change", cambiar)
  }, [])
  return ancho
}

const numero = new Intl.NumberFormat("es-MX")
const contar = (n: number, uno: string, varios: string) => `${numero.format(n)} ${n === 1 ? uno : varios}`
export const textoSenales = (n: number) => contar(n, "señal", "señales")
export const textoFuentes = (n: number) => contar(n, "fuente", "fuentes")
export const textoMunicipios = (n: number) => contar(n, "municipio", "municipios")

/** «ciudadanía 3 · autoridades 1»: quién plantea el problema, de más a menos señales. */
export function desgloseQuien(quien: Record<string, number>): string {
  return Object.entries(quien)
    .filter(([, n]) => n > 0)
    .sort(([a, x], [b, y]) => y - x || a.localeCompare(b, "es"))
    .map(([clave, n]) => `${NOMBRE_FORMULA[clave] ?? clave} ${numero.format(n)}`)
    .join(" · ")
}

/** R-17: la marca por ausencia. «En lo recolectado»: puede faltar recolección, no queja. */
export const MARCA_SIN_VOZ = "Sin voz ciudadana registrada"

/** Marcas de un problema: «Persistente» (2 o más meses distintos), «Nuevo» (primera señal en 30 días) y, si
 * ninguna señal viene de la ciudadanía ni de organizaciones, «Sin voz ciudadana registrada» (R-17). */
export function marcasProblema(
  p: Pick<ProblemaDemanda, "persistente" | "nuevo"> & Partial<Pick<ProblemaDemanda, "sin_voz_ciudadana">>,
): string[] {
  return [
    ...(p.persistente ? ["Persistente"] : []),
    ...(p.nuevo ? ["Nuevo"] : []),
    ...(p.sin_voz_ciudadana ? [MARCA_SIN_VOZ] : []),
  ]
}

/** R-17 (9 dic 2026): las dos voces de un problema por separado, con señales y fuentes y sin porcentajes (la
 * proporción entre ellas dice sobre todo de dónde se recolectó). */
export function vocesProblema(p: Partial<Pick<ProblemaDemanda, "voces">>): { rotulo: string; texto: string }[] {
  const voces = p.voces ?? {}
  return [
    { clave: "gente", rotulo: "Lo dice la gente" },
    { clave: "autoridad_medio", rotulo: "Lo informa la autoridad o el medio" },
  ].flatMap(({ clave, rotulo }) => {
    const v = voces[clave]
    if (!v) return []
    return [{ rotulo, texto: v.senales === 0 ? "nada" : `${textoSenales(v.senales)} en ${textoFuentes(v.fuentes)}` }]
  })
}

/** «del 3 sep 2026 al 20 nov 2026», o la fecha sola si es una. */
export function textoFechas(primera: string, ultima: string): string {
  return primera === ultima ? formatearFecha(primera) : `del ${formatearFecha(primera)} al ${formatearFecha(ultima)}`
}

/** Los municipios de un problema, en lenguaje llano: hasta tres nombres y «y N más». */
export function nombresMunicipios(municipios: { municipio: string }[], visibles = 3): string {
  const nombres = municipios.map((m) => m.municipio).sort((a, b) => a.localeCompare(b, "es"))
  if (nombres.length <= visibles) return nombres.join(", ")
  return `${nombres.slice(0, visibles).join(", ")} y ${nombres.length - visibles} más`
}

/** El tono de la percepción, en palabras (el color nunca va solo). */
export const NOMBRE_TONO = { desfavorable: "En contra", mixto: "Mixto", favorable: "A favor" } as const

/** Clases de la capa: 0, 1, 2 y 3 o más documentos. */
export const CLASES_DEMANDA = [
  { texto: "0 documentos", color: "#FBF3E6" },
  { texto: "1 documento", color: "#F5CF96" },
  { texto: "2 documentos", color: "#E89A3C" },
  { texto: "3 o más documentos", color: "#9A5B0B" },
] as const

export function claseDemanda(documentos: number): number {
  return Math.min(Math.max(documentos, 0), CLASES_DEMANDA.length - 1)
}

/** El tema por omisión de la capa: el de más documentos (empate: por nombre); null si no hay demanda. */
export function temaPorOmision(d: DemandaEstatal): string | null {
  const [primero] = [...d.por_tema].sort((a, b) => b.documentos - a.documentos || a.nombre.localeCompare(b.nombre, "es"))
  return primero?.clave ?? null
}

/** Documentos de un tema por municipio (los que no aparecen tienen 0). */
export function documentosPorMunicipio(d: DemandaEstatal, tema: string | null): Map<string, { documentos: number }> {
  const grupo = d.por_tema.find((g) => g.clave === tema)
  return new Map((grupo?.detalle ?? []).map((c) => [c.clave, { documentos: c.documentos }]))
}

/** «12 documentos»: todos los medios juntos, incluido el medio propio (C-19). */
export function textoDocumentos(documentos: number): string {
  const n = new Intl.NumberFormat("es-MX")
  return `${n.format(documentos)} ${documentos === 1 ? "documento" : "documentos"}`
}

/** Rótulo del sentido del indicador: cuál es el lado adverso. */
export function textoSentido(sentido: string): string {
  if (sentido === "mas_es_mejor") return "Más alto es mejor: el quintil adverso es el más bajo"
  if (sentido === "mas_es_peor") return "Más alto es peor: el quintil adverso es el más alto"
  return sentido
}

export function rutaMapaDemanda(tema: string | null): string {
  const q = new URLSearchParams({ capa: "demanda" })
  if (tema) q.set("tema", tema)
  return `/territorial?${q.toString()}`
}

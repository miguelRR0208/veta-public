/**
 * Volumen de notas sin captura (C-38): lectura de `/api/entorno/volumen` y sus textos. Son las notas de prensa que
 * la recolección automática encontró, contadas por semana según la búsqueda que las trajo (actor, tema y
 * municipio) y por medio. Es un conteo automático de notas, nunca una encuesta (R10, R11): nadie las ha leído. El
 * medio propio va aparte (R8). Lo usan la pestaña «Volumen» de UI-08, un bloque de UI-14 y una línea de UI-01.
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"
import { formatearFecha } from "../territorial/formato"

type Api = ReturnType<typeof crearCliente>
export type Volumen = Esquemas["VolumenSalida"]
export type SerieVolumen = Esquemas["SerieVolumenSalida"]
export type PicoVolumen = Esquemas["PicoVolumenSalida"]
export type CruceVolumen = Esquemas["CruceVolumenSalida"]

/** `activa` falso = no se lee. La lectura es pública: no depende de la campaña. */
export function useVolumen(api: Api, activa: boolean): Lectura<Volumen> | null {
  const clave = activa ? "volumen" : null
  const lectura = usePorClave(clave, () => (clave === null ? null : api.GET("/api/entorno/volumen").then(({ data }) => data)))
  return clave === null ? null : lectura
}

const entero = new Intl.NumberFormat("es-MX")

/** «12 notas (3 de medio propio)»: el medio propio siempre aparte (R8). */
export function textoNotas(notas: number, medioPropio = 0): string {
  const base = `${entero.format(notas)} ${notas === 1 ? "nota" : "notas"}`
  return medioPropio > 0 ? `${base} (${entero.format(medioPropio)} de medio propio)` : base
}

/** Día del corte: cuándo encontró VETA la nota más reciente (hora local del equipo). */
export function textoCorte(corte: string | null | undefined): string {
  if (!corte) return "Corte: todavía no hay notas recolectadas."
  const dia = new Date(corte).toLocaleDateString("es-MX", { day: "numeric", month: "short", year: "numeric" })
  return `Corte: última nota encontrada el ${dia}.`
}

/** El rótulo obligatorio en una línea: aviso, fuente y corte. */
export function textoRotulo(v: Pick<Volumen, "aviso" | "fuente" | "corte">): string {
  return `${v.aviso}. Fuente: ${v.fuente}. ${textoCorte(v.corte)}`
}

/** La línea del panorama: la última semana cerrada, con su absoluto y el tema con más notas. */
export function textoSemana(v: Pick<Volumen, "ultima_cerrada" | "notas_en_curso">): string {
  const u = v.ultima_cerrada
  const semana = `Semana del ${formatearFecha(u.semana)} al ${formatearFecha(u.fin)} (la última cerrada)`
  const enCurso = v.notas_en_curso > 0 ? ` Van ${textoNotas(v.notas_en_curso)} en la semana en curso.` : ""
  if (u.notas === 0) return `${semana}: ninguna nota nueva.${enCurso}`
  const tema = u.tema ? `; el tema con más notas fue «${u.tema_nombre ?? u.tema}» (${entero.format(u.tema_notas)})` : ""
  return `${semana}: ${textoNotas(u.notas, u.medio_propio)} ${u.notas === 1 ? "nueva" : "nuevas"}${tema}.${enCurso}`
}

const DIMENSION: Record<string, string> = { total: "Todas las notas", actor: "Actor", tema: "Tema", municipio: "Municipio" }
const decimal = (n: number) => n.toLocaleString("es-MX", { maximumFractionDigits: 1 })

/** Una oración por pico, con sus absolutos (independientes: sin medio propio). */
export function textoPico(p: PicoVolumen): string {
  const sujeto = p.dimension === "total" ? DIMENSION.total : `${DIMENSION[p.dimension] ?? p.dimension} «${p.nombre}»`
  const notas = `${entero.format(p.notas)} ${p.notas === 1 ? "nota independiente" : "notas independientes"}`
  return `${sujeto}: ${notas} en la semana del ${formatearFecha(p.semana)}, contra ${p.previos.join(" y ")} antes (promedio ${decimal(p.promedio)}).`
}

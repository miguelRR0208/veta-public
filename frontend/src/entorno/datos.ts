/**
 * Lecturas de «Entorno político» (UI-08, primera parte; E8, sesión 7): trayectoria pública y verificador de
 * cifras de un actor, más la agrupación del verificador por indicador (función pura).
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type Trayectoria = Esquemas["TrayectoriaSalida"]
export type RegistroTrayectoria = Esquemas["RegistroTrayectoriaSalida"]
export type Consistencia = Esquemas["ConsistenciaSalida"]
export type Cifra = Esquemas["CifraCotejadaSalida"]
export type ValorOficial = Esquemas["ValorOficialSalida"]

export function useTrayectoria(api: Api, actor: string | null): Lectura<Trayectoria> | null {
  const lectura = usePorClave(actor, (a) =>
    a === null ? null : api.GET("/api/trayectoria/{actor}", { params: { path: { actor: a } } }).then(({ data }) => data),
  )
  return actor === null ? null : lectura
}

export function useConsistencia(api: Api, actor: string | null): Lectura<Consistencia> | null {
  const lectura = usePorClave(actor, (a) =>
    a === null ? null : api.GET("/api/consistencia/{actor}", { params: { path: { actor: a } } }).then(({ data }) => data),
  )
  return actor === null ? null : lectura
}

export const SIN_TEMA = "sin_tema"

/** El tema por el que se agrupa un registro (contrato 1.4): el de su fuente oficial o, si no, el de las palabras. */
export const temaDe = (r: RegistroTrayectoria): string => (r.tema_origen === SIN_TEMA ? SIN_TEMA : r.tema)

/** Temas de la trayectoria de más a menos registros; «sin tema» al final. Cada grupo dice de dónde salió su tema
 * (la fuente oficial o la regla de palabras): si hay de los dos, cuenta el más frecuente. */
export function temasOrdenados(t: Trayectoria): { tema: string; origen: string; registros: RegistroTrayectoria[] }[] {
  const grupos = new Map<string, RegistroTrayectoria[]>()
  for (const r of t.registros) grupos.set(temaDe(r), [...(grupos.get(temaDe(r)) ?? []), r])
  return [...grupos.entries()]
    .map(([tema, registros]) => {
      const deFuente = registros.filter((r) => r.tema_origen === "fuente").length
      return {
        tema,
        origen: tema === SIN_TEMA ? SIN_TEMA : deFuente * 2 >= registros.length ? "fuente" : "palabras",
        registros: [...registros].sort((a, b) => b.fecha.localeCompare(a.fecha)),
      }
    })
    .sort((a, b) => Number(a.tema === SIN_TEMA) - Number(b.tema === SIN_TEMA) || b.registros.length - a.registros.length)
}

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

/** La fecha con la precisión que da la fuente: «2019» si solo hay año, «sep 2012» si solo hay mes. */
export function fechaRegistro(fecha: string, precision: string, completa: (f: string) => string): string {
  const [anio, mes] = fecha.split("-")
  if (precision === "anio") return anio ?? fecha
  if (precision === "mes") return `${MESES[Number(mes) - 1] ?? mes} ${anio}`
  return completa(fecha)
}

export interface GrupoIndicador {
  indicador: string
  nombre: string
  /** El valor oficial más reciente que usó el cotejo del grupo (fuente, periodo y fechas). */
  oficial: ValorOficial | null
  cifras: Cifra[]
}

/**
 * Verificador agrupado por indicador (guía de diseño, 10 nov): los grupos con indicador ligado primero, de más a
 * menos cifras; las que no tienen indicador ligado van aparte, por motivo, al final («sin fuente oficial»).
 */
export function agruparCifras(cifras: readonly Cifra[]): { grupos: GrupoIndicador[]; sinIndicador: Cifra[] } {
  const grupos = new Map<string, Cifra[]>()
  const sinIndicador: Cifra[] = []
  for (const c of cifras) {
    if (c.indicador) grupos.set(c.indicador, [...(grupos.get(c.indicador) ?? []), c])
    else sinIndicador.push(c)
  }
  const porFecha = (a: Cifra, b: Cifra) => b.fecha_cita.localeCompare(a.fecha_cita)
  return {
    grupos: [...grupos.entries()]
      .map(([indicador, lista]) => {
        const valores = lista.flatMap((c) => c.valores_oficiales).sort((a, b) => b.fin.localeCompare(a.fin))
        const oficial = valores[0] ?? null
        return { indicador, nombre: oficial?.indicador_nombre ?? indicador, oficial, cifras: [...lista].sort(porFecha) }
      })
      .sort((a, b) => b.cifras.length - a.cifras.length || a.nombre.localeCompare(b.nombre, "es")),
    sinIndicador: [...sinIndicador].sort((a, b) => (a.motivo ?? "").localeCompare(b.motivo ?? "") || porFecha(a, b)),
  }
}

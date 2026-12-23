/**
 * Capas PMTiles del mapa (E7, Sesión 4, ADR-004): qué forma tiene cada capa en el mapa y cómo se
 * presenta en el panel. Las tres capas son las del dominio `territorial/dominio/teselas.py`; una
 * capa que el servidor genere y el cliente no conozca no se inventa: se muestra sin vista en el mapa.
 */
import type { Esquemas } from "../api/cliente"

export type CapaTesela = Esquemas["CapaSalida"]
export type TipoCapaMapa = "circulo" | "relleno" | "linea"

interface DescripcionCapa {
  tipo: TipoCapaMapa
  ambito: string
  definicion: string
  color: string
}

const DESCRIPCIONES: Record<string, DescripcionCapa> = {
  localidades: {
    tipo: "circulo",
    ambito: "poblacion",
    definicion: "Localidades del ITER 2020, con su ámbito urbano o rural y su población. Puntos.",
    color: "#2B6CB0",
  },
  cobertura_movil: {
    tipo: "relleno",
    ambito: "conectividad",
    definicion: "Cobertura móvil por operador y tecnología (CRT). Solo agregados públicos.",
    color: "#005A36",
  },
  red_carretera: {
    tipo: "linea",
    ambito: "conectividad",
    definicion: "Red federal pavimentada (SICT, Red Nacional de Caminos 2025).",
    color: "#64748B",
  },
}

const ORDEN_AMBITOS = ["poblacion", "conectividad"]
/** Orden canónico de las capas dentro de cada ámbito (el del dominio, teselas.py). */
const ORDEN_CAPAS = ["localidades", "cobertura_movil", "red_carretera"]

export const NOMBRE_AMBITO: Record<string, string> = {
  poblacion: "Población",
  conectividad: "Conectividad",
  otros: "Otras capas",
}

const NOMBRE_CAPA: Record<string, string> = {
  localidades: "Localidades",
  cobertura_movil: "Cobertura móvil",
  red_carretera: "Red carretera",
}

/** Nombre legible de una capa (sin guiones bajos). */
export function nombreDeCapa(nombre: string): string {
  return NOMBRE_CAPA[nombre] ?? nombre
}

function descripcion(nombre: string): DescripcionCapa {
  const vista = DESCRIPCIONES[nombre]
  if (!vista) throw new Error(`capa de teselas desconocida: «${nombre}»`)
  return vista
}

export function tipoDeCapa(nombre: string): TipoCapaMapa {
  return descripcion(nombre).tipo
}

export function definicionDeCapa(nombre: string): string {
  return descripcion(nombre).definicion
}

export function ambitoDeCapa(nombre: string): string {
  return descripcion(nombre).ambito
}

export function colorDeCapa(nombre: string): string {
  return descripcion(nombre).color
}

/** La vista de una capa en el mapa, o null si el cliente no la conoce (sin inventar su tipo). */
export function vistaDeCapa(capa: { capa: string }): DescripcionCapa | null {
  return DESCRIPCIONES[capa.capa] ?? null
}

/** Las capas agrupadas por ámbito, en el orden del panel; lo desconocido va al final. */
export function agruparCapas(nombres: string[]): { ambito: string; capas: string[] }[] {
  const grupos = new Map<string, string[]>()
  for (const nombre of nombres) {
    const ambito = DESCRIPCIONES[nombre]?.ambito ?? "otros"
    const grupo = grupos.get(ambito) ?? []
    grupo.push(nombre)
    grupos.set(ambito, grupo)
  }
  const orden = (ambito: string) => {
    const i = ORDEN_AMBITOS.indexOf(ambito)
    return i === -1 ? ORDEN_AMBITOS.length : i
  }
  const ordenCapa = (nombre: string) => {
    const i = ORDEN_CAPAS.indexOf(nombre)
    return i === -1 ? ORDEN_CAPAS.length : i
  }
  return [...grupos.entries()]
    .sort(([a], [b]) => orden(a) - orden(b))
    .map(([ambito, capas]) => ({ ambito, capas: [...capas].sort((a, b) => ordenCapa(a) - ordenCapa(b)) }))
}

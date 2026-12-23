/**
 * Comparador de municipios (UI-05, E7 Sesión 4, RF-M1-05): lógica pura.
 * La matriz pone los indicadores en filas y los territorios en columnas (C-44); la exportación a CSV
 * saca exactamente lo que se muestra (R11: cada cifra con su fuente y su fecha de corte).
 */
import type { Esquemas } from "../api/cliente"

export type Comparacion = Esquemas["CompararSalida"]
export type TerritorioComparado = Esquemas["TerritorioComparadoSalida"]
export type FilaComparada = Esquemas["FilaCompararSalida"]
export type ValorComparado = Esquemas["ValorComparadoSalida"]

export const MIN_TERRITORIOS = 2
export const MAX_TERRITORIOS = 4

/** null = válido; si no, el motivo en texto llano. */
export function validarTerritorios(claves: string[]): string | null {
  const limpias = claves.map((c) => c.trim()).filter((c) => c !== "")
  if (limpias.length < MIN_TERRITORIOS) return "Elige al menos 2 territorios para comparar"
  if (limpias.length > MAX_TERRITORIOS) return "El comparador admite como mucho 4 territorios"
  if (new Set(limpias).size !== limpias.length) return "No repitas un territorio"
  return null
}

const NOMBRE_MARCA: Record<string, string> = {
  precision_baja: "Precisión baja",
  cuestionado: "Cuestionado",
  ruptura_metodologica: "Ruptura metodológica",
  dato_viejo: "Dato viejo",
  estimado: "Estimado",
  incompleto: "Incompleto",
  suma_fuera_tolerancia: "Suma fuera de tolerancia",
}

/** Las marcas de calidad de un dato en texto llano (R11: nunca se ocultan). */
export function etiquetaMarca(marca: string): string {
  return NOMBRE_MARCA[marca] ?? marca.replaceAll("_", " ")
}

/** Q10: un dato estatal nunca se presenta como municipal. */
export function etiquetaPresentacion(presentacion: string): string {
  if (presentacion === "municipal") return "Dato municipal"
  if (presentacion === "estatal") return "Dato estatal"
  if (presentacion === "sin_dato") return "Sin dato municipal"
  return "Sin dato"
}

const nivelEnTexto = (nivel: string) => (nivel === "entidad" ? "Entidad" : nivel === "municipio" ? "Municipio" : nivel)

function escaparCsv(campo: string): string {
  return /[";\n\r]/.test(campo) ? `"${campo.replaceAll('"', '""')}"` : campo
}

/** Una fila del CSV por cada indicador y territorio, en el mismo orden de la pantalla. */
export function construirCsv(comparacion: Comparacion): string {
  const lineas = ["Indicador;Clave;Periodo;Territorio;Nivel;Valor;Presentación;Motivo;Fuente;Fecha de corte;Marcas"]
  const porCvegeo = new Map(comparacion.territorios.map((t) => [t.cvegeo, t]))
  for (const fila of comparacion.filas) {
    for (const valor of fila.valores) {
      const territorio = porCvegeo.get(valor.territorio)
      lineas.push(
        [
          fila.nombre,
          fila.indicador,
          fila.periodo ?? "",
          territorio?.nombre ?? valor.territorio,
          territorio ? nivelEnTexto(territorio.nivel) : "",
          valor.valor ?? "",
          etiquetaPresentacion(valor.presentacion),
          valor.motivo ?? fila.motivo ?? "",
          valor.fuente ?? fila.fuente ?? "",
          valor.fecha_corte ?? "",
          (valor.marcas ?? []).map(etiquetaMarca).join(", "),
        ]
          .map(escaparCsv)
          .join(";"),
      )
    }
  }
  return `${lineas.join("\n")}\n`
}

/** Nombre del archivo exportado, con la fecha de hoy (sin hora, para que no cambie en el día). */
export function nombreArchivoCsv(hoy: Date = new Date()): string {
  return `comparador-${hoy.toISOString().slice(0, 10)}.csv`
}

/** Descarga el CSV en el navegador (Blob + enlace temporal, sin salir de la página). */
export function descargarCsv(nombre: string, contenido: string): void {
  const blob = new Blob([contenido], { type: "text/csv;charset=utf-8" })
  const url = URL.createObjectURL(blob)
  const enlace = document.createElement("a")
  enlace.href = url
  enlace.download = nombre
  document.body.appendChild(enlace)
  enlace.click()
  enlace.remove()
  URL.revokeObjectURL(url)
}

/** Letras de identidad de los territorios elegidos: la letra va siempre con el nombre (el color no es el único indicador). */
export const LETRAS_TERRITORIO = ["A", "B", "C", "D"] as const

/** El valor como número, o null si no hay dato municipal o no es una cifra. */
export function valorNumerico(valor: ValorComparado): number | null {
  if (valor.presentacion === "sin_dato" || valor.valor === null || valor.valor === undefined || valor.valor === "") return null
  const n = Number(valor.valor)
  return Number.isFinite(n) ? n : null
}

/**
 * Los territorios con el valor más alto y con el más bajo de la fila (los empates se marcan todos).
 * Con menos de dos cifras, o si todas son iguales, no se marca nada. Dice «más alto» y «más bajo»,
 * nunca «mejor» o «peor» (R11).
 */
export function extremosFila(fila: FilaComparada): { altos: string[]; bajos: string[] } {
  const cifras = fila.valores.flatMap((v) => {
    const n = valorNumerico(v)
    return n === null ? [] : [{ territorio: v.territorio, n }]
  })
  if (cifras.length < 2) return { altos: [], bajos: [] }
  const max = Math.max(...cifras.map((c) => c.n))
  const min = Math.min(...cifras.map((c) => c.n))
  if (max === min) return { altos: [], bajos: [] }
  return {
    altos: cifras.filter((c) => c.n === max).map((c) => c.territorio),
    bajos: cifras.filter((c) => c.n === min).map((c) => c.territorio),
  }
}

/** Largo de la barra (0 a 100) proporcional a la cifra más grande de la fila, en valor absoluto. */
export function proporcionBarra(fila: FilaComparada, valor: ValorComparado): number {
  const n = valorNumerico(valor)
  if (n === null) return 0
  const tope = Math.max(...fila.valores.map((v) => Math.abs(valorNumerico(v) ?? 0)))
  return tope === 0 ? 0 : Math.round((Math.abs(n) / tope) * 1000) / 10
}

/** Agrupa las filas por ámbito, en el orden en que aparece cada uno; lo que no se reconoce va a «Otros». */
export function agruparPorAmbito(
  filas: FilaComparada[],
  ambitoDe: ReadonlyMap<string, string>,
): { ambito: string; filas: FilaComparada[] }[] {
  const grupos = new Map<string, FilaComparada[]>()
  for (const fila of filas) {
    const ambito = ambitoDe.get(fila.indicador) ?? "Otros"
    grupos.set(ambito, [...(grupos.get(ambito) ?? []), fila])
  }
  return [...grupos].map(([ambito, f]) => ({ ambito, filas: f }))
}

/**
 * Fuente y fecha de corte de una fila. Si son las mismas en todos los territorios con dato, van una vez bajo
 * el nombre del indicador; si difieren, van en cada celda (R11).
 */
export function origenDeFila(fila: FilaComparada): {
  fuente: string | null
  corte: string | null
  fuenteComun: boolean
  corteComun: boolean
} {
  const conDato = fila.valores.filter((v) => v.presentacion !== "sin_dato")
  const fuentes = new Set(conDato.map((v) => v.fuente ?? fila.fuente ?? "").filter((f) => f !== ""))
  const cortes = new Set(conDato.map((v) => v.fecha_corte ?? "").filter((c) => c !== ""))
  return {
    fuente: fuentes.size === 1 ? ([...fuentes][0] ?? null) : fuentes.size === 0 ? (fila.fuente ?? null) : null,
    corte: cortes.size === 1 ? ([...cortes][0] ?? null) : null,
    fuenteComun: fuentes.size <= 1,
    corteComun: cortes.size <= 1,
  }
}

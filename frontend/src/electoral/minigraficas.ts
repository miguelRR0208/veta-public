/**
 * Gráficas pequeñas de la matriz partido × elección y de la fuerza territorial (C-11, 13 nov 2026).
 *
 * Solo la elección escogida en el mapa (decisión del usuario, 13 nov: sin comparar 2021 contra 2024): cómo le
 * fue a cada partido. Barras horizontales: los nombres se leen enteros en el panel y en el teléfono. La tabla
 * completa, con todas las elecciones, sigue debajo, plegada, como equivalente accesible (RT-17). Describen
 * resultados publicados: no son encuesta ni predicción.
 */
import type { Fuerza, ResultadoTerritorio } from "./datos"
import { columnasMatriz, type Eleccion, etiquetaEleccion, nombreColumna } from "./formato"

/** Partidos en la gráfica de la matriz y municipios en la de fuerza. */
export const MAXIMO_PARTIDOS = 8
export const MAXIMO_MUNICIPIOS = 10
/** De la elección más antigua a la más reciente (la última es la más fuerte). */
const COLORES = ["#CBD5E1", "#8DA2BB", "#005A36"]
const ALTO_FILA = 26

export interface Serie {
  nombre: string
  valores: (number | null)[]
}

export interface DatosMini {
  titulo: string
  categorias: string[]
  series: Serie[]
  descripcion: string
}

const enPuntos = (fraccion: string | null | undefined) => {
  if (fraccion === null || fraccion === undefined || fraccion === "") return null
  const n = Number(fraccion)
  return Number.isFinite(n) ? Math.round(n * 1000) / 10 : null
}

/** Porcentaje por partido en las elecciones del mismo cargo, para el territorio de la matriz. */
export function datosMatriz(resultado: ResultadoTerritorio, eleccion: Eleccion | null): DatosMini | null {
  if (!eleccion) return null
  const filas = resultado.elecciones.filter((e) => e.eleccion.id === eleccion.id && e.resumen)
  if (filas.length === 0) return null
  const ultima = filas.at(-1)?.eleccion ?? eleccion
  const partidos = columnasMatriz(filas.map((f) => f.resumen)).slice(0, MAXIMO_PARTIDOS)
  const series = filas.map((f) => ({
    nombre: `${f.eleccion.anio}${f.resumen?.estimado ? "*" : ""}`,
    valores: partidos.map((p) => enPuntos(f.resumen?.porcentajes[p])),
  }))
  return {
    titulo: `${etiquetaEleccion(eleccion)}: % por partido`,
    categorias: partidos.map((p) => nombreColumna(p, ultima)),
    series,
    descripcion:
      `Barras: porcentaje de la votación por partido en ${resultado.nombre}, ${etiquetaEleccion(eleccion)}. ` +
      "La tabla completa, con todas las elecciones, está debajo.",
  }
}

/** Los municipios donde el partido saca más en la elección elegida, con sus otras elecciones del mismo cargo. */
export function datosFuerza(fuerza: Fuerza, eleccion: Eleccion | null, partidoNombre: string | null): DatosMini | null {
  if (!eleccion) return null
  const referencia = fuerza.elecciones.find((e) => e.id === eleccion.id)
  const elecciones = referencia ? [referencia] : []
  if (!referencia) return null
  const clave = String(referencia.id)
  const primeros = fuerza.municipios
    .filter((m) => enPuntos(m.valores[clave]) !== null)
    .sort((a, b) => (enPuntos(b.valores[clave]) ?? 0) - (enPuntos(a.valores[clave]) ?? 0) || a.nombre.localeCompare(b.nombre, "es"))
    .slice(0, MAXIMO_MUNICIPIOS)
  if (primeros.length === 0) return null
  const series = elecciones.map((e) => ({
    nombre: String(e.anio),
    valores: primeros.map((m) => enPuntos(m.valores[String(e.id)])),
  }))
  const quien = partidoNombre ?? "el partido"
  return {
    titulo: `Donde ${quien} saca más: ${etiquetaEleccion(referencia)}`,
    categorias: primeros.map((m) => m.nombre),
    series,
    descripcion:
      `Barras: los ${primeros.length} municipios donde ${quien} obtuvo más votos en ${etiquetaEleccion(referencia)}. ` +
      "La tabla completa está debajo.",
  }
}

/** Opción de ECharts: barras horizontales, la primera categoría arriba. */
export function opcionMini(datos: DatosMini) {
  const colores = COLORES.slice(-datos.series.length)
  return {
    animation: false,
    color: colores,
    grid: { left: 4, right: 40, top: datos.series.length > 1 ? 28 : 8, bottom: 4, containLabel: true },
    legend: datos.series.length > 1 ? { top: 0, left: 0, itemWidth: 12, itemHeight: 10, textStyle: { fontSize: 12 } } : undefined,
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v: unknown) => (typeof v === "number" ? `${v} %` : "No compitió") },
    xAxis: { type: "value", max: 100, axisLabel: { fontSize: 11, formatter: "{value} %" }, splitLine: { lineStyle: { color: "#E2E8F0" } } },
    yAxis: { type: "category", inverse: true, data: datos.categorias, axisLabel: { fontSize: 12, color: "#1A222D" }, axisTick: { show: false } },
    series: datos.series.map((s) => ({
      name: s.nombre,
      type: "bar",
      data: s.valores,
      barMaxWidth: 12,
      label: { show: datos.series.length === 1, position: "right", fontSize: 11, formatter: "{c} %" },
    })),
  }
}

/** Alto del lienzo según las filas y las series. */
export const altoMini = (datos: DatosMini) =>
  datos.categorias.length * ALTO_FILA * Math.max(1, datos.series.length * 0.75) + (datos.series.length > 1 ? 40 : 16)

/**
 * Franja de los municipios (UI-04, decisión del 3 nov): cada municipio con dato es un punto gris sobre una
 * línea; el elegido va resaltado y el valor estatal es una línea de referencia. Colores de la paleta de
 * gráficos de la guía: el municipio en la serie 1 y los demás en el gris de referencia.
 *
 * Se dibuja en SVG, sin ECharts (RB-01): la ficha monta una franja por cifra y el buscador puede mostrar cientos.
 * Aquí solo se calculan las posiciones, en porcentaje del ancho, para que el SVG se estire sin deformar los puntos.
 */
import { formatearValor } from "../formato"

export const GRIS = "#64748B"
export const RESALTADO = "#C8102E"
export const GRAFITO = "#1A222D"

/** Margen a cada lado de la franja, en porcentaje del ancho. */
const ORILLA = 2

export interface DatosFranja {
  valores: string[]
  valor: string | null
  estatal: string | null
  nombre: string
  unidad: string
}

export interface GeometriaFranja {
  /** Posición horizontal (0 a 100) de cada municipio con dato. */
  puntos: number[]
  /** Posición del municipio elegido, o `null` sin dato. */
  propio: number | null
  /** Posición del valor estatal, o `null` sin dato. */
  estatal: number | null
  descripcion: string
}

export function geometriaFranja({ valores, valor, estatal, nombre, unidad }: DatosFranja): GeometriaFranja {
  const numeros = valores.map(Number).filter(Number.isFinite)
  const propio = valor === null ? null : Number(valor)
  const estado = estatal === null ? null : Number(estatal)
  const todos = [...numeros, ...(propio === null ? [] : [propio]), ...(estado === null ? [] : [estado])]
  const minimo = todos.length ? Math.min(...todos) : 0
  const maximo = todos.length ? Math.max(...todos) : 1
  const holgura = (maximo - minimo || Math.abs(maximo) || 1) * 0.04
  const desde = minimo - holgura
  const tramo = maximo + holgura - desde
  const x = (n: number) => Math.round((ORILLA + ((n - desde) / tramo) * (100 - 2 * ORILLA)) * 100) / 100

  // A media oración, «sin dato» va en minúscula.
  const texto = (v: string | null) => {
    const s = formatearValor(v, unidad)
    return s === "Sin dato" ? "sin dato" : s
  }
  const partes = [`${nombre}: ${texto(valor)}.`]
  if (estatal !== null) partes.push(`Zacatecas: ${texto(estatal)}.`)
  if (numeros.length) {
    const menor = texto(String(Math.min(...numeros)))
    const mayor = texto(String(Math.max(...numeros)))
    partes.push(`Los ${numeros.length} municipios con dato van de ${menor} a ${mayor}.`)
  }

  return {
    puntos: numeros.map(x),
    propio: propio === null || !Number.isFinite(propio) ? null : x(propio),
    estatal: estado === null || !Number.isFinite(estado) ? null : x(estado),
    descripcion: partes.join(" "),
  }
}

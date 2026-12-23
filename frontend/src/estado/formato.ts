/**
 * Cifras de «Mi estado». Llegan como texto decimal exacto y solo se redondean al mostrarlas; un dato que
 * falta se escribe «Sin dato», nunca cero (R11).
 */
import { formatearValor } from "../territorial/formato"
import type { Titular } from "./datos"

const numero = (decimales: number) => new Intl.NumberFormat("es-MX", { minimumFractionDigits: 0, maximumFractionDigits: decimales })

export const SIN_DATO = "Sin dato"

/** Un valor de una gráfica: hasta un decimal, con separador de miles. */
export function cifra(valor: string | null | undefined): string {
  if (valor === null || valor === undefined || valor === "") return SIN_DATO
  const n = Number(valor)
  return Number.isFinite(n) ? numero(1).format(n) : SIN_DATO
}

/** La cifra protagonista en dos piezas: «1.68» y «millones»; debajo va el número completo. */
export function cifraGrande(valor: string): { numero: string; escala: string; completo: string } {
  const n = Number(valor)
  const completo = numero(0).format(n)
  if (n >= 1_000_000) return { numero: numero(2).format(n / 1_000_000), escala: "millones", completo }
  if (n >= 10_000) return { numero: numero(1).format(n / 1_000), escala: "mil", completo }
  return { numero: completo, escala: "", completo }
}

/** «246.9 mil», «6.2 mil», «987»: para la leyenda y el globo del minimapa. */
export function enMiles(valor: number): string {
  if (valor >= 100_000) return `${numero(0).format(Math.round(valor / 1000))} mil`
  if (valor >= 1_000) return `${numero(1).format(valor / 1000)} mil`
  return numero(0).format(valor)
}

/** La cifra de una casilla del mosaico, separada de su unidad para darle otro tamaño. */
export function cifraTitular(t: Pick<Titular, "valor" | "unidad">): { valor: string; unidad: string } {
  if (t.unidad === "porcentaje") return { valor: numero(1).format(Number(t.valor)), unidad: "%" }
  return { valor: formatearValor(t.valor, t.unidad), unidad: "" }
}

/** Marca de calidad en palabras: «precision_baja» → «precisión baja». */
const MARCAS: Record<string, string> = {
  precision_baja: "precisión baja",
  preliminar: "cifra preliminar",
  suma_fuera_tolerancia: "el total publicado no cuadra con la suma de sus partes",
  estimado: "estimado",
  ruptura_serie: "ruptura de serie",
}
export const nombreMarca = (clave: string) => MARCAS[clave] ?? clave.replaceAll("_", " ")

/**
 * Color de marca configurable por campaña (decisión del 2 nov 2026, ON-05). Estados, grafito y paleta de
 * gráficos son fijos; solo la marca cambia. Se acepta un color si el texto blanco encima cumple AA (4.5:1),
 * porque la marca se usa en botones primarios.
 */
import { contraste } from "./contraste"

export const COLOR_MARCA_POR_DEFECTO = "#C8102E"
const CONTRASTE_MINIMO = 4.5
const HEX = /^#[0-9A-Fa-f]{6}$/

export function esColorDeMarcaValido(color: string): boolean {
  return HEX.test(color) && contraste(color, "#FFFFFF") >= CONTRASTE_MINIMO
}

export function oscurecer(hex: string, fraccion: number): string {
  const n = Number.parseInt(hex.slice(1), 16)
  const canales = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => Math.round(c * (1 - fraccion)))
  return `#${canales.map((c) => c.toString(16).padStart(2, "0")).join("").toUpperCase()}`
}

/** Aplica la marca como variables CSS. Devuelve false si el color no era válido y se usó el de por defecto. */
export function aplicarColorMarca(color: string | null, raiz: HTMLElement = document.documentElement): boolean {
  const valido = color === null || esColorDeMarcaValido(color)
  const elegido = color !== null && valido ? color : COLOR_MARCA_POR_DEFECTO
  raiz.style.setProperty("--marca", elegido)
  raiz.style.setProperty("--marca-hover", oscurecer(elegido, 0.15))
  return valido
}

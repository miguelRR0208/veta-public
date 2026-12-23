/** Capas del mapa que se pueden abrir por la dirección (`/territorial?capa=…`). Lo desconocido se ignora. */
import type { CapaMapa } from "../territorial/Partes"

const CAPAS: readonly CapaMapa[] = ["indicadores", "resultados", "demanda", "segmentos", "prioridad", "escenarios", "cobertura"]

export function capaDeConsulta(valor: string | null): CapaMapa | null {
  return CAPAS.find((c) => c === valor) ?? null
}

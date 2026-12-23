/**
 * Piezas visuales de UI-08 (rediseño del 16 nov 2026): franja de cifras, filas de barra proporcional con la cifra
 * escrita, desplegable de valores y la insignia de verificación. Todo lleva su texto: el color nunca es el único
 * indicador. Solo reacomoda datos que ya llegan (R11).
 */
import type { ReactNode } from "react"

import { VERIFICACION } from "./rotulos"

/** Cifra grande con su rótulo y su detalle. `acento` pinta la cifra en verde (la destacada). */
export function Kpi({
  valor,
  rotulo,
  detalle,
  acento = false,
  titulo = false,
}: {
  valor: ReactNode
  rotulo: string
  detalle?: ReactNode
  acento?: boolean
  /** El rótulo es un encabezado de nivel 3 (celdas de la ficha). */
  titulo?: boolean
}) {
  return (
    <div className="ento-kpi" data-acento={acento || undefined}>
      {titulo ? <h3 className="ento-kpi-rotulo">{rotulo}</h3> : <p className="ento-kpi-rotulo">{rotulo}</p>}
      <p className="ento-kpi-valor">{valor}</p>
      {detalle && <div className="ento-kpi-detalle">{detalle}</div>}
    </div>
  )
}

export function Kpis({ children, oscuro = false }: { children: ReactNode; oscuro?: boolean }) {
  return (
    <div className="ento-kpis" data-oscuro={oscuro || undefined}>
      {children}
    </div>
  )
}

export type Tono = "marino" | "azul" | "verde" | "gris"

/** Fila de ranking: etiqueta, barra proporcional a `max` y la cifra escrita al lado. */
export function BarraFila({
  etiqueta,
  valor,
  max,
  texto,
  tono = "marino",
  sub,
}: {
  etiqueta: ReactNode
  valor: number
  max: number
  texto?: ReactNode
  tono?: Tono
  sub?: ReactNode
}) {
  const ancho = max > 0 && valor > 0 ? Math.max(2, Math.min(100, (valor / max) * 100)) : 0
  return (
    <li className="ento-barra">
      <span className="ento-barra-et">
        {etiqueta}
        {sub && <span className="ento-barra-sub">{sub}</span>}
      </span>
      <span className="ento-barra-pista" aria-hidden="true">
        <span className="ento-barra-relleno" data-tono={tono} style={{ width: `${ancho}%` }} />
      </span>
      <span className="ento-barra-num">{texto ?? valor}</span>
    </li>
  )
}

/** Tabla completa plegada: la alternativa accesible de la visualización. */
export function Plegable({ resumen = "Ver los valores", children }: { resumen?: string; children: ReactNode }) {
  return (
    <details className="ento-plegable">
      <summary>{resumen}</summary>
      {children}
    </details>
  )
}

const ICONO_VERIFICACION: Record<string, string> = { verificado: "✓", contradicho: "✕", por_verificar_audio: "?", por_verificar_fuente: "?" }

/** Estado de verificación de una cita o de un registro, con icono y texto. */
export function InsigniaVerificacion({ estado }: { estado: string }) {
  return (
    <span className="ento-verif" data-estado={estado}>
      <span aria-hidden="true">{ICONO_VERIFICACION[estado] ?? "•"}</span> {VERIFICACION[estado] ?? estado}
    </span>
  )
}

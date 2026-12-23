/**
 * Marcar una afirmación para revisión desde su cita (UI-08; RF-M3-05; decisión 7 del 1 dic: pasa del panel a
 * Entorno). Solo marca: VETA no responde ni interactúa (R6, R7). La nota no lleva nombres ni datos de personas
 * (R2, R4). Usa `GET/POST /api/entorno/marcas`; los catálogos son los dominios D-tipo y D-motivo de marca de
 * revisión (`dom_tipo_marca_revision`, `dom_motivo_marca_revision`).
 */
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { usePorClave } from "../territorial/datos"
import { MOTIVO_MARCA, TIPO_MARCA } from "./rotulos"

type Api = ReturnType<typeof crearCliente>

export interface Revision {
  /** Sin campaña activa no se puede marcar (la marca es de la campaña). */
  activa: boolean
  /** Claves de las afirmaciones con una marca vigente (estado «marcada»). */
  marcadas: ReadonlySet<string>
  marcar: (clave: string, tipo: string, motivo: string, nota: string) => Promise<string | null>
}

/** Lee las marcas de la campaña una vez y suma las que se hacen en la pantalla (sin releer ni parpadear). */
export function useRevision(api: Api, campana: number | null): Revision {
  const [nuevas, setNuevas] = useState<ReadonlySet<string>>(new Set())
  const lectura = usePorClave(campana, (c) => (c === null ? null : api.GET("/api/entorno/marcas").then(({ data }) => data)))
  const leidas = lectura.estado === "listo" ? lectura.datos.marcas.filter((m) => m.objeto_tipo === "afirmacion" && m.estado === "marcada").map((m) => m.objeto_clave) : []
  return {
    activa: campana !== null,
    marcadas: new Set([...leidas, ...nuevas]),
    marcar: async (clave, tipo, motivo, nota) => {
      const { error, response } = await api.POST("/api/entorno/marcas", { body: { tipo, motivo, objeto_tipo: "afirmacion", objeto_clave: clave, nota } })
      if (response.ok) {
        setNuevas((antes) => new Set([...antes, clave]))
        return null
      }
      const detalle = (error as { detail?: unknown } | undefined)?.detail
      return typeof detalle === "string" ? detalle : "No se pudo guardar la marca."
    },
  }
}

export function BotonRevision({ clave, revision }: { clave: string; revision: Revision }) {
  const [abierto, setAbierto] = useState(false)
  const [tipo, setTipo] = useState("posible_desinformacion")
  const [motivo, setMotivo] = useState("dato_contradicho")
  const [nota, setNota] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [guardando, setGuardando] = useState(false)
  // Al cerrar el formulario, el foco vuelve al botón (o al rótulo «En revisión»).
  const [volver, setVolver] = useState(false)
  if (!revision.activa) return null
  if (revision.marcadas.has(clave)) {
    return (
      <span className="ento-marcada" tabIndex={volver ? -1 : undefined} ref={(el) => {
        if (volver) el?.focus()
      }}>
        <span aria-hidden="true">⚑</span> En revisión
      </span>
    )
  }
  if (!abierto) {
    return (
      <button type="button" className="ento-boton-marca" ref={(el) => {
        if (volver) el?.focus()
      }} onClick={() => setAbierto(true)}>
        <span aria-hidden="true">⚑</span> Marcar para revisión
      </button>
    )
  }
  return (
    <form
      className="ento-form-marca"
      onSubmit={async (e) => {
        e.preventDefault()
        setGuardando(true)
        const fallo = await revision.marcar(clave, tipo, motivo, nota)
        setGuardando(false)
        setError(fallo)
        if (!fallo) {
          setVolver(true)
          setAbierto(false)
        }
      }}
    >
      <label>
        Qué
        <select autoFocus value={tipo} onChange={(e) => setTipo(e.target.value)}>
          {Object.entries(TIPO_MARCA).map(([k, t]) => (
            <option key={k} value={k}>
              {t}
            </option>
          ))}
        </select>
      </label>
      <label>
        Por qué
        <select value={motivo} onChange={(e) => setMotivo(e.target.value)}>
          {Object.entries(MOTIVO_MARCA).map(([k, t]) => (
            <option key={k} value={k}>
              {t}
            </option>
          ))}
        </select>
      </label>
      <label>
        Nota (sin nombres de personas)
        <input value={nota} maxLength={300} onChange={(e) => setNota(e.target.value)} />
      </label>
      <span className="ento-form-acciones">
        <button type="submit" disabled={guardando}>
          {guardando ? "Guardando…" : "Marcar"}
        </button>
        <button
          type="button"
          onClick={() => {
            setVolver(true)
            setAbierto(false)
          }}
        >
          Cancelar
        </button>
      </span>
      {error && (
        <span className="aviso aviso-critico" role="alert">
          {error}
        </span>
      )}
    </form>
  )
}

/**
 * «Lo que destaca» en la ficha del municipio (UI-04; RF-M1-04; E5, decisiones AF y AJ; diseño del 6 nov).
 * Bloque bajo el resumen, antes de las pestañas: hasta cinco renglones en texto llano (el resto, con «Ver
 * todos»); cada uno lleva a la pestaña de su indicador. Sigue la configuración de la campaña activa (lugares
 * extremos y percentil de cambio): sin campaña, un aviso breve y no se pide nada. Describe, no interpreta (R11).
 */
import { useState } from "react"

import type { crearCliente, Esquemas } from "../../api/cliente"
import { usePorClave } from "../datos"

type Api = ReturnType<typeof crearCliente>
type Destacado = Esquemas["DestacadoSalida"]

export const MAXIMO_DESTACADOS = 5
const TITULO = "terr-destaca-titulo"

interface Props {
  api: Api
  cvegeo: string
  campanaId: number | null
  /** La pestaña (ámbito) donde está el indicador; null si la ficha no lo muestra. */
  ambitoDe: (indicador: string) => string | null
  irA: (ambito: string) => void
}

function Renglon({ d, ambito, irA }: { d: Destacado; ambito: string | null; irA: (ambito: string) => void }) {
  const contenido = (
    <>
      <span>{d.explicacion}</span>
      {d.marcas.map((m) => (
        <span key={m} className="dis-insignia dis-propio terr-destaca-marca">
          {m.replaceAll("_", " ")}
        </span>
      ))}
    </>
  )
  return (
    <li>
      {ambito ? (
        <button type="button" className="terr-destaca-boton" onClick={() => irA(ambito)}>
          {contenido}
          <span aria-hidden="true" className="terr-destaca-flecha">
            ›
          </span>
        </button>
      ) : (
        <p className="terr-destaca-texto">{contenido}</p>
      )}
    </li>
  )
}

export function LoQueDestaca({ api, cvegeo, campanaId, ambitoDe, irA }: Props) {
  const [todos, setTodos] = useState(false)
  const clave = campanaId === null ? null : `${campanaId}|${cvegeo}`
  const lectura = usePorClave(clave, () =>
    clave === null ? null : api.GET("/api/destacados/{cvegeo}", { params: { path: { cvegeo } } }).then(({ data }) => data),
  )

  let cuerpo
  if (clave === null) {
    cuerpo = <p className="texto-2">Elige una campaña para ver lo que destaca.</p>
  } else if (lectura.estado === "cargando") {
    cuerpo = (
      <p className="texto-2" role="status">
        Leyendo lo que destaca…
      </p>
    )
  } else if (lectura.estado === "error") {
    cuerpo = <p className="aviso aviso-critico">No se pudo leer lo que destaca.</p>
  } else if (lectura.datos.length === 0) {
    cuerpo = <p className="texto-2">Con la configuración de la campaña, nada destaca en este municipio.</p>
  } else {
    const lista = todos ? lectura.datos : lectura.datos.slice(0, MAXIMO_DESTACADOS)
    cuerpo = (
      <>
        <ul className="terr-destaca-lista">
          {lista.map((d) => (
            <Renglon key={`${d.indicador_clave}|${d.regla}|${d.valor_id}`} d={d} ambito={ambitoDe(d.indicador_clave)} irA={irA} />
          ))}
        </ul>
        {lectura.datos.length > MAXIMO_DESTACADOS && (
          <button type="button" className="dis-boton dis-boton-suave" onClick={() => setTodos(!todos)}>
            {todos ? "Ver menos" : `Ver todos (${lectura.datos.length})`}
          </button>
        )}
      </>
    )
  }

  return (
    <section className="terr-destaca" aria-labelledby={TITULO}>
      <h3 id={TITULO}>Lo que destaca</h3>
      {cuerpo}
      {clave !== null && (
        <p className="terr-nota">
          Sigue la configuración de la campaña: cuántos lugares cuentan como extremo y qué cambio es fuerte.
        </p>
      )}
    </section>
  )
}

/**
 * «Lo que se dice» de la ficha del municipio (UI-04, RF-M1-02). Conteos de las afirmaciones públicas que
 * mencionan el municipio, por tema y actor, y las más recientes con su documento. Contar primero, interpretar
 * después (R11): es un conteo de menciones, no una encuesta (R10). El medio propio va marcado (R8).
 */
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { type Referencia, useDiscurso } from "./datos"
import { formatearFecha, MedioPropio, plural } from "./Piezas"
import { rotuloForma, rotuloTipoAfirmacion, rotuloVerificacion } from "./rotulos"
import "./discurso.css"

type Api = ReturnType<typeof crearCliente>

const INICIALES = 8

export function LoQueSeDice({ api, cvegeo, nombre, abrir }: { api: Api; cvegeo: string; nombre: string; abrir: (r: Referencia) => void }) {
  const lectura = useDiscurso(api, cvegeo)
  const [todas, setTodas] = useState(false)

  if (lectura.estado === "cargando") {
    return (
      <p className="texto-2" role="status">
        Leyendo lo que se dice…
      </p>
    )
  }
  if (lectura.estado === "error") return <p className="aviso aviso-critico">No se pudo leer lo que se dice de este municipio.</p>

  const d = lectura.datos
  if (d.afirmaciones === 0) {
    return <p className="texto-2">Todavía no hay afirmaciones registradas que mencionen a {nombre}.</p>
  }
  const visibles = todas ? d.recientes : d.recientes.slice(0, INICIALES)

  return (
    <div className="dis">
      <p className="dis-resumen">
        <strong>{plural(d.afirmaciones, "afirmación", "afirmaciones")}</strong> mencionan a {nombre}, en{" "}
        {plural(d.documentos, "documento", "documentos")}, de {plural(d.actores, "actor", "actores")}
        {d.primera_fecha && d.ultima_fecha && ` (${formatearFecha(d.primera_fecha)} a ${formatearFecha(d.ultima_fecha)})`}.
        {d.en_medio_propio > 0 && (
          <>
            {" "}
            <strong>{plural(d.en_medio_propio, "sale", "salen")}</strong> en medios propios del aspirante, que no cuentan como cobertura independiente.
          </>
        )}
      </p>
      <p className="terr-nota">
        Es un conteo de menciones: no es una encuesta ni mide cuánto se habló de este lugar frente a otros.
      </p>

      {d.temas.map((t) => (
        <section key={t.clave} aria-label={`Tema: ${t.descripcion}`}>
          <h3>
            {t.descripcion} · {plural(t.afirmaciones, "afirmación", "afirmaciones")}
          </h3>
          <ul className="dis-actores">
            {t.actores.map((a) => (
              <li key={a.actor.clave}>
                <strong>{a.actor.nombre}</strong>: {plural(a.afirmaciones, "afirmación", "afirmaciones")}
                {a.en_medio_propio > 0 && ` (${a.en_medio_propio} en medio propio)`}
              </li>
            ))}
          </ul>
        </section>
      ))}

      <h3>Lo más reciente</h3>
      <ul className="dis-lista">
        {visibles.map((a) => (
          <li key={a.afirmacion_id}>
            <article className="dis-item" aria-label={`Afirmación de ${a.actor.nombre}`}>
              <header>
                <strong>{a.actor.nombre}</strong>
                <span className="dis-insignia">{rotuloTipoAfirmacion(a.tipo)}</span>
                <span className="dis-insignia">{rotuloForma(a.forma)}</span>
              </header>
              <blockquote>{a.texto}</blockquote>
              <p className="dis-fuente">
                {a.documento.titulo} · {a.documento.medio} {a.documento.medio_propio && <MedioPropio />} ·{" "}
                {formatearFecha(a.documento.fecha)}
                {a.documento.fecha_dudosa && " (fecha dudosa)"} · {a.localizador}
              </p>
              <p className="dis-fuente">{rotuloVerificacion(a.estado_verificacion)}</p>
              <button type="button" className="dis-boton" onClick={() => abrir({ tipo: "afirmacion", clave: a.afirmacion_id })}>
                Ver evidencia
              </button>
            </article>
          </li>
        ))}
      </ul>
      {!todas && d.recientes.length > INICIALES && (
        <button type="button" className="dis-boton dis-boton-suave" onClick={() => setTodas(true)}>
          Mostrar las {d.recientes.length} más recientes
        </button>
      )}
    </div>
  )
}

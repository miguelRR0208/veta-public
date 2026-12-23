/**
 * «Lo que se pide» de la ficha del municipio (UI-04, RF-M2-04; E10, sesión 2). Las señales de queja, petición
 * o problema reportado que el operador marcó en notas públicas, agregadas por tema y mes. Es señal de quien
 * publica, nunca encuesta ni medición de opinión (R10, R11): cada cifra cuenta documentos de todos los medios,
 * incluido el medio propio, sin desglose (C-19); cada nota de medio propio sigue marcada en la lista de recientes.
 * Sin nombres de personas (R5).
 */
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { PERIODOS, type Periodo, type Referencia, useDemanda } from "./datos"
import { formatearFecha, MedioPropio, plural } from "./Piezas"
import { rotuloFormulaSenal, rotuloTipoSenal } from "./rotulos"
import "./discurso.css"

type Api = ReturnType<typeof crearCliente>

const INICIALES = 8
const NOMBRE_PERIODO: Record<Periodo, string> = { 3: "3 meses", 6: "6 meses", 12: "12 meses", 0: "Todo" }

function nombreMes(mes: string): string {
  const [anio, numero] = mes.split("-").map(Number)
  return new Intl.DateTimeFormat("es-MX", { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(Date.UTC(anio ?? 2000, (numero ?? 1) - 1, 1)),
  )
}

export function LoQueSePide({ api, cvegeo, nombre, abrir }: { api: Api; cvegeo: string; nombre: string; abrir: (r: Referencia) => void }) {
  // E11 (decisión 13): 12 meses por omisión, como `meses_demanda` y la vista estatal (UI-14).
  const [meses, setMeses] = useState<Periodo>(12)
  const [todas, setTodas] = useState(false)
  const lectura = useDemanda(api, cvegeo, meses)

  const selector = (
    <div className="dis-periodo" role="group" aria-label="Periodo (fecha de publicación de la nota)">
      {PERIODOS.map((p) => (
        <button key={p} type="button" className="dis-periodo-boton" aria-pressed={p === meses} onClick={() => setMeses(p)}>
          {NOMBRE_PERIODO[p]}
        </button>
      ))}
    </div>
  )
  const nota = (
    <p className="terr-nota">
      Señal de quien publica, no encuesta ni medición de opinión: cuenta las notas públicas en las que se reporta una queja, una
      petición o un problema, no a la población.
    </p>
  )

  if (lectura.estado === "cargando") {
    return (
      <>
        {selector}
        <p className="texto-2" role="status">
          Leyendo lo que se pide…
        </p>
      </>
    )
  }
  if (lectura.estado === "error") {
    return (
      <>
        {selector}
        <p className="aviso aviso-critico">No se pudo leer lo que se pide en este municipio.</p>
      </>
    )
  }
  const d = lectura.datos
  if (d.senales === 0) {
    return (
      <div className="dis">
        {selector}
        <p className="texto-2">
          {meses === 0 ? "Todavía no hay" : `En los últimos ${NOMBRE_PERIODO[meses]} no hay`} señales de demanda registradas para {nombre}.
        </p>
        {nota}
      </div>
    )
  }
  const visibles = todas ? d.recientes : d.recientes.slice(0, INICIALES)

  return (
    <div className="dis">
      {selector}
      <p className="dis-resumen">
        <strong>{plural(d.senales, "señal", "señales")}</strong> de demanda en{" "}
        <strong>{plural(d.documentos, "documento", "documentos")}</strong>
        {d.primera_fecha && d.ultima_fecha && ` (publicados del ${formatearFecha(d.primera_fecha)} al ${formatearFecha(d.ultima_fecha)})`}.
      </p>
      {nota}

      <h3>Por tema</h3>
      <ul className="dis-lista">
        {d.temas.map((t) => (
          <li key={t.clave} className="dis-tema">
            <strong>{t.descripcion}</strong> · {plural(t.documentos, "documento", "documentos")}
            <span className="dis-fuente">
              {t.por_tipo.map(([tipo, n]) => `${rotuloTipoSenal(String(tipo))}: ${n}`).join(" · ")}
            </span>
          </li>
        ))}
      </ul>

      <h3>Por mes de publicación</h3>
      <ul className="dis-actores">
        {d.por_mes.map((m) => (
          <li key={m.mes}>
            {nombreMes(m.mes)}: {plural(m.documentos, "documento", "documentos")}
          </li>
        ))}
      </ul>

      <h3>Lo más reciente</h3>
      <ul className="dis-lista">
        {visibles.map((s) => (
          <li key={s.senal_id}>
            <article className="dis-item" aria-label={`${rotuloTipoSenal(s.tipo)} sobre ${s.tema_descripcion}`}>
              <header>
                <span className="dis-insignia">{rotuloTipoSenal(s.tipo)}</span>
                <strong>{s.tema_descripcion}</strong>
              </header>
              <p className="dis-fuente">La formula: {rotuloFormulaSenal(s.formulada_por)}</p>
              <p className="dis-fuente">
                {s.titulo} · {s.medio} {s.medio_propio && <MedioPropio />} · Fecha de publicación: {formatearFecha(s.fecha)}
                {s.localizador && ` · ${s.localizador}`}
              </p>
              <button type="button" className="dis-boton" onClick={() => abrir({ tipo: "senal_ciudadana", clave: String(s.senal_id) })}>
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

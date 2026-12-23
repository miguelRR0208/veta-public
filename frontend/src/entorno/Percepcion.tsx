/**
 * Percepción en UI-08 (contrato 1.3; rediseño del 9 dic 2026): qué se dice de un actor o partido, con su tono y
 * quién lo dice, y sus citas. El tono NO lo calcula VETA: lo asigna quien extrae la nota, con una cita literal
 * que el validador coteja contra el párrafo. VETA solo cuenta (R10, R11). Sin notas ni URL (R5): la referencia
 * es el medio, el título y la fecha. Lo que se dice de los gobiernos queda fuera mientras no se decida si va
 * aquí o en «Dolor y demanda».
 */
import { useState } from "react"

import { MedioPropio } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import type { Catalogo, CitaPercepcion, Percepcion } from "./conversacion"
import { nombreEn } from "./conversacion"
import { esTono, ORDEN_TONO, QUIEN, TONO } from "./rotulos"

export { QUIEN, TONO }

const entero = (n: number) => new Intl.NumberFormat("es-MX").format(n)
const suma = (t: Record<string, number>) => Object.values(t).reduce((s, n) => s + n, 0)

/** Barra apilada de tono con su texto (el color nunca va solo). */
export function BarraTono({ porTono }: { porTono: Record<string, number> }) {
  const total = suma(porTono)
  const texto = ORDEN_TONO.map((t) => `${porTono[t] ?? 0} ${TONO[t].plural}`).join(", ")
  return (
    <span className="ento-tono" role="img" aria-label={total ? texto : "Sin percepciones"}>
      {total > 0 && ORDEN_TONO.map((t) => <span key={t} className="ento-tono-parte" data-tono={t} style={{ width: `${((porTono[t] ?? 0) / total) * 100}%` }} />)}
    </span>
  )
}

export function ComoSeDecideElTono() {
  return (
    <details className="ento-ayuda">
      <summary>¿Cómo se decide si es favorable o desfavorable?</summary>
      <p>
        VETA no lo calcula ni lo adivina. Lo asigna quien extrae cada nota (hoy, la extracción asistida del prototipo de recolección), siguiendo
        reglas escritas: cada juicio lleva una cita literal del documento, el validador comprueba que la cita esté en el párrafo y queda marcado
        si no coincide. «Su propio partido» es alguien del mismo partido que el actor; se muestra como una categoría más. No es una encuesta ni
        mide opinión (R10).
      </p>
    </details>
  )
}

function CitaDePercepcion({ c, catalogo }: { c: CitaPercepcion; catalogo: Catalogo | null }) {
  const tono = esTono(c.tono) ? TONO[c.tono] : { icono: "•", texto: c.tono }
  return (
    <li className="ento-cita" data-tono={c.tono}>
      <p className="ento-cita-rotulos">
        <span className="ento-ins-tono" data-tono={c.tono}>
          <span aria-hidden="true">{tono.icono}</span> {tono.texto}
        </span>
        <span className="dis-insignia">{QUIEN[c.quien] ?? c.quien}</span>
        {c.tema && <span className="dis-insignia">{nombreEn(catalogo?.temas, c.tema)}</span>}
      </p>
      {c.cita ? <blockquote className="ento-cita-texto">«{c.cita}»</blockquote> : <p className="ento-cita-texto">{c.asunto}</p>}
      <p className="ento-cita-meta">
        {c.asunto && c.cita && <>De qué va: {c.asunto} · </>}
        {c.medio} {c.medio_propio && <MedioPropio />} · {formatearFecha(c.fecha)} · {c.documento_tipo === "redes" ? "Publicación en redes (sin liga, R5)" : c.documento_titulo}
        {c.cita && !c.cita_verificada && <span className="enc-ambar"> · La cita no coincide con el párrafo: revisar</span>}
      </p>
    </li>
  )
}

export function CitasDePercepcion({ citas, catalogo, tope = 5 }: { citas: readonly CitaPercepcion[]; catalogo: Catalogo | null; tope?: number }) {
  const [todas, setTodas] = useState(false)
  if (citas.length === 0) return null
  const visibles = todas ? citas : citas.slice(0, tope)
  return (
    <>
      <ul className="ento-citas">
        {visibles.map((c) => (
          <CitaDePercepcion key={c.id} c={c} catalogo={catalogo} />
        ))}
      </ul>
      {citas.length > tope && (
        <button type="button" className="conv-mas ento-mas" onClick={() => setTodas(!todas)}>
          {todas ? "Ver menos" : `Ver ${citas.length - tope} más`}
        </button>
      )}
    </>
  )
}

/** La segunda voz de «Lo que dicen de él»: la percepción del sujeto en el periodo. */
export function VozPercepcion({ p, catalogo }: { p: Percepcion; catalogo: Catalogo | null }) {
  const quienes = Object.entries(p.por_quien).sort(([, a], [, b]) => suma(b) - suma(a))
  const max = Math.max(1, ...quienes.map(([, t]) => suma(t)))
  if (p.total === 0) return <p className="ento-vacio">Sin percepciones registradas en el periodo.</p>
  return (
    <>
      <p className="ento-grande">
        <span className="ento-grande-cifra">{entero(p.total)}</span> percepciones
      </p>
      <BarraTono porTono={p.por_tono} />
      <p className="ent-conteos">
        {ORDEN_TONO.map((t) => (
          <span key={t} className="ento-ins-tono" data-tono={t}>
            <span aria-hidden="true">{TONO[t].icono}</span> {p.por_tono[t] ?? 0} {TONO[t].plural}
          </span>
        ))}
      </p>
      <h3>Quién lo dice</h3>
      <ul className="ento-barras">
        {quienes.map(([q, t]) => (
          <li key={q} className="ento-barra">
            <span className="ento-barra-et">{QUIEN[q] ?? q}</span>
            <span className="ento-barra-pista ento-barra-pista-tono" aria-hidden="true" style={{ width: `${(suma(t) / max) * 100}%` }}>
              <BarraTono porTono={t} />
            </span>
            <span className="ento-barra-num">{suma(t)}</span>
          </li>
        ))}
      </ul>
      <h3>Lo más reciente</h3>
      <CitasDePercepcion citas={p.recientes} catalogo={catalogo} />
    </>
  )
}

/** Pestaña «Percepción» de «Toda la conversación»: lo que se dice de cada contendiente y partido. */
export function PestanaPercepcion({
  p,
  detalle,
  sobre,
  elegir,
  catalogo,
}: {
  p: Percepcion
  detalle: Percepcion | null
  sobre: string | null
  elegir: (sobre: string | null) => void
  catalogo: Catalogo | null
}) {
  const sujetos = p.resumen.filter((r) => r.tipo !== "gobierno")
  const gobiernos = p.resumen.filter((r) => r.tipo === "gobierno").reduce((s, r) => s + r.total, 0)
  const max = Math.max(1, ...sujetos.map((r) => Math.max(r.por_tono.favorable ?? 0, r.por_tono.desfavorable ?? 0)))
  const grupos = [
    { titulo: "Actores", filas: sujetos.filter((r) => r.tipo === "actor") },
    { titulo: "Partidos", filas: sujetos.filter((r) => r.tipo !== "actor") },
  ].filter((g) => g.filas.length > 0)
  const elegido = sujetos.find((r) => r.sobre === sobre)
  return (
    <div className="conv">
      <p className="ento-nota" role="note">
        {p.aviso}
      </p>
      <section className="ento-tarjeta" aria-labelledby="conv-percepcion">
        <h2 id="conv-percepcion">¿Qué se dice de cada quien?</h2>
        <p className="ento-detalle">
          Del {formatearFecha(p.periodo.desde)} al {formatearFecha(p.periodo.hasta)}. A la izquierda lo desfavorable, a la derecha lo favorable;
          las mixtas, al centro. Elige una fila para leer sus citas.
        </p>
        <ComoSeDecideElTono />
        {sujetos.length === 0 ? (
          <p className="ento-vacio">Sin percepciones de actores o partidos en el periodo.</p>
        ) : (
          <ul className="ento-divergente">
            {grupos.map((g) => (
              <li key={g.titulo} className="ento-div-grupo">
                <h3>{g.titulo}</h3>
                <ul>
                  {g.filas.map((r) => (
                    <li key={r.sobre}>
                      <button type="button" className="ento-div-fila" aria-pressed={r.sobre === sobre} onClick={() => elegir(r.sobre === sobre ? null : r.sobre)}>
                        <span className="ento-div-nombre">{r.nombre}</span>
                        <span className="ento-div-izq" aria-hidden="true">
                          <span data-tono="desfavorable" style={{ width: `${((r.por_tono.desfavorable ?? 0) / max) * 100}%` }} />
                        </span>
                        <span className="ento-div-centro" aria-hidden="true">
                          {r.por_tono.mixto ? `◆${r.por_tono.mixto}` : ""}
                        </span>
                        <span className="ento-div-der" aria-hidden="true">
                          <span data-tono="favorable" style={{ width: `${((r.por_tono.favorable ?? 0) / max) * 100}%` }} />
                        </span>
                        <span className="ento-div-num">
                          <span aria-hidden="true">
                            ▼{r.por_tono.desfavorable ?? 0} · ▲{r.por_tono.favorable ?? 0}
                            {r.por_tono.mixto ? ` · ◆${r.por_tono.mixto}` : ""}
                          </span>
                          <span className="sr-only">
                            : {r.por_tono.desfavorable ?? 0} desfavorables, {r.por_tono.favorable ?? 0} favorables y {r.por_tono.mixto ?? 0} mixtas
                          </span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
        {gobiernos > 0 && (
          <p className="ento-nota">
            Hay {entero(gobiernos)} percepciones más sobre gobiernos (municipales, estatal, federal y legislativo); no se muestran en esta
            pantalla.
          </p>
        )}
      </section>
      {elegido && (
        <section className="ento-tarjeta" aria-labelledby="conv-percepcion-de">
          <h2 id="conv-percepcion-de">Lo que se dice de {elegido.nombre}</h2>
          {detalle === null ? (
            <p className="texto-2" role="status">
              Leyendo las citas…
            </p>
          ) : (
            <VozPercepcion p={detalle} catalogo={catalogo} />
          )}
        </section>
      )}
    </div>
  )
}

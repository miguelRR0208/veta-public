/**
 * Piezas comunes de la conversación en UI-08 (E9, sesión 5; rediseño del 16 nov 2026): aviso R10 discreto,
 * conteos con el medio propio aparte (R8), base de cálculo (R11), citas con su liga al original, rankings con
 * barras y los selectores de periodo y municipio.
 */
import { useState } from "react"

import { MedioPropio, plural } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import type { Base, Catalogo, Cita, Conteo, EleccionPeriodo } from "./conversacion"
import { nombreEn } from "./conversacion"
import { BotonRevision, type Revision } from "./Revision"
import { BarraFila, InsigniaVerificacion, Plegable } from "./Visuales"

/** Aviso de alcance (R10): una línea discreta, nunca un párrafo arriba de todo. */
export function AvisoR10({ texto }: { texto: string }) {
  return (
    <p className="ento-nota" role="note">
      {texto}
    </p>
  )
}

/** «12 afirmaciones en 8 documentos; 3 de medio propio (no es cobertura independiente)». */
export function textoConteo(c: Conteo): string {
  const propio = c.afirmaciones_medio_propio > 0 ? `; ${c.afirmaciones_medio_propio} de medio propio (no es cobertura independiente)` : ""
  return `${plural(c.afirmaciones, "afirmación", "afirmaciones")} en ${plural(c.documentos, "documento", "documentos")}${propio}`
}

const FUENTE: Record<string, string> = { prensa: "prensa", video: "video", legislativo: "registro legislativo", oficial: "registro oficial" }

/** Base de cálculo (R11) como línea discreta. */
export function TextoBase({ base, nombre }: { base: Base; nombre: string }) {
  const fuentes = base.fuentes.map(([f, n]) => `${FUENTE[f] ?? f} ${n}`).join(", ")
  return (
    <p className="conv-base ento-base">
      <strong>Base de {nombre}:</strong> {plural(base.documentos, "documento", "documentos")} y{" "}
      {plural(base.afirmaciones, "afirmación", "afirmaciones")}
      {base.primera && base.ultima ? `, del ${formatearFecha(base.primera)} al ${formatearFecha(base.ultima)}` : ", sin datos en el periodo"}
      {fuentes && ` (${fuentes})`}
      {base.documentos_medio_propio > 0 && `; ${plural(base.documentos_medio_propio, "documento", "documentos")} de medio propio`}.
    </p>
  )
}

/** Lista de citas: primero las `tope` más recientes y un botón para ver las demás; con `revision`, cada cita se
 * puede marcar para revisión. */
export function ListaCitas({
  citas,
  catalogo,
  etiqueta,
  tope = 5,
  revision,
}: {
  citas: readonly Cita[]
  catalogo: Catalogo | null
  etiqueta: string
  tope?: number
  revision?: Revision
}) {
  const [cuantas, setCuantas] = useState(tope)
  if (citas.length === 0) return <p className="texto-2">Sin afirmaciones en el periodo.</p>
  const visibles = citas.slice(0, cuantas)
  return (
    <>
      <ul className="ento-citas" aria-label={etiqueta}>
        {visibles.map((c) => (
          <li key={c.clave} className="ento-cita">
            <p className="ento-cita-rotulos">
              <span className="dis-insignia">{nombreEn(catalogo?.tipos, c.tipo)}</span>
              <span className="dis-insignia">{nombreEn(catalogo?.temas, c.tema)}</span>
              <span className="ento-cita-actor">{nombreEn(catalogo?.actores, c.actor)}</span>
            </p>
            <blockquote className="ento-cita-texto">{c.forma === "cita_directa" ? `«${c.texto}»` : c.texto}</blockquote>
            <p className="ento-cita-meta">
              {c.forma === "cita_directa" ? "Cita directa" : "Paráfrasis"} · {c.medio} {c.medio_propio && <MedioPropio />} · {formatearFecha(c.fecha)} ·{" "}
              {c.localizador}
              {c.municipios.length > 0 && ` · ${c.municipios.join(", ")}`}
            </p>
            <p className="ento-cita-pie">
              <InsigniaVerificacion estado={c.estado_verificacion} />
              {(c.enlace || c.url) && (
                <a className="enc-enlace" href={c.enlace || c.url} target="_blank" rel="noreferrer">
                  Ver el original<span className="sr-only">: {c.titulo}</span>
                </a>
              )}
              {revision && <BotonRevision clave={c.clave} revision={revision} />}
            </p>
          </li>
        ))}
      </ul>
      {citas.length > tope && (
        <p className="ento-mas-fila">
          <span className="ento-detalle">
            {visibles.length} de {citas.length}
          </span>
          {cuantas < citas.length && (
            <button type="button" className="conv-mas ento-mas" onClick={() => setCuantas(cuantas + 20)}>
              Ver {Math.min(20, citas.length - cuantas)} más
            </button>
          )}
          {cuantas > tope && (
            <button type="button" className="conv-mas ento-mas" onClick={() => setCuantas(tope)}>
              Ver menos
            </button>
          )}
        </p>
      )}
    </>
  )
}

/** Ranking «clave → afirmaciones» en barras, con el medio propio escrito; la tabla completa queda plegada. */
export function TablaConteos({
  titulo,
  conteos,
  nombre,
  columna = "Clave",
}: {
  titulo: string
  conteos: Record<string, Conteo>
  nombre: (clave: string) => string
  columna?: string
}) {
  const filas = Object.entries(conteos).sort(([, a], [, b]) => b.afirmaciones - a.afirmaciones)
  if (filas.length === 0) return null
  const max = Math.max(...filas.map(([, c]) => c.afirmaciones))
  return (
    <div className="ento-ranking">
      <h3>{titulo}</h3>
      <ul className="ento-barras">
        {filas.map(([k, c]) => (
          <BarraFila
            key={k}
            etiqueta={nombre(k)}
            valor={c.afirmaciones}
            max={max}
            texto={plural(c.afirmaciones, "afirmación", "afirmaciones")}
            sub={`${plural(c.documentos, "documento", "documentos")}${c.afirmaciones_medio_propio > 0 ? ` · ${c.afirmaciones_medio_propio} de medio propio` : ""}`}
          />
        ))}
      </ul>
      <Plegable>
        <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label={`${titulo} (se desplaza a lo ancho)`}>
          <table className="enc-tabla">
            <caption className="sr-only">{titulo}</caption>
            <thead>
              <tr>
                <th scope="col">{columna}</th>
                <th scope="col">Afirmaciones</th>
                <th scope="col">Documentos</th>
                <th scope="col">De medio propio</th>
              </tr>
            </thead>
            <tbody>
              {filas.map(([k, c]) => (
                <tr key={k}>
                  <th scope="row">{nombre(k)}</th>
                  <td>{c.afirmaciones}</td>
                  <td>{c.documentos}</td>
                  <td>{c.afirmaciones_medio_propio}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Plegable>
    </div>
  )
}

export function SelectorPeriodo({ valor, cambiar, ventana }: { valor: EleccionPeriodo; cambiar: (e: EleccionPeriodo) => void; ventana: string }) {
  const personalizado = valor.tipo === "personalizado" ? valor : null
  return (
    <>
      <label>
        Periodo
        <select
          value={valor.tipo}
          onChange={(e) => {
            const tipo = e.target.value as EleccionPeriodo["tipo"]
            cambiar(tipo === "personalizado" ? { tipo, desde: "", hasta: "" } : { tipo })
          }}
        >
          <option value="ventana">{ventana}</option>
          <option value="dias30">Últimos 30 días</option>
          <option value="todo">Todo</option>
          <option value="personalizado">Personalizado</option>
        </select>
      </label>
      {personalizado && (
        <>
          <label>
            Desde
            <input type="date" value={personalizado.desde} onChange={(e) => cambiar({ ...personalizado, desde: e.target.value })} />
          </label>
          <label>
            Hasta
            <input type="date" value={personalizado.hasta} onChange={(e) => cambiar({ ...personalizado, hasta: e.target.value })} />
          </label>
        </>
      )}
    </>
  )
}

export function SelectorMunicipio({ valor, cambiar, catalogo }: { valor: string | null; cambiar: (cvegeo: string | null) => void; catalogo: Catalogo | null }) {
  return (
    <label>
      Municipio
      <select value={valor ?? ""} onChange={(e) => cambiar(e.target.value || null)}>
        <option value="">Todo el estado</option>
        {(catalogo?.municipios ?? []).map((m) => (
          <option key={m.cvegeo} value={m.cvegeo}>
            {m.nombre}
          </option>
        ))}
      </select>
    </label>
  )
}

/** Cuántas afirmaciones no traen municipio: con el filtro puesto, no entran (R11). */
export function SinMunicipio({ n, filtrado }: { n: number; filtrado: boolean }) {
  if (n === 0) return null
  return (
    <p className="ento-nota">
      {plural(n, "afirmación", "afirmaciones")} del periodo no {n === 1 ? "trae" : "traen"} municipio
      {filtrado ? ": no entran en este filtro." : "."}
    </p>
  )
}

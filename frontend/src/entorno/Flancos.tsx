/**
 * Pestaña «Flancos» de UI-08 (rediseño del 9 dic 2026, a partir de la evaluación de uso): reúne lo que expone a
 * un actor, cada punto con su fuente. Del candidato, para cuidarse; de un rival, para contrastar con datos.
 * - Cifras que no se sostienen: las que difieren del valor oficial comparable o no cuadran con lo que él mismo
 *   dijo antes (del verificador).
 * - Lo que dicen en contra: percepciones desfavorables o mixtas, con su cita.
 * - Temas donde otro contendiente propone y él no (de la matriz de temas del periodo).
 * Solo informa: no sugiere qué decir ni qué hacer (R7, R10). No calcula nada nuevo (R11).
 */
import type { Catalogo, Percepcion, Temas } from "./conversacion"
import type { Cita } from "./conversacion"
import type { Cifra } from "./datos"
import { CitasDePercepcion } from "./Percepcion"
import { NIVEL_CONCRECION } from "./rotulos"
import { DichoExpuesto } from "./TrayectoriaCifras"

// Primero lo que contradice un dato oficial cargado; después lo que no cuadra con lo que dijo en otra fecha.
const GRAVEDAD: Record<string, number> = { difiere: 0, inconsistente_consigo_mismo: 1 }

/** Las cifras expuestas agrupadas por el dicho (la afirmación) que las contiene, de lo más grave a lo menos y,
 * dentro, de lo más reciente a lo más antiguo (función pura). */
export function dichosExpuestos(cifras: readonly Cifra[]): { afirmacion: string; cifras: Cifra[] }[] {
  const grupos = new Map<string, Cifra[]>()
  for (const c of cifras) if (c.estado in GRAVEDAD) grupos.set(c.afirmacion_id, [...(grupos.get(c.afirmacion_id) ?? []), c])
  const peor = (l: Cifra[]) => Math.min(...l.map((c) => GRAVEDAD[c.estado] ?? 9))
  const fecha = (l: Cifra[]) => l.reduce((m, c) => (c.fecha_cita > m ? c.fecha_cita : m), "")
  return [...grupos.entries()]
    .map(([afirmacion, l]) => ({ afirmacion, cifras: [...l].sort((a, b) => (GRAVEDAD[a.estado] ?? 9) - (GRAVEDAD[b.estado] ?? 9)) }))
    .sort((a, b) => peor(a.cifras) - peor(b.cifras) || fecha(b.cifras).localeCompare(fecha(a.cifras)))
}

/** Temas de gobierno en los que otro contendiente tiene propuestas en el periodo y el actor ninguna (función
 * pura). Deja fuera los temas que la campaña excluye de «vacío» (coalición, proceso electoral, estilo…). */
export function temasSinPropuesta(t: Temas, actor: string): { tema: string; descripcion: string; quienes: [string, string][] }[] {
  return t.filas
    .filter((f) => !f.excluido_de_vacio && (f.celdas[actor]?.propuestas ?? 0) === 0)
    .map((f) => ({
      tema: f.tema,
      descripcion: f.descripcion,
      quienes: t.contendientes
        .filter((c) => c !== actor && (f.celdas[c]?.propuestas ?? 0) > 0)
        .map((c): [string, string] => [c, NIVEL_CONCRECION[f.celdas[c]?.concrecion ?? ""]?.corto ?? "propuesta"]),
    }))
    .filter((x) => x.quienes.length > 0)
}

export function Flancos({
  quien,
  actor,
  cifras,
  citas,
  percepcion,
  temas,
  catalogo,
  nombre,
  irAlVerificador,
  fallo = null,
}: {
  quien: string
  actor: string
  cifras: readonly Cifra[] | null
  citas: Record<string, Cita>
  percepcion: Percepcion | null
  temas: Temas | null
  catalogo: Catalogo | null
  nombre: (clave: string) => string
  irAlVerificador: () => void
  fallo?: string | null
}) {
  const dichos = dichosExpuestos(cifras ?? [])
  const expuestas = dichos.flatMap((d) => d.cifras)
  const todas = new Map((cifras ?? []).map((c) => [c.cifra_id, c]))
  const enContra = (percepcion?.recientes ?? []).filter((p) => p.tono !== "favorable")
  // El total sale de los conteos, no de la lista (que trae solo lo más reciente).
  const totalEnContra = percepcion ? (percepcion.por_tono.desfavorable ?? 0) + (percepcion.por_tono.mixto ?? 0) : 0
  const sinPropuesta = temas ? temasSinPropuesta(temas, actor) : []
  return (
    <div className="conv">
      {fallo && <p className="aviso aviso-critico">{fallo}</p>}
      <p className="ento-nota" role="note">
        Lo que expone a {quien}, cada punto con su fuente. Solo informa: no sugiere qué decir ni qué hacer (R7). Es señal de quien publica, no
        encuesta (R10).
      </p>
      <section className="ento-tarjeta" aria-labelledby="flanco-cifras">
        <h2 id="flanco-cifras">
          Cifras que no se sostienen ({cifras === null ? "…" : `${expuestas.length} en ${dichos.length} ${dichos.length === 1 ? "dicho" : "dichos"}`})
        </h2>
        <p className="ento-detalle">
          Un recuadro por dicho, con todas sus cifras. Primero las que difieren del dato oficial; después, las que no cuadran con lo que dijo en
          otra fecha. Todas sus cifras, sin filtro de periodo.
        </p>
        {cifras === null ? (
          <p className="texto-2" role="status">
            Leyendo las cifras…
          </p>
        ) : expuestas.length === 0 ? (
          <p className="ento-vacio">Ninguna cifra suya difiere del dato oficial ni se contradice.</p>
        ) : (
          <>
            <ul className="ento-dichos">
              {dichos.slice(0, 5).map((d) => (
                <li key={d.afirmacion} className="ento-dicho">
                  <DichoExpuesto cifras={d.cifras} cita={citas[d.afirmacion]} todas={todas} />
                </li>
              ))}
            </ul>
            {dichos.length > 5 && (
              <button type="button" className="conv-mas ento-mas" onClick={irAlVerificador}>
                Ver los {dichos.length} dichos en el verificador
              </button>
            )}
          </>
        )}
      </section>
      <section className="ento-tarjeta" aria-labelledby="flanco-contra">
        <h2 id="flanco-contra">Lo que dicen en contra ({percepcion === null ? "…" : totalEnContra})</h2>
        <p className="ento-detalle">
          Juicios desfavorables o mixtos sobre {quien} en el periodo, con su cita y quién lo dice
          {enContra.length < totalEnContra ? `; aquí, los ${enContra.length} más recientes` : ""}.
        </p>
        {percepcion === null ? (
          <p className="texto-2" role="status">
            Leyendo la percepción…
          </p>
        ) : totalEnContra === 0 ? (
          <p className="ento-vacio">Ningún juicio desfavorable o mixto en el periodo.</p>
        ) : (
          <CitasDePercepcion citas={enContra} catalogo={catalogo} />
        )}
      </section>
      <section className="ento-tarjeta" aria-labelledby="flanco-temas">
        <h2 id="flanco-temas">Temas donde otro propone y {quien} no ({temas === null ? "…" : sinPropuesta.length})</h2>
        <p className="ento-detalle">Propuestas consolidadas con respaldo en el periodo de arriba.</p>
        {temas === null ? (
          <p className="texto-2" role="status">
            Leyendo los temas…
          </p>
        ) : sinPropuesta.length === 0 ? (
          <p className="ento-vacio">En ningún tema le gana otro contendiente en propuestas.</p>
        ) : (
          <ul className="ento-lista ento-flancos-temas">
            {sinPropuesta.map((x) => (
              <li key={x.tema}>
                <strong>{x.descripcion}:</strong> {x.quienes.map(([c, nivel]) => `${nombre(c)} (${nivel})`).join(", ")}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

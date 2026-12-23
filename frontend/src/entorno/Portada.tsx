/**
 * Portada y tarjetas de contendientes de UI-08 (rediseño del 9 dic 2026, maqueta `entorno-v1.html`).
 * - Portada oscura: la pregunta de la pantalla, cuatro cifras del periodo y «Lo que se movió» (las alertas de la
 *   última semana cerrada, ADR-019), con su oración completa.
 * - Tarjetas: elegir al actor de un vistazo. Cada una dice cuántas afirmaciones tiene en el periodo, cuándo fue la
 *   última, el tono de lo que se dice de él y cuántas propuestas tiene. Sin gráficas de conteo: el detalle son las
 *   afirmaciones mismas, en las pestañas.
 * Solo reacomoda lo que ya traen `/api/entorno/temas`, `/percepcion` y `/alertas` (R11).
 */
import { MedioPropio, plural } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import type { Alertas, Catalogo, Cita, Percepcion, Temas } from "./conversacion"
import { nombreEn } from "./conversacion"
import { textoAlerta, vecesPromedio } from "./General"
import { BarraTono } from "./Percepcion"
import { ORDEN_TONO, TONO } from "./rotulos"

const entero = (n: number) => new Intl.NumberFormat("es-MX").format(n)

// Tipos de afirmación con sustancia (dato, propuesta, juicio); los genéricos (visión, alianza, otro) van después.
const SUSTANCIA = new Set(["dato_citado", "propuesta", "compromiso", "ataque", "defensa", "diagnostico"])

/** Las frases de una alerta, de más a menos sustancia: cita directa, tipo con sustancia y lo más reciente. */
export function frasesConSustancia(citas: readonly Cita[], n = 2): Cita[] {
  return [...citas]
    .sort(
      (a, b) =>
        Number(!SUSTANCIA.has(a.tipo)) - Number(!SUSTANCIA.has(b.tipo)) ||
        Number(a.forma !== "cita_directa") - Number(b.forma !== "cita_directa") ||
        b.fecha.localeCompare(a.fecha),
    )
    .slice(0, n)
}
const decimal = (v: number) => v.toLocaleString("es-MX", { maximumFractionDigits: 1 })

export function iniciales(nombre: string): string {
  const partes = nombre.replace(/«[^»]*»/g, "").split(/\s+/).filter(Boolean)
  return ((partes[0]?.[0] ?? "") + (partes[1]?.[0] ?? "")).toUpperCase()
}

/** Propuestas de un actor en el periodo, sumadas de la matriz de temas. */
export function propuestasDe(t: Temas | null, actor: string): number {
  return (t?.filas ?? []).reduce((s, f) => s + (f.celdas[actor]?.propuestas ?? 0), 0)
}

export function Portada({
  temas,
  percepcion,
  alertas,
  catalogo,
  nombre,
  ir,
}: {
  temas: Temas | null
  percepcion: Percepcion | null
  alertas: Alertas | null
  catalogo: Catalogo | null
  nombre: (clave: string) => string
  ir: (actor: string) => void
}) {
  const contendientes = temas?.contendientes ?? []
  const afirmaciones = (temas?.bases ?? []).filter((b) => contendientes.includes(b.actor)).reduce((s, b) => s + b.afirmaciones, 0)
  const propuestas = contendientes.reduce((s, a) => s + propuestasDe(temas, a), 0)
  const deActores = (percepcion?.resumen ?? []).filter((r) => r.tipo !== "gobierno").reduce((s, r) => s + r.total, 0)
  const tema = (k: string) => nombreEn(catalogo?.temas, k)
  const municipio = (cv: string) => catalogo?.municipios.find((m) => m.cvegeo === cv)?.nombre ?? cv
  // Solo lo de los contendientes y los temas; primero lo estatal y, dentro, de más a menos afirmaciones
  // (las de 1 o 2 menciones disparan fácil, ADR-019).
  const movidas = [...(alertas?.alertas ?? [])]
    .filter((x) => x.dimension === "tema" || contendientes.includes(x.sujeto))
    .sort((a, b) => Number(a.alcance === "municipal") - Number(b.alcance === "municipal") || b.conteo - a.conteo)
    .slice(0, 3)
  const periodo = temas?.periodo
  return (
    <section className="ento-portada" aria-labelledby="ento-portada-titulo">
      <p className="ento-ceja">
        <span>Entorno político</span>
        {periodo && (
          <span>
            Periodo <b>{formatearFecha(periodo.desde)} – {formatearFecha(periodo.hasta)}</b>
          </span>
        )}
        <span>señales de quien publica · no es encuesta</span>
      </p>
      <h1 id="ento-portada-titulo">¿Quién dice qué, y qué se dice de quién?</h1>
      <p className="ento-bajada">
        Lo que cada contendiente dice y propone, lo que dicen de él otros actores, columnistas, medios y ciudadanía, y si sus cifras se sostienen.
        Todo con fecha y evidencia, para revisión humana (R7, R10).
      </p>
      <p className="ento-contexto">
        {temas ? `${entero(afirmaciones)} afirmaciones de ${contendientes.length} contendientes` : "…"} ·{" "}
        {percepcion ? `${entero(deActores)} percepciones sobre actores y partidos` : "…"} · {temas ? `${entero(propuestas)} propuestas con respaldo` : "…"}
        {" "}en el periodo
      </p>
      <div className="ento-movidas">
        <h2>
          Lo que se movió {alertas && <span className="ento-movidas-semana">semana del {formatearFecha(alertas.semana)} al {formatearFecha(alertas.fin)}</span>}
        </h2>
        {alertas === null ? (
          <p className="ento-movida-dd" role="status">
            Leyendo las alertas…
          </p>
        ) : movidas.length === 0 ? (
          <p className="ento-movida-dd">Nada de los contendientes se disparó en la última semana cerrada.</p>
        ) : (
          <ol>
            {movidas.map((x, i) => {
              const veces = vecesPromedio(x)
              const actor = x.dimension === "tema" ? null : x.sujeto
              const frases = frasesConSustancia(x.claves.map((k) => alertas.citas[k]).filter((c): c is Cita => c !== undefined))
              return (
                <li key={`${x.dimension}-${x.sujeto}-${x.cvegeo ?? ""}`} className="ento-movida">
                  <p className="ento-movida-cab">
                    <span className="ento-movida-num" aria-hidden="true">
                      {i + 1}
                    </span>
                    <span className="ento-movida-tt">{textoAlerta(x, nombre, tema, municipio)}</span>
                  </p>
                  <p className="ento-movida-dd">{veces === null ? "Sin actividad las semanas previas" : `${decimal(veces)} veces su promedio`}</p>
                  {frases.map((c) => (
                    <figure key={c.clave} className="ento-movida-frase">
                      <blockquote>{c.forma === "cita_directa" ? `«${c.texto}»` : c.texto}</blockquote>
                      <figcaption>
                        {nombre(c.actor)} · {c.medio} {c.medio_propio && <MedioPropio />} · {formatearFecha(c.fecha)}{" "}
                        {(c.enlace || c.url) && (
                          <a href={c.enlace || c.url} target="_blank" rel="noreferrer">
                            Ver el original<span className="sr-only">: {c.titulo}</span>
                          </a>
                        )}
                      </figcaption>
                    </figure>
                  ))}
                  {actor && (
                    <button type="button" className="ento-movida-ir" onClick={() => ir(actor)}>
                      Ver todo lo de {nombre(actor)}
                    </button>
                  )}
                </li>
              )
            })}
          </ol>
        )}
      </div>
    </section>
  )
}

export function Tarjetas({
  temas,
  percepcion,
  candidato,
  elegido,
  elegir,
  nombre,
}: {
  temas: Temas | null
  percepcion: Percepcion | null
  candidato: string | null
  elegido: string | null
  elegir: (actor: string) => void
  nombre: (clave: string) => string
}) {
  const orden = temas ? (temas.candidato ? [temas.candidato, ...temas.contendientes.filter((c) => c !== temas.candidato)] : temas.contendientes) : []
  if (orden.length === 0) return null
  return (
    <>
    <p className="ento-leyenda-tono" aria-hidden="true">
      Barra: lo que se dice de cada uno · <span className="ento-tono-muestra" data-tono="favorable" /> favorable{" "}
      <span className="ento-tono-muestra" data-tono="mixto" /> mixto <span className="ento-tono-muestra" data-tono="desfavorable" /> desfavorable
    </p>
    <div className="ento-tarjetas" role="group" aria-label="Contendientes: elige uno">
      {orden.map((a, i) => {
        const base = temas?.bases.find((b) => b.actor === a)
        const perc = percepcion?.resumen.find((r) => r.sobre === a)
        const props = propuestasDe(temas, a)
        return (
          <button
            key={a}
            type="button"
            className="ento-contendiente"
            data-sin-actividad={!base?.afirmaciones || undefined}
            data-actor={i}
            aria-pressed={a === elegido}
            aria-label={nombre(a)}
            aria-describedby={`ento-cont-${a}`}
            onClick={() => elegir(a)}
          >
            <span className="ento-cont-fila">
              <span className="ento-av" aria-hidden="true">
                {iniciales(nombre(a))}
              </span>
              <span>
                <span className="ento-cont-nombre">{nombre(a)}</span>
                <span className="ento-cont-rol">{a === candidato ? "Candidato de la campaña" : "Rival"}</span>
              </span>
            </span>
            <span id={`ento-cont-${a}`} className="ento-cont-desc">
            <span className="ento-cont-dato">
              <b>{entero(base?.afirmaciones ?? 0)}</b> {base?.afirmaciones === 1 ? "afirmación" : "afirmaciones"}
              {base?.ultima ? ` · la última el ${formatearFecha(base.ultima)}` : " en el periodo"}
            </span>
            {perc ? (
              <>
                <BarraTono porTono={perc.por_tono} />
                <span className="ento-cont-pie">
                  Se dice de él o ella: {ORDEN_TONO.map((t) => `${perc.por_tono[t] ?? 0} ${TONO[t].plural}`).join(" · ")}
                </span>
              </>
            ) : (
              <span className="ento-cont-pie">Sin percepciones en el periodo</span>
            )}
            <span className="ento-cont-pie">{props ? plural(props, "propuesta", "propuestas") : "Sin propuestas consolidadas"}</span>
            </span>
          </button>
        )
      })}
    </div>
    </>
  )
}

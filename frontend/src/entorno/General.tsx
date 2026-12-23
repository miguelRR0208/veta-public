/**
 * Vista «Toda la conversación» de UI-08 (E9, sesión 5; rediseño del 16 nov 2026): lo que se disparó esta semana
 * (ADR-019, con sus absolutos y una barra contra el promedio), ranking de temas con quién los dice y mapa de calor
 * de narrativas por mes con su cambio. Señales de quien publica, nunca opinión (R10); la actividad coordinada solo
 * se marca para revisión.
 */
import { useState } from "react"

import { MedioPropio, plural } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import type { Alerta, Alertas, Catalogo, EtiquetaTema, Narrativas, Temas } from "./conversacion"
import { filtrarTemas, nombreEn, nombreMes, tablaNarrativas } from "./conversacion"
import { CONCRECION } from "./PorActor"
import { AvisoR10, SinMunicipio, TextoBase, textoConteo } from "./PiezasConversacion"
import { BarraFila, Kpi, Kpis, Plegable, type Tono } from "./Visuales"

const DIMENSION: Record<string, string> = { actor: "Lo que dice", sobre: "Lo que dicen de", tema: "Tema" }
const decimal = (v: string | number) => Number(v).toLocaleString("es-MX", { maximumFractionDigits: 1 })

/** Quién o qué se disparó: «Lo que dicen de Actor A», «Tema «Agua»». */
function sujetoAlerta(a: Alerta, nombre: (clave: string) => string, tema: (clave: string) => string): string {
  return a.dimension === "tema" ? `${DIMENSION.tema} «${tema(a.sujeto)}»` : `${DIMENSION[a.dimension] ?? a.dimension} ${nombre(a.sujeto)}`
}

/** Una oración por alerta, con los absolutos (ADR-019: con 1 o 2 menciones dispara fácil). */
export function textoAlerta(a: Alerta, nombre: (clave: string) => string, tema: (clave: string) => string, municipio: (cv: string) => string): string {
  const sujeto = sujetoAlerta(a, nombre, tema)
  const donde = a.alcance === "municipal" && a.cvegeo ? ` en ${municipio(a.cvegeo)}` : ""
  const periodo = a.alcance === "municipal" ? `del ${formatearFecha(a.inicio)} al ${formatearFecha(a.fin)}` : "en la semana"
  const previos = a.previos.join(" y ")
  return `${sujeto}${donde}: ${plural(a.conteo, "afirmación", "afirmaciones")} ${periodo}, contra ${previos} antes (promedio ${decimal(a.promedio)}).`
}

/** Cuántas veces su promedio; null si no había actividad previa (no se puede dividir). */
export function vecesPromedio(a: Pick<Alerta, "conteo" | "promedio">): number | null {
  const p = Number(a.promedio)
  return p > 0 ? a.conteo / p : null
}

function TarjetaAlerta({ x, nombre, tema, municipio }: { x: Alerta; nombre: (k: string) => string; tema: (k: string) => string; municipio: (cv: string) => string }) {
  const veces = vecesPromedio(x)
  const max = Math.max(x.conteo, Number(x.promedio), 1)
  const municipal = x.alcance === "municipal"
  return (
    <li className="ento-alerta">
      <p className="ento-alerta-quien">
        <span className="dis-insignia conv-alerta">
          <span aria-hidden="true">▲</span> Alerta
        </span>{" "}
        <strong>{sujetoAlerta(x, nombre, tema)}</strong>
        {municipal && x.cvegeo && <span className="ento-bloque">{`En ${municipio(x.cvegeo)}`}</span>}
      </p>
      <p className="ento-alerta-cifra">
        <span className="ento-grande-cifra">{decimal(x.conteo)}</span> {x.conteo === 1 ? "afirmación" : "afirmaciones"}
        <span className="ento-alerta-veces">{veces === null ? "sin actividad previa" : `${decimal(veces)}× su promedio`}</span>
      </p>
      <ul className="ento-barras ento-barras-compacto">
        <BarraFila etiqueta={municipal ? "En el bloque" : "Esta semana"} valor={x.conteo} max={max} tono="verde" texto={decimal(x.conteo)} />
        <BarraFila etiqueta="Promedio previo" valor={Number(x.promedio)} max={max} tono="gris" texto={decimal(x.promedio)} />
      </ul>
      <p className="ento-detalle">{textoAlerta(x, nombre, tema, municipio)}</p>
      <p className="ento-detalle">
        {plural(x.documentos.length, "documento", "documentos")}
        {x.medio_propio > 0 && (
          <>
            {" "}
            y {x.medio_propio} de medio propio <MedioPropio />
          </>
        )}
      </p>
    </li>
  )
}

export function AlertasSemana({ a, catalogo, nombre }: { a: Alertas; catalogo: Catalogo | null; nombre: (clave: string) => string }) {
  const tema = (k: string) => nombreEn(catalogo?.temas, k)
  const municipio = (cv: string) => catalogo?.municipios.find((m) => m.cvegeo === cv)?.nombre ?? cv
  const estatales = a.alertas.filter((x) => x.alcance !== "municipal")
  const municipales = a.alertas.filter((x) => x.alcance === "municipal")
  const lista = (titulo: string, alertas: Alerta[]) =>
    alertas.length > 0 && (
      <>
        <h3>{titulo}</h3>
        <ul className="ento-alertas">
          {alertas.map((x, i) => (
            <TarjetaAlerta key={`${x.dimension}-${x.sujeto}-${x.cvegeo ?? ""}-${i}`} x={x} nombre={nombre} tema={tema} municipio={municipio} />
          ))}
        </ul>
      </>
    )
  return (
    <div className="conv">
      <AvisoR10 texto={a.aviso} />
      <Kpis>
        <Kpi acento valor={a.alertas.length} rotulo="Alertas" detalle={`Semana del ${formatearFecha(a.semana)} al ${formatearFecha(a.fin)}`} />
        <Kpi valor={a.coordinadas.length} rotulo="Posible actividad coordinada" detalle="solo para revisión humana" />
        <Kpi valor={a.base.afirmaciones} rotulo="Afirmaciones en la semana" detalle={`en ${plural(a.base.documentos, "documento", "documentos")}`} />
      </Kpis>
      <section className="ento-tarjeta" aria-labelledby="conv-alertas">
        <h2 id="conv-alertas">Lo que se disparó esta semana</h2>
        <p className="ento-detalle">
          La última semana cerrada, de lunes a domingo. Base: {textoConteo(a.base)}.
        </p>
        {a.alertas.length === 0 ? <p className="texto-2">Ninguna alerta en la semana.</p> : null}
        {lista("En todo el estado", estatales)}
        {lista("Por municipio", municipales)}
        <details className="ento-ayuda">
          <summary>Cómo se marca una alerta</summary>
          <p>
            Una semana se marca cuando llega a {decimal(a.regla.umbral)} veces el promedio de las {a.regla.semanas_previas} anteriores y a por lo
            menos {plural(a.regla.minimo, "afirmación", "afirmaciones")}; por municipio, en bloques de {a.regla.semanas_municipio} semanas. Se
            cambia en la configuración de la campaña. El periodo elegido arriba no aplica aquí.
          </p>
        </details>
      </section>
      <section className="ento-tarjeta" aria-labelledby="conv-coordinada">
        <h2 id="conv-coordinada">Posible actividad coordinada ({a.coordinadas.length})</h2>
        <p className="ento-detalle">
          El mismo texto en varios medios independientes en pocos días. Solo para revisión humana: VETA no responde ni interactúa (R6, R7). El
          medio propio va aparte y no completa el mínimo.
        </p>
        {a.coordinadas.length === 0 && <p className="texto-2">Ninguna señal en la semana.</p>}
        <ul className="ento-citas">
          {a.coordinadas.map((s) => (
            <li key={s.grupo} className="ento-cita">
              <p className="ento-cita-texto">
                {plural(s.medios.length, "medio independiente", "medios independientes")} del {formatearFecha(s.desde)} al {formatearFecha(s.hasta)}:{" "}
                {s.medios.join(", ")}
                {s.medios_propios.length > 0 && `. Medio propio aparte: ${s.medios_propios.join(", ")}`}
                {s.marca && <span className="dis-insignia"> Marca: {s.marca === "marcada" ? "en revisión" : s.marca}</span>}
              </p>
              <ul className="ento-lista">
                {s.documentos.map((d) => (
                  <li key={d.documento} className="enc-sub">
                    {/* Una publicación de redes llega sin liga (R5): solo su título. */}
                    {d.url ? (
                      <a className="enc-enlace" href={d.url} target="_blank" rel="noreferrer">
                        {d.titulo}
                      </a>
                    ) : (
                      d.titulo
                    )}
                    , {d.medio}, {formatearFecha(d.fecha)}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

const ETIQUETA: Record<EtiquetaTema, { icono: string; texto: string }> = {
  exclusivo: { icono: "◆", texto: "Exclusivo" },
  disputado: { icono: "⇄", texto: "Disputado" },
  vacio: { icono: "○", texto: "Vacío" },
}

const TONOS: Tono[] = ["marino", "azul", "gris", "verde"]

export function MatrizTemas({ t, nombre }: { t: Temas; nombre: (clave: string) => string }) {
  const [etiqueta, setEtiqueta] = useState<EtiquetaTema | "todas">("todas")
  const orden = t.candidato ? [t.candidato, ...t.contendientes.filter((c) => c !== t.candidato)] : t.contendientes
  const filas = filtrarTemas(t.filas, etiqueta)
  const total = (f: Temas["filas"][number]) => orden.reduce((s, c) => s + (f.celdas[c]?.afirmaciones ?? 0), 0)
  const ranking = [...filas].sort((x, y) => total(y) - total(x))
  const max = Math.max(1, ...filas.flatMap((f) => orden.map((c) => f.celdas[c]?.afirmaciones ?? 0)))
  return (
    <div className="conv">
      <AvisoR10 texto={t.aviso} />
      <p className="ento-detalle">
        Periodo: del {formatearFecha(t.periodo.desde)} al {formatearFecha(t.periodo.hasta)}.
      </p>
      <div className="ento-bases">
        {t.bases.map((b) => (
          <TextoBase key={b.actor} base={b} nombre={nombre(b.actor)} />
        ))}
      </div>
      {!t.comparabilidad.comparable && <p className="ento-insignia-aviso">Aviso: {t.comparabilidad.texto}</p>}
      <section className="ento-tarjeta" aria-labelledby="conv-temas">
        <h2 id="conv-temas">¿De qué se habla y quién lo dice?</h2>
        <div className="enc-selectores ento-subherr">
          <label>
            Etiqueta
            <select value={etiqueta} onChange={(e) => setEtiqueta(e.target.value as EtiquetaTema | "todas")}>
              <option value="todas">Todas</option>
              <option value="exclusivo">Exclusivos</option>
              <option value="disputado">Disputados</option>
              <option value="vacio">Vacíos</option>
            </select>
          </label>
        </div>
        <p className="ento-detalle">
          Exclusivo: solo un contendiente habla del tema (al menos {t.minimo_exclusivo} afirmaciones). Disputado: el candidato y al menos un rival
          proponen. Vacío: nadie propone (salvo los temas excluidos en la configuración).
        </p>
        {ranking.length === 0 ? (
          <p className="texto-2">Ningún tema con esa etiqueta.</p>
        ) : (
          <>
            <ol className="ento-ranking-temas">
              {ranking.map((f) => (
                <li key={f.tema} className="ento-tema-fila">
                  <p className="ento-tema-cab">
                    <strong>{f.descripcion}</strong>
                    {f.etiquetas.map((e) => (
                      <span key={e} className="dis-insignia">
                        <span aria-hidden="true">{ETIQUETA[e as EtiquetaTema]?.icono ?? "•"}</span> {ETIQUETA[e as EtiquetaTema]?.texto ?? e}
                      </span>
                    ))}
                    {!f.con_ambito && <span className="enc-sub">Sin ámbito de datos</span>}
                  </p>
                  <ul className="ento-barras ento-barras-compacto">
                    {orden.map((c, i) => {
                      const x = f.celdas[c]
                      const sub = x
                        ? [
                            x.propuestas > 0 ? `${plural(x.propuestas, "propuesta", "propuestas")}, ${CONCRECION[x.concrecion ?? ""] ?? x.concrecion}` : "",
                            x.por_consolidar.length > 0 ? `${x.por_consolidar.length} por consolidar` : "",
                            x.afirmaciones_medio_propio > 0 ? `${x.afirmaciones_medio_propio} de medio propio` : "",
                          ]
                            .filter(Boolean)
                            .join("; ")
                        : ""
                      return (
                        <BarraFila
                          key={c}
                          etiqueta={nombre(c)}
                          valor={x?.afirmaciones ?? 0}
                          max={max}
                          tono={TONOS[i % TONOS.length]}
                          texto={x && (x.afirmaciones > 0 || x.por_consolidar.length > 0) ? x.afirmaciones : "sin afirmaciones"}
                          sub={sub || undefined}
                        />
                      )
                    })}
                  </ul>
                </li>
              ))}
            </ol>
            <Plegable>
              <div className="enc-tabla-marco conv-matriz" tabIndex={0} role="region" aria-label="Temas por actor (se desplaza a lo ancho)">
                <table className="enc-tabla">
                  <caption className="sr-only">Afirmaciones y propuestas por tema y contendiente</caption>
                  <thead>
                    <tr>
                      <th scope="col">Tema</th>
                      {orden.map((c) => (
                        <th key={c} scope="col">
                          {nombre(c)}
                          {c === t.candidato && <span className="enc-sub">Candidato</span>}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {filas.map((f) => (
                      <tr key={f.tema}>
                        <th scope="row">
                          {f.descripcion}
                          {f.etiquetas.map((e) => (
                            <span key={e} className="dis-insignia conv-etiqueta">
                              <span aria-hidden="true">{ETIQUETA[e as EtiquetaTema]?.icono ?? "•"}</span> {ETIQUETA[e as EtiquetaTema]?.texto ?? e}
                            </span>
                          ))}
                          {!f.con_ambito && <span className="enc-sub">Sin ámbito de datos</span>}
                        </th>
                        {orden.map((c) => {
                          const x = f.celdas[c]
                          if (!x || (x.afirmaciones === 0 && x.por_consolidar.length === 0)) return <td key={c}>sin datos</td>
                          return (
                            <td key={c}>
                              {x.afirmaciones}
                              {x.propuestas > 0 && <span className="enc-sub">{plural(x.propuestas, "propuesta", "propuestas")}, {CONCRECION[x.concrecion ?? ""] ?? x.concrecion}</span>}
                              {x.por_consolidar.length > 0 && <span className="enc-sub">{x.por_consolidar.length} por consolidar</span>}
                              {x.afirmaciones_medio_propio > 0 && <span className="enc-sub">{x.afirmaciones_medio_propio} de medio propio</span>}
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Plegable>
          </>
        )}
      </section>
    </div>
  )
}

function Cambio({ n }: { n: number | null }) {
  if (n === null) return null
  if (n === 0) return <span className="conv-cambio">= sin cambio</span>
  return (
    <span className="conv-cambio">
      <span aria-hidden="true">{n > 0 ? "▲" : "▼"}</span> {n > 0 ? `${n} más` : `${-n} menos`}
    </span>
  )
}

/** Nivel de intensidad de una celda del mapa de calor: 0 (vacía) a 4. La cifra siempre va escrita. */
export function nivelCalor(valor: number, max: number): 0 | 1 | 2 | 3 | 4 {
  if (valor <= 0 || max <= 0) return 0
  const r = valor / max
  return r <= 0.25 ? 1 : r <= 0.5 ? 2 : r <= 0.75 ? 3 : 4
}

/** Los meses («2026-12») que el periodo no cubre completos: el primero si no empieza el día 1, y el último si
 * termina antes de fin de mes o después de hoy (lo que no ha pasado no está contado). */
export function mesesIncompletos(desde: string, hasta: string, hoy: string): Set<string> {
  const fin = hasta < hoy ? hasta : hoy
  const salida = new Set<string>()
  if (!desde.endsWith("-01")) salida.add(desde.slice(0, 7))
  const [a, m, d] = fin.split("-").map(Number)
  if (a && m && d && d < new Date(Date.UTC(a, m, 0)).getUTCDate()) salida.add(fin.slice(0, 7))
  return salida
}

export function TablaNarrativas({ n, catalogo, nombre, hoy }: { n: Narrativas; catalogo: Catalogo | null; nombre: (clave: string) => string; hoy: string }) {
  const [actor, setActor] = useState("todos")
  const actores = [...new Set(n.series.map((s) => s.actor))]
  const { meses, filas } = tablaNarrativas(n.series.filter((s) => actor === "todos" || s.actor === actor))
  const tema = (k: string) => nombreEn(catalogo?.temas, k)
  const max = Math.max(0, ...filas.flatMap((f) => f.celdas.map((c) => c.afirmaciones)))
  const incompletos = mesesIncompletos(n.periodo.desde, n.periodo.hasta, hoy)
  // El cambio no se calcula contra un mes incompleto ni para un mes incompleto.
  const sinCambio = (mes: string) => incompletos.has(mes) || incompletos.has(meses[meses.indexOf(mes) - 1] ?? "")
  return (
    <div className="conv">
      <AvisoR10 texto={n.aviso} />
      <SinMunicipio n={n.sin_municipio} filtrado={n.municipio !== null} />
      <section className="ento-tarjeta" aria-labelledby="conv-narrativas">
        <h2 id="conv-narrativas">¿Qué tema empuja cada actor, mes a mes?</h2>
        <p className="ento-detalle">
          Periodo: del {formatearFecha(n.periodo.desde)} al {formatearFecha(n.periodo.hasta)}. Total: {textoConteo(n.total)}.
        </p>
        <div className="enc-selectores ento-subherr">
          <label>
            Actor
            <select value={actor} onChange={(e) => setActor(e.target.value)}>
              <option value="todos">Todos</option>
              {actores.map((a) => (
                <option key={a} value={a}>
                  {nombre(a)}
                </option>
              ))}
            </select>
          </label>
        </div>
        {filas.length === 0 ? (
          <p className="texto-2">Sin afirmaciones en el periodo.</p>
        ) : (
          <>
            <p className="ento-leyenda-calor" aria-hidden="true">
              Menos
              {[1, 2, 3, 4].map((i) => (
                <span key={i} className="ento-calor-muestra" data-nivel={i} />
              ))}
              Más afirmaciones en el mes
            </p>
            <div className="enc-tabla-marco conv-matriz ento-calor" tabIndex={0} role="region" aria-label="Narrativas por mes (se desplaza a lo ancho)">
              <table className="enc-tabla">
                <caption className="sr-only">Afirmaciones por actor, tema y mes, con el cambio contra el mes anterior</caption>
                <thead>
                  <tr>
                    <th scope="col">Actor y tema</th>
                    {meses.map((m) => (
                      <th key={m} scope="col">
                        {nombreMes(m)}
                        {incompletos.has(m) && <span className="enc-sub">mes incompleto en el periodo</span>}
                      </th>
                    ))}
                    <th scope="col">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {filas.map((f) => (
                    <tr key={`${f.actor}-${f.tema}`}>
                      <th scope="row">
                        {tema(f.tema)}
                        <span className="enc-sub">{nombre(f.actor)}</span>
                      </th>
                      {f.celdas.map((c) => (
                        <td key={c.mes} className="ento-calor-celda" data-nivel={nivelCalor(c.afirmaciones, max)}>
                          <span className="ento-calor-cifra">{c.afirmaciones}</span>
                          {c.medioPropio > 0 && <span className="ento-calor-sub">{c.medioPropio} de medio propio</span>}
                          {sinCambio(c.mes) ? <span className="conv-cambio">sin comparar</span> : <Cambio n={c.cambio} />}
                        </td>
                      ))}
                      <td className="ento-calor-total">{f.total}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
      <section className="ento-tarjeta" aria-labelledby="conv-encuadres">
        <h2 id="conv-encuadres">Encuadres que se repiten ({n.encuadres.length})</h2>
        <p className="ento-detalle">Subtemas que un actor repite al menos {n.minimo_encuadre} veces (normalizados: sin acentos ni mayúsculas).</p>
        {n.encuadres.length === 0 && <p className="texto-2">Ninguno en el periodo.</p>}
        <ul className="ento-encuadres">
          {n.encuadres
            .filter((e) => actor === "todos" || e.actor === actor)
            .map((e) => (
              <li key={`${e.actor}-${e.subtema}`} className="ento-encuadre">
                <p className="ento-encuadre-texto">{e.variantes[0] ?? e.subtema}</p>
                <p className="ento-cita-actor">
                  {nombre(e.actor)}: {textoConteo(e.conteo)}
                </p>
                <p className="ento-detalle">
                  {e.temas.map(tema).join(", ")}; del {formatearFecha(e.primera)} al {formatearFecha(e.ultima)}
                  {e.variantes.length > 1 && `. Variantes: ${e.variantes.join("; ")}`}
                </p>
              </li>
            ))}
        </ul>
      </section>
    </div>
  )
}

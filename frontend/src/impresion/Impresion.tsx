/**
 * Vistas de impresión de los entregables (E5, sesión 3; ADR-007; decisiones de diseño del 5 nov).
 *
 * Lo mismo se imprime en PDF carta, en PNG vertical de 390 px y se ve en la vista previa de UI-12. Sobrio:
 * carbón y blanco, el color de marca solo en acentos, legible en blanco y negro. La marca «uso interno» va
 * como franja de texto arriba y abajo (en el PDF, en el encabezado y el pie de cada página). Todo lleva sus
 * fuentes al final y la marca «estimado» cuando algún dato lo es. Ninguna cifra se calcula aquí.
 */
import { useEffect } from "react"

import { NOMBRE_COMPONENTE, coberturaDe, formatearIndice, formatearVotos, segmentoDe } from "../campana/formato"
import { legible, rotuloForma, rotuloTipoAfirmacion } from "../discurso/rotulos"
import { formatearFecha, formatearSuperficie, formatearValor } from "../territorial/formato"
import {
  NOMBRE_ENTREGABLE,
  type CeldaTema,
  type CitaConversacion,
  type ConteoConversacion,
  type DatosImpresion,
  type Diagnostico,
  type EscenarioImpreso,
  type FichaRival,
  type HallazgoImpreso,
  type HallazgosRevisados,
  type ReporteSemanal,
  type ResumenInformativo,
  type ResumenMunicipal,
} from "./tipos"

const CONFIANZA: Record<string, string> = { alta: "Confianza alta", media: "Confianza media", baja: "Confianza baja" }
const UN_DECIMAL = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** Los porcentajes electorales llegan como fracción decimal exacta (0 a 1), como en la pantalla electoral. */
const porcentaje = (texto: string | null): string => {
  const n = texto === null ? Number.NaN : Number(texto)
  return Number.isFinite(n) ? `${UN_DECIMAL.format(n * 100)} %` : "sin dato"
}

function Franja({ datos, lugar }: { datos: DatosImpresion; lugar: "arriba" | "abajo" }) {
  return (
    <div className={`imp-franja imp-franja-${lugar}`}>
      <strong>{datos.encabezado.marca}</strong>
      <span>Para: {datos.encabezado.destinatario}</span>
    </div>
  )
}

function Marcas({ marcas }: { marcas: string[] }) {
  if (marcas.length === 0) return null
  return (
    <>
      {marcas.map((m) => (
        <span key={m} className="imp-marca">
          {m.replace(/_/g, " ")}
        </span>
      ))}
    </>
  )
}

function Hallazgo({ h }: { h: HallazgoImpreso }) {
  return (
    <li className="imp-hallazgo">
      <p className="imp-oracion">{h.oracion}</p>
      <p className="imp-meta">
        {h.tipo} · {CONFIANZA[h.confianza] ?? h.confianza} · Revisar antes del {formatearFecha(h.caducidad)}{" "}
        <Marcas marcas={h.marcas} />
      </p>
      {h.citas.length > 0 && (
        <ul className="imp-citas" aria-label={`Evidencia de ${h.hallazgo_id}`}>
          {h.citas.map((c, i) => (
            <li key={c}>
              {c}
              {i === h.citas.length - 1 && h.citas_mas > 0 && ` · y ${h.citas_mas} citas más en VETA`}
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

function Seccion({ titulo, children, clase }: { titulo: string; children: React.ReactNode; clase?: string }) {
  const id = `imp-${titulo.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`
  return (
    <section className={`imp-seccion ${clase ?? ""}`} aria-labelledby={id}>
      <h2 id={id}>{titulo}</h2>
      {children}
    </section>
  )
}

const Mas = ({ n, texto }: { n: number; texto: string }) => (n > 0 ? <p className="imp-mas">{texto.replace("{n}", String(n))}</p> : null)

// ----------------------------------------------------------------------------------- resumen municipal

function Resumen({ d }: { d: ResumenMunicipal }) {
  const p = d.basicos.poblacion
  const e = d.electoral
  return (
    <>
      <dl className="imp-basicos">
        <div>
          <dt>{p ? p.indicador : "Población"}</dt>
          <dd>{p ? `${formatearValor(p.valor, p.unidad)} (${p.periodo})` : "sin dato"}</dd>
        </div>
        <div>
          <dt>Superficie</dt>
          <dd>{formatearSuperficie(d.basicos.superficie_km2)}</dd>
        </div>
        <div>
          <dt>Localidades</dt>
          <dd>{d.basicos.localidades ?? "sin dato"}</dd>
        </div>
        {d.municipio.cabecera && (
          <div>
            <dt>Cabecera</dt>
            <dd>{d.municipio.cabecera}</dd>
          </div>
        )}
      </dl>
      <div className="imp-dos">
        <Seccion titulo="Lo que destaca">
          {d.destacados.length === 0 ? (
            <p className="imp-vacio">Nada destaca con la configuración de la campaña.</p>
          ) : (
            <ul className="imp-lista">
              {d.destacados.map((x) => (
                <li key={`${x.indicador}-${x.regla}`}>
                  <strong>{x.indicador}.</strong> {x.explicacion} <Marcas marcas={x.marcas} />
                </li>
              ))}
            </ul>
          )}
          <Mas n={d.destacados_mas} texto="y {n} más en la ficha del municipio" />
        </Seccion>
        <Seccion titulo="Datos para citar">
          {d.citables.length === 0 ? (
            <p className="imp-vacio">Sin datos citables revisados del municipio.</p>
          ) : (
            <ul className="imp-lista">
              {d.citables.map((c) => (
                <li key={c.tema}>
                  <strong>{c.tema}.</strong> {c.frase}
                </li>
              ))}
            </ul>
          )}
          <Mas n={d.citables_mas} texto="y {n} más en el panel de datos citables" />
        </Seccion>
      </div>
      <Seccion titulo="Hallazgos revisados">
        {d.hallazgos.length === 0 ? (
          <p className="imp-vacio">Sin hallazgos revisados de este municipio.</p>
        ) : (
          <ul className="imp-hallazgos">
            {d.hallazgos.map((h) => (
              <Hallazgo key={h.hallazgo_id} h={h} />
            ))}
          </ul>
        )}
        <Mas n={d.hallazgos_mas} texto="y {n} hallazgos revisados más en la bandeja" />
      </Seccion>
      <Seccion titulo="Elecciones">
        {e === null ? (
          <p className="imp-vacio">La campaña está sin elecciones de referencia configuradas.</p>
        ) : (
          <p>
            <strong>{e.eleccion}:</strong>{" "}
            {e.ganador ? `ganó ${e.ganador} con ${porcentaje(e.porcentaje_ganador)}.` : "sin resultados en el municipio."}{" "}
            {e.segmento && (
              <>
                Segmento de la campaña: <strong>{segmentoDe(e.segmento)?.nombre ?? e.segmento}</strong> (
                {porcentaje(e.porcentaje_campana)} ponderado con sus elecciones de referencia).
              </>
            )}{" "}
            <Marcas marcas={[e.estimado ? "estimado" : "", e.incompleto ? "incompleto" : ""].filter(Boolean)} />
          </p>
        )}
      </Seccion>
    </>
  )
}

// ------------------------------------------------------------------------------------------ hallazgos

function Hallazgos({ d }: { d: HallazgosRevisados }) {
  return (
    <>
      <p className="imp-nota">
        {d.total} hallazgos revisados por una persona y vigentes. Describen patrones; la fecha de una nota es su fecha de
        publicación.
      </p>
      {d.grupos.map((g) => (
        <Seccion key={g.tipo} titulo={`${g.nombre} (${g.hallazgos.length})`}>
          <ul className="imp-hallazgos">
            {g.hallazgos.map((h) => (
              <Hallazgo key={h.hallazgo_id} h={h} />
            ))}
          </ul>
        </Seccion>
      ))}
    </>
  )
}

// ---------------------------------------------------------------------------------------- diagnóstico

function Diagnostico({ d }: { d: Diagnostico }) {
  const pesos = Object.entries(d.pesos)
    .map(([c, p]) => `${NOMBRE_COMPONENTE[c] ?? c} ${p ?? "—"}`)
    .join(" · ")
  return (
    <>
      <p className="imp-nota">{d.nota}</p>
      <div className="imp-dos">
        <Seccion titulo="Segmentos">
          <ul className="imp-segmentos" aria-label="Municipios por segmento">
            {(["base", "disputa", "recuperable", "perdida"] as const).map((s) => {
              const cat = segmentoDe(s)
              return (
                <li key={s}>
                  <span aria-hidden="true">{cat?.icono}</span> {cat?.nombre}
                  <strong>{d.segmentos[s] ?? 0}</strong>
                </li>
              )
            })}
            {(d.segmentos.sin_segmento ?? 0) > 0 && (
              <li>
                Sin segmento<strong>{d.segmentos.sin_segmento}</strong>
              </li>
            )}
          </ul>
          <p className="imp-meta">De {d.total} municipios.</p>
        </Seccion>
        <Seccion titulo="Mayor prioridad">
          <ol className="imp-prioritarios" aria-label="Mayor prioridad">
            {d.prioritarios.map((m) => (
              <li key={m.cvegeo}>
                <strong>{m.nombre}</strong> · índice {formatearIndice(m.indice)}
                {m.componente && <> · pesa más: {NOMBRE_COMPONENTE[m.componente] ?? m.componente}</>}
              </li>
            ))}
          </ol>
          <p className="imp-meta">Pesos del índice: {pesos}.</p>
        </Seccion>
      </div>
      <Seccion titulo="Los municipios">
        <table className="imp-tabla">
          <thead>
            <tr>
              <th scope="col">Municipio</th>
              <th scope="col">Segmento</th>
              <th scope="col">Índice</th>
              <th scope="col">Cobertura</th>
            </tr>
          </thead>
          <tbody>
            {d.municipios.map((m) => (
              <tr key={m.cvegeo}>
                <th scope="row">{m.nombre}</th>
                <td>{segmentoDe(m.segmento)?.nombre ?? "Sin segmento"}</td>
                <td>
                  {formatearIndice(m.indice)} <Marcas marcas={[m.estimado ? "estimado" : "", m.incompleto ? "incompleto" : ""].filter(Boolean)} />
                </td>
                <td>{m.cobertura ? m.cobertura.replace(/_/g, " ") : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Seccion>
    </>
  )
}

// ---------------------------------------------------------------------------------------- escenarios

function Escenario({ d }: { d: EscenarioImpreso }) {
  const e = d.escenario
  return (
    <>
      <p className="imp-leyenda">{d.leyenda}</p>
      <p className="imp-marcador">
        Gana en {d.marcador.gana} de {d.marcador.total} municipios
      </p>
      {d.estado && (
        <p className="imp-meta">
          En el estado: {d.estado.gana ? "gana" : "no gana"} (margen de {formatearVotos(d.estado.margen_votos)} votos).
        </p>
      )}
      <Seccion titulo="Supuestos">
        <dl className="imp-supuestos">
          <div>
            <dt>Elección de base</dt>
            <dd>{e.eleccion}</dd>
          </div>
          <div>
            <dt>Partidos y transferencia</dt>
            <dd>{e.partidos.map((p) => `${p.clave.toUpperCase()} · ${p.transferencia} %`).join("; ")}</dd>
          </div>
          <div>
            <dt>Reparto de combinaciones</dt>
            <dd>{e.reparto === "iguales" ? "Partes iguales" : "Proporcional al voto propio"}</dd>
          </div>
          <div>
            <dt>Supuestos</dt>
            <dd>{e.supuestos}</dd>
          </div>
        </dl>
      </Seccion>
      <Seccion titulo="Por municipio">
        <table className="imp-tabla">
          <thead>
            <tr>
              <th scope="col">Municipio</th>
              <th scope="col">Resultado</th>
              <th scope="col">Margen (votos)</th>
            </tr>
          </thead>
          <tbody>
            {d.municipios.map((m) => (
              <tr key={m.cvegeo}>
                <th scope="row">{m.nombre}</th>
                <td>
                  <span aria-hidden="true">{m.gana ? "✓" : "✕"}</span> {m.gana ? "Gana" : "No gana"}
                </td>
                <td>
                  {formatearVotos(m.margen_votos)} <Marcas marcas={m.estimado ? ["estimado"] : []} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Seccion>
    </>
  )
}

// ----------------------------------------------------------------- conversación (E9, sesión 4)

const CONCRECION: Record<string, string> = {
  idea_general: "Idea general",
  propuesta: "Propuesta",
  compromiso_cifra_fecha: "Compromiso con cifra y fecha",
}
const concrecion = (c: string | null): string => (c ? (CONCRECION[c] ?? legible(c)) : "—")
const afirmaciones = (n: number): string => `${n} ${n === 1 ? "afirmación" : "afirmaciones"}`
const conMedioPropio = (c: ConteoConversacion): string =>
  c.medio_propio > 0 ? ` (${c.medio_propio} de medio propio, que no es cobertura independiente)` : ""
const pares = (lista: { etiqueta: string; n: number }[]): string => lista.map((x) => `${x.etiqueta} (${x.n})`).join(", ")

function Citas({ citas, mas, etiqueta }: { citas: CitaConversacion[]; mas: number; etiqueta: string }) {
  if (citas.length === 0) return null
  return (
    <>
      <ul className="imp-citas-conversacion" aria-label={etiqueta}>
        {citas.map((c) => (
          <li key={c.clave}>
            <p className="imp-cita-texto">
              {c.forma === "cita_directa" ? <q>{c.texto}</q> : c.texto}{" "}
              <span className="imp-meta">({rotuloForma(c.forma).toLowerCase()})</span>
            </p>
            <p className="imp-meta">
              {c.actor} · {rotuloTipoAfirmacion(c.tipo)} · {c.medio}
              {c.medio_propio && " (medio propio)"} · publicada el {formatearFecha(c.fecha)} · {c.localizador}
              {c.municipios.length > 0 && <> · {c.municipios.join(", ")}</>}
              {c.enlace && (
                <>
                  {" · "}
                  <a href={c.enlace}>ver el original</a>
                </>
              )}
            </p>
          </li>
        ))}
      </ul>
      <Mas n={mas} texto="y {n} más en VETA" />
    </>
  )
}

const DIMENSION: Record<string, (s: string) => string> = {
  actor: (s) => `Lo que publica ${s}`,
  sobre: (s) => `Lo que otros publican sobre ${s}`,
  tema: (s) => `El tema «${s}»`,
}

function Reporte({ d }: { d: ReporteSemanal }) {
  const cand = d.candidato
  return (
    <>
      <p className="imp-nota">{d.nota}</p>
      <p className="imp-meta">
        Base de la semana: {afirmaciones(d.base.afirmaciones)} en {d.base.documentos} documentos{conMedioPropio(d.base)}.
      </p>
      <Seccion titulo={cand ? `Lo que se dice de ${cand.actor}` : "Lo que se dice del candidato"}>
        {cand === null ? (
          <p className="imp-vacio">La campaña no tiene candidato configurado.</p>
        ) : (
          <>
            {cand.dicen_de.afirmaciones === 0 ? (
              <p className="imp-vacio">
                Esta semana ningún otro actor publicó algo sobre {cand.actor} en lo recolectado y capturado.
              </p>
            ) : (
              <>
                <p>
                  Otros actores publicaron {afirmaciones(cand.dicen_de.afirmaciones)} sobre {cand.actor} en{" "}
                  {cand.dicen_de.documentos} documentos{conMedioPropio(cand.dicen_de)}.
                </p>
                <p className="imp-meta">
                  Quién: {pares(cand.por_actor.map((x) => ({ etiqueta: x.actor, n: x.afirmaciones })))}. De qué tipo:{" "}
                  {pares(Object.entries(cand.por_tipo).map(([t, n]) => ({ etiqueta: rotuloTipoAfirmacion(t), n })))}.
                </p>
              </>
            )}
            <Citas citas={cand.citas} mas={cand.citas_mas} etiqueta={`Lo que se dice de ${cand.actor}`} />
            <p className="imp-meta">
              {cand.actor} publicó {afirmaciones(cand.dice.afirmaciones)} esta semana{conMedioPropio(cand.dice)}.
            </p>
          </>
        )}
      </Seccion>
      <Seccion titulo="Alertas de la semana">
        {d.alertas.length === 0 ? (
          <p className="imp-vacio">Sin alertas esta semana.</p>
        ) : (
          <ul className="imp-lista">
            {d.alertas.map((a) => (
              <li key={`${a.alcance}-${a.dimension}-${a.sujeto}-${a.municipio ?? ""}`}>
                <strong>
                  {(DIMENSION[a.dimension] ?? ((s: string) => s))(a.sujeto)}
                  {a.municipio && ` en ${a.municipio}`}
                </strong>
                : {afirmaciones(a.conteo)} del {formatearFecha(a.inicio)} al {formatearFecha(a.fin)}, contra un promedio de{" "}
                {a.promedio ?? "—"} antes ({a.previos.join(", ")}){a.medio_propio > 0 && `; ${a.medio_propio} de medio propio`}.
              </li>
            ))}
          </ul>
        )}
        <Mas n={d.alertas_mas} texto="y {n} alertas más en VETA" />
        <p className="imp-meta">
          Alerta: al menos {d.regla_alerta.umbral} veces el promedio de las {d.regla_alerta.semanas_previas} semanas anteriores y{" "}
          {d.regla_alerta.minimo} afirmaciones; por municipio, en bloques de {d.regla_alerta.semanas_municipio} semanas.
        </p>
      </Seccion>
      <Seccion titulo="Hallazgos revisados de la semana">
        {d.hallazgos.length === 0 ? (
          <p className="imp-vacio">Sin hallazgos revisados esta semana.</p>
        ) : (
          <ul className="imp-hallazgos">
            {d.hallazgos.map((h) => (
              <Hallazgo key={h.hallazgo_id} h={h} />
            ))}
          </ul>
        )}
        <Mas n={d.hallazgos_mas} texto="y {n} hallazgos revisados más en la bandeja" />
      </Seccion>
      <Seccion titulo="Los rivales">
        {d.rivales.length === 0 && <p className="imp-vacio">La campaña no tiene rivales configurados.</p>}
        {d.rivales.map((r) => (
          <div key={r.actor} className="imp-rival">
            <h3>{r.actor}</h3>
            <p>
              Publicó {afirmaciones(r.dice.afirmaciones)} en {r.dice.documentos} documentos{conMedioPropio(r.dice)}.
            </p>
            {r.temas.length > 0 && (
              <p className="imp-meta">Temas: {pares(r.temas.map((t) => ({ etiqueta: t.tema, n: t.afirmaciones })))}.</p>
            )}
            {r.ataques.length > 0 && (
              <p className="imp-meta">Atacó a: {pares(r.ataques.map((x) => ({ etiqueta: x.blanco, n: x.afirmaciones })))}.</p>
            )}
            {r.defensas.length > 0 && (
              <p className="imp-meta">Defendió a: {pares(r.defensas.map((x) => ({ etiqueta: x.blanco, n: x.afirmaciones })))}.</p>
            )}
            <Citas citas={r.citas} mas={r.citas_mas} etiqueta={`Lo que publicó ${r.actor}`} />
          </div>
        ))}
      </Seccion>
      <Seccion titulo="Propuestas nuevas">
        {d.propuestas.length === 0 ? (
          <p className="imp-vacio">Ningún contendiente publicó propuestas nuevas esta semana.</p>
        ) : (
          <ul className="imp-lista">
            {d.propuestas.map((p) => (
              <li key={`${p.actor}-${p.fecha}-${p.texto}`}>
                <strong>{p.actor}</strong> · {p.tema} · {p.origen === "propuesta" ? concrecion(p.concrecion) : "por consolidar"}:{" "}
                {p.texto} <span className="imp-meta">({formatearFecha(p.fecha)})</span>
                {p.enlace && (
                  <>
                    {" "}
                    <a href={p.enlace}>ver el original</a>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}
        <Mas n={d.propuestas_mas} texto="y {n} propuestas más en VETA" />
      </Seccion>
      <Seccion titulo="Encuestas publicadas">
        {d.encuestas.length === 0 ? (
          <p className="imp-vacio">No se publicaron encuestas esta semana.</p>
        ) : (
          <ul className="imp-lista">
            {d.encuestas.map((e) => (
              <li key={`${e.casa}-${e.fecha_publicacion ?? ""}`}>
                <strong>{e.casa}</strong>
                {e.fecha_publicacion && <> · publicada el {formatearFecha(e.fecha_publicacion)}</>}
                {e.muestra !== null && <> · muestra {e.muestra}</>}
                {e.margen !== null && <> · margen ±{e.margen}</>} · registro: {legible(e.registrada_ante)}
                {e.medio && <> · {e.medio}</>}
                {e.medio_propio && <span className="imp-marca">medio propio</span>}
                {e.avisos.length > 0 && <span className="imp-meta"> · {e.avisos.join("; ")}</span>}
              </li>
            ))}
          </ul>
        )}
      </Seccion>
    </>
  )
}

function FilaCelda({ c }: { c: CeldaTema | null }) {
  if (c === null) return <td>—</td>
  return (
    <td>
      {afirmaciones(c.afirmaciones)}
      {c.propuestas + c.por_consolidar > 0 && (
        <>
          {" · "}
          {c.propuestas + c.por_consolidar} propuestas ({concrecion(c.concrecion)})
        </>
      )}
    </td>
  )
}

function Ficha({ d }: { d: FichaRival }) {
  return (
    <>
      <p className="imp-nota">{d.nota}</p>
      <p className="imp-meta">
        Del {formatearFecha(d.periodo.inicio)} al {formatearFecha(d.periodo.fin)} (por fecha de publicación).
      </p>
      {!d.comparabilidad.comparable && (
        <p className="imp-leyenda">
          <span aria-hidden="true">▲</span> {d.comparabilidad.texto}
        </p>
      )}
      <Seccion titulo="Fuerza electoral">
        {d.fuerza.length === 0 ? (
          <p className="imp-vacio">Sin candidaturas cargadas de {d.actor}.</p>
        ) : (
          <table className="imp-tabla">
            <thead>
              <tr>
                <th scope="col">Elección</th>
                <th scope="col">Demarcación</th>
                <th scope="col">Lo postuló</th>
                <th scope="col">Votación</th>
              </tr>
            </thead>
            <tbody>
              {d.fuerza.map((f) => (
                <tr key={`${f.eleccion}-${f.demarcacion}`}>
                  <th scope="row">{f.eleccion}</th>
                  <td>{f.demarcacion}</td>
                  <td>{f.postulado_por.join(", ")}</td>
                  <td>
                    {porcentaje(f.porcentaje)}
                    {f.primero && " · ganó"} <Marcas marcas={f.estimado ? ["estimado"] : []} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Seccion>
      <Seccion titulo="Lo que dice">
        <p>
          {afirmaciones(d.dice.afirmaciones)} en {d.dice.documentos} documentos{conMedioPropio(d.dice)}.
        </p>
        {Object.keys(d.por_tipo).length > 0 && (
          <p className="imp-meta">
            De qué tipo: {pares(Object.entries(d.por_tipo).map(([t, n]) => ({ etiqueta: rotuloTipoAfirmacion(t), n })))}.
          </p>
        )}
        {d.ataques.length > 0 && (
          <p className="imp-meta">Atacó a: {pares(d.ataques.map((x) => ({ etiqueta: x.blanco, n: x.afirmaciones })))}.</p>
        )}
        {d.defensas.length > 0 && (
          <p className="imp-meta">Defendió a: {pares(d.defensas.map((x) => ({ etiqueta: x.blanco, n: x.afirmaciones })))}.</p>
        )}
        {d.encuadres.length > 0 && (
          <p className="imp-meta">
            Encuadres que repite: {pares(d.encuadres.map((e) => ({ etiqueta: `«${e.subtema}»`, n: e.afirmaciones })))}.
          </p>
        )}
        <Citas citas={d.citas} mas={d.citas_mas} etiqueta={`Lo que publicó ${d.actor}`} />
      </Seccion>
      <Seccion titulo="Giras y anuncios">
        {d.giras.total === 0 ? (
          <p className="imp-vacio">Sin visitas registradas en el periodo.</p>
        ) : (
          <p>
            {d.giras.total} visitas; donde más: {pares(d.giras.municipios.map((m) => ({ etiqueta: m.municipio, n: m.visitas })))}
            {d.giras.municipios_mas > 0 && ` y ${d.giras.municipios_mas} municipios más`}.
            {d.giras.con_fecha_de_publicacion > 0 && (
              <span className="imp-meta"> {d.giras.con_fecha_de_publicacion} con la fecha de la nota, no la del evento.</span>
            )}
          </p>
        )}
        {d.anuncios.length === 0 ? (
          <p className="imp-vacio">Sin anuncios capturados de la Biblioteca de Anuncios en el periodo.</p>
        ) : (
          <ul className="imp-lista">
            {d.anuncios.map((g) => (
              <li key={g.moneda}>
                {g.anuncios} anuncios; gasto publicado de {g.minimo ?? "—"} a {g.maximo ?? "sin tope"} {g.moneda} (rangos de la
                Biblioteca, {g.con_gasto} con gasto).
              </li>
            ))}
          </ul>
        )}
      </Seccion>
      <Seccion titulo="Sus propuestas">
        <p>
          {d.propuestas.total} propuestas consolidadas
          {Object.keys(d.propuestas.por_concrecion).length > 0 &&
            ` (${pares(Object.entries(d.propuestas.por_concrecion).map(([k, n]) => ({ etiqueta: concrecion(k), n })))})`}
          {d.propuestas.por_consolidar > 0 && ` y ${d.propuestas.por_consolidar} afirmaciones de propuesta por consolidar`}.
        </p>
        {d.propuestas.ejemplos.length > 0 && (
          <ul className="imp-lista">
            {d.propuestas.ejemplos.map((p) => (
              <li key={p.texto}>
                <strong>{p.tema}</strong> · {concrecion(p.concrecion)}: {p.texto}
              </li>
            ))}
          </ul>
        )}
        <Mas n={d.propuestas.mas} texto="y {n} propuestas más en VETA" />
      </Seccion>
      <Seccion titulo={d.candidato ? `Tema por tema frente a ${d.candidato}` : "Tema por tema"}>
        {d.temas.length === 0 ? (
          <p className="imp-vacio">No hay temas de los que hablen los dos en el periodo.</p>
        ) : (
          <table className="imp-tabla">
            <thead>
              <tr>
                <th scope="col">Tema</th>
                <th scope="col">{d.actor}</th>
                <th scope="col">{d.candidato ?? "Candidato"}</th>
              </tr>
            </thead>
            <tbody>
              {d.temas.map((t) => (
                <tr key={t.tema}>
                  <th scope="row">
                    {t.tema} <Marcas marcas={t.etiquetas} />
                  </th>
                  <FilaCelda c={t.rival} />
                  <FilaCelda c={t.candidato} />
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Seccion>
      <Seccion titulo={`Hallazgos revisados sobre ${d.actor}`}>
        {d.hallazgos.length === 0 ? (
          <p className="imp-vacio">Sin hallazgos revisados sobre {d.actor}.</p>
        ) : (
          <ul className="imp-hallazgos">
            {d.hallazgos.map((h) => (
              <Hallazgo key={h.hallazgo_id} h={h} />
            ))}
          </ul>
        )}
        <Mas n={d.hallazgos_mas} texto="y {n} hallazgos revisados más en la bandeja" />
      </Seccion>
    </>
  )
}

// ------------------------------------------------------------------ resumen informativo (E11, sesión 3)
//
// RF-M2-03 (diseño del 12 nov): informa, no sugiere agenda ni qué decir. Cada cifra con su fuente y su fecha;
// la fecha de una nota se rotula; la demanda con documentos, medio propio y la nota R10. Sin mapa.

const documentos = (n: number): string => `${n} ${n === 1 ? "documento" : "documentos"}`
const deMedioPropio = (n: number): string => (n > 0 ? ` (${n} de medio propio)` : "")
const fechaVisita = (fecha: string, deNota: boolean): string =>
  `${formatearFecha(fecha)}${deNota ? " (fecha de la nota)" : ""}`

function Informativo({ d }: { d: ResumenInformativo }) {
  const p = d.basicos.poblacion
  const e = d.electoral
  const pr = d.prioridad
  const cob = coberturaDe(pr?.cobertura)
  const dis = d.discurso
  const dem = d.demanda
  const v = d.visitas
  return (
    <>
      <dl className="imp-basicos">
        <div>
          <dt>{p ? p.indicador : "Población"}</dt>
          <dd>
            {p ? `${formatearValor(p.valor, p.unidad)} (${p.periodo})` : "sin dato"}
            {p?.fuente && <span className="imp-meta"> · {p.fuente}</span>}
          </dd>
        </div>
        <div>
          <dt>Superficie</dt>
          <dd>{formatearSuperficie(d.basicos.superficie_km2)}</dd>
        </div>
        <div>
          <dt>Localidades</dt>
          <dd>{d.basicos.localidades ?? "sin dato"}</dd>
        </div>
        {d.municipio.cabecera && (
          <div>
            <dt>Cabecera</dt>
            <dd>{d.municipio.cabecera}</dd>
          </div>
        )}
      </dl>
      <p className="imp-meta">
        {e === null ? (
          "La campaña está sin elecciones de referencia configuradas."
        ) : (
          <>
            <strong>{e.eleccion}:</strong>{" "}
            {e.ganador ? `ganó ${e.ganador} con ${porcentaje(e.porcentaje_ganador)}.` : "sin resultados en el municipio."}{" "}
            {e.segmento && <>Segmento de la campaña: {segmentoDe(e.segmento)?.nombre ?? e.segmento}.</>}
            {e.fuente && <> ({e.fuente})</>} <Marcas marcas={[e.estimado ? "estimado" : "", e.incompleto ? "incompleto" : ""].filter(Boolean)} />
          </>
        )}
      </p>
      <p className="imp-meta">
        {pr === null || pr.lugar === null ? (
          "Sin lugar en la prioridad de la campaña (falta su cálculo o algún componente)."
        ) : (
          <>
            Prioridad de la campaña: lugar <strong>{pr.lugar}</strong> de {pr.total} (índice {formatearIndice(pr.indice)}).
          </>
        )}{" "}
        {cob && (
          <>
            Cobertura{pr?.candidato ? ` de ${pr.candidato}` : ""}:{" "}
            <span aria-hidden="true">{cob.icono}</span> <strong>{cob.nombre}</strong> ({cob.descripcion.toLowerCase()}).
          </>
        )}
      </p>
      <div className="imp-dos">
        <Seccion titulo="Datos para citar">
          {d.citables.length === 0 ? (
            <p className="imp-vacio">Sin datos citables revisados del municipio.</p>
          ) : (
            <ul className="imp-lista">
              {d.citables.map((c) => (
                <li key={c.tema}>
                  {/* La frase revisada ya dice su fuente y su periodo (`frase_cifra`); si no, se agregan. */}
                  <strong>{c.tema}.</strong> {c.frase}
                  {!(c.frase.includes(c.periodo) && c.frase.includes(c.fuente.split(" · ")[0] ?? c.fuente)) && (
                    <span className="imp-meta">
                      {" "}
                      ({c.fuente}, {c.periodo})
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
          <Mas n={d.citables_mas} texto="y {n} más en el panel de datos citables" />
          {d.sin_cifra.length > 0 && <p className="imp-meta">Sin cifra municipal revisada: {d.sin_cifra.join(", ")}.</p>}
        </Seccion>
        <Seccion titulo="Lo que se dice aquí">
          {dis.afirmaciones === 0 ? (
            <p className="imp-vacio">Sin afirmaciones capturadas que nombren el municipio.</p>
          ) : (
            <>
              <p>
                {afirmaciones(dis.afirmaciones)} en {documentos(dis.documentos)}
                {deMedioPropio(dis.medio_propio)}
                {dis.primera && dis.ultima && (
                  <>
                    , publicadas del {formatearFecha(dis.primera)} al {formatearFecha(dis.ultima)}
                  </>
                )}
                .
              </p>
              <p className="imp-meta">
                Quién: {pares(dis.actores.map((a) => ({ etiqueta: a.actor, n: a.afirmaciones })))}
                {dis.actores_mas > 0 && ` y ${dis.actores_mas} más`}. Temas:{" "}
                {pares(dis.temas.map((x) => ({ etiqueta: x.tema, n: x.afirmaciones })))}
                {dis.temas_mas > 0 && ` y ${dis.temas_mas} más`}.
              </p>
              <ul className="imp-citas-conversacion" aria-label="Lo que se dice aquí">
                {dis.citas.map((c) => (
                  <li key={`${c.actor}-${c.fecha}-${c.localizador}`}>
                    <p className="imp-cita-texto">
                      {c.forma === "cita_directa" ? <q>{c.texto}</q> : c.texto}{" "}
                      <span className="imp-meta">({rotuloForma(c.forma).toLowerCase()})</span>
                    </p>
                    <p className="imp-meta">
                      {c.actor} · {rotuloTipoAfirmacion(c.tipo)} · {c.medio}
                      {c.medio_propio && " (medio propio)"} · publicada el {formatearFecha(c.fecha)} · {c.localizador}
                      {c.enlace && (
                        <>
                          {" · "}
                          <a href={c.enlace}>ver el original</a>
                        </>
                      )}
                    </p>
                  </li>
                ))}
              </ul>
              <Mas n={dis.citas_mas} texto="y {n} más en la ficha del municipio" />
            </>
          )}
        </Seccion>
      </div>
      <div className="imp-dos">
        <Seccion titulo="Lo que se pide">
          <p className="imp-nota">{dem.nota}</p>
          {dem.documentos === 0 ? (
            <p className="imp-vacio">
              Sin señales de demanda {dem.meses === 0 ? "registradas" : `en los últimos ${dem.meses} meses`}.
            </p>
          ) : (
            <>
              <p>
                {documentos(dem.documentos)}
                {deMedioPropio(dem.medio_propio)} {dem.meses === 0 ? "en todo lo registrado" : `en los últimos ${dem.meses} meses`}.
              </p>
              <ul className="imp-lista">
                {dem.temas.map((x) => (
                  <li key={x.tema}>
                    <strong>{x.tema}:</strong> {documentos(x.documentos)}
                    {deMedioPropio(x.medio_propio)}
                  </li>
                ))}
              </ul>
              <Mas n={dem.temas_mas} texto="y {n} temas más en Dolor y demanda" />
            </>
          )}
        </Seccion>
        <Seccion titulo="Visitas">
          {v.total === 0 || v.ultima === null ? (
            <p className="imp-vacio">Sin visitas {v.actor ? `de ${v.actor} ` : ""}registradas en el municipio.</p>
          ) : (
            <>
              <p>
                {v.total} {v.total === 1 ? "visita" : "visitas"} {v.actor ? `de ${v.actor} ` : ""}publicadas en la prensa; la última, hace{" "}
                {v.ultima.dias} {v.ultima.dias === 1 ? "día" : "días"}: {fechaVisita(v.ultima.fecha, v.ultima.fecha_es_publicacion)}.
              </p>
              <ul className="imp-lista" aria-label="Visitas más recientes">
                {v.recientes.map((x) => (
                  <li key={`${x.fecha}-${x.tipo}-${x.medio ?? ""}`}>
                    {fechaVisita(x.fecha, x.fecha_es_publicacion)} · {legible(x.tipo)}
                    {x.medio && <> · {x.medio}</>}
                    {x.medio_propio && <span className="imp-marca">medio propio</span>}
                    {x.temas.length > 0 && <span className="imp-meta"> · temas: {x.temas.join(", ")}</span>}
                  </li>
                ))}
              </ul>
              <Mas n={v.recientes_mas} texto="y {n} visitas más en Gira y cobertura" />
            </>
          )}
        </Seccion>
      </div>
    </>
  )
}

function Cuerpo({ datos }: { datos: DatosImpresion }) {
  switch (datos.tipo) {
    case "resumen_municipal":
      return <Resumen d={datos} />
    case "hallazgos":
      return <Hallazgos d={datos} />
    case "diagnostico":
      return <Diagnostico d={datos} />
    case "escenarios":
      return <Escenario d={datos} />
    case "reporte_semanal":
      return <Reporte d={datos} />
    case "ficha_rival":
      return <Ficha d={datos} />
    case "resumen_informativo":
      return <Informativo d={datos} />
  }
}

interface PropsImpresion {
  datos: DatosImpresion
  alTerminar?: () => void
  /** Dentro de otra página (vista previa de UI-12): la raíz no es un `main`, porque la página ya tiene uno. */
  incrustada?: boolean
}

export function Impresion({ datos, alTerminar, incrustada = false }: PropsImpresion) {
  useEffect(() => {
    if (!alTerminar) return
    const fuentes = document.fonts?.ready ?? Promise.resolve()
    void fuentes.then(() => alTerminar())
  }, [alTerminar])
  const e = datos.encabezado
  const Raiz = incrustada ? "div" : "main"
  return (
    <Raiz className="imp" data-formato={datos.formato}>
      <Franja datos={datos} lugar="arriba" />
      <header className="imp-cabeza">
        <p className="imp-entregable">
          veta. · {NOMBRE_ENTREGABLE[datos.tipo]} · {e.campana} · {e.fecha_texto}
        </p>
        <h1>{datos.titulo}</h1>
        {datos.estimado && (
          <p className="imp-estimado">
            <span aria-hidden="true">▲</span> Lleva datos estimados: se marcan junto a cada dato.
          </p>
        )}
      </header>
      <Cuerpo datos={datos} />
      <section className="imp-seccion imp-fuentes" aria-labelledby="imp-fuentes">
        <h2 id="imp-fuentes">Fuentes</h2>
        <ul>
          {datos.fuentes.map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
      </section>
      <Franja datos={datos} lugar="abajo" />
    </Raiz>
  )
}

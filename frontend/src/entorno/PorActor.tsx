/**
 * Vista «Por actor» de UI-08 (E9, sesión 5; rediseño del 16 nov 2026): lo que se dice (lo que dicen de él y lo que
 * dice él, por separado), sus propuestas y la ficha del rival en el orden de la ficha impresa. Primero la cifra,
 * luego el detalle. Señales de quien publica, nunca opinión (R10); absolutos y base siempre visibles (R11); medio
 * propio aparte (R8).
 */
import type { EChartsCoreOption } from "echarts/core"
import { useMemo, useState } from "react"

import { Grafica } from "../encuestas/Grafica"
import { MedioPropio, plural } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import type { Actividad, Catalogo, Cita, Menciones, Percepcion, PropuestasActor, Rival, Temas } from "./conversacion"
import { nombreEn } from "./conversacion"
import { ComoSeDecideElTono, VozPercepcion } from "./Percepcion"
import { AvisoR10, ListaCitas, SinMunicipio, TextoBase } from "./PiezasConversacion"
import type { Revision } from "./Revision"
import { CONCRECION, NIVEL_CONCRECION } from "./rotulos"
import { Kpi, Plegable } from "./Visuales"

export { CONCRECION } from "./rotulos"
const concrecion = (c: string | null | undefined) => (c ? (CONCRECION[c] ?? c) : "—")

const entero = (n: number) => new Intl.NumberFormat("es-MX").format(n)

/** Chips de filtro con su conteo; «Todos» primero. */
function Chips({ titulo, opciones, valor, cambiar }: { titulo: string; opciones: [string, string, number][]; valor: string; cambiar: (v: string) => void }) {
  return (
    <div className="ento-chips" role="group" aria-label={titulo}>
      <span className="ento-chips-titulo">{titulo}</span>
      <button type="button" aria-pressed={valor === "todos"} onClick={() => cambiar("todos")}>
        Todos
      </button>
      {opciones.map(([k, texto, n]) => (
        <button key={k} type="button" aria-pressed={valor === k} onClick={() => cambiar(valor === k ? "todos" : k)}>
          {texto} <span className="ento-chip-n">{n}</span>
        </button>
      ))}
    </div>
  )
}

export function LoQueSeDice({
  m,
  percepcion,
  catalogo,
  nombre,
  revision,
}: {
  m: Menciones
  percepcion: Percepcion | null
  catalogo: Catalogo | null
  nombre: (clave: string) => string
  revision?: Revision
}) {
  const quien = nombre(m.actor)
  const blanco = (k: string) => nombreEn(catalogo?.blancos, k)
  const [tema, setTema] = useState("todos")
  const [tipo, setTipo] = useState("todos")
  const temas = Object.entries(m.dice_por_tema)
    .sort(([, a], [, b]) => b.afirmaciones - a.afirmaciones)
    .map(([k, c]): [string, string, number] => [k, nombreEn(catalogo?.temas, k), c.afirmaciones])
  const tipos = Object.entries(m.dice_por_tipo)
    .sort(([, a], [, b]) => b.afirmaciones - a.afirmaciones)
    .map(([k, c]): [string, string, number] => [k, nombreEn(catalogo?.tipos, k), c.afirmaciones])
  const citas = m.recientes_dice.filter((c) => (tema === "todos" || c.tema === tema) && (tipo === "todos" || c.tipo === tipo))
  const recortadas = m.dice.afirmaciones > m.recientes_dice.length
  return (
    <div className="conv">
      <AvisoR10 texto={m.aviso} />
      <SinMunicipio n={m.sin_municipio} filtrado={m.municipio !== null} />

      <div className="ento-bsec" data-tono="marino">
        <span className="ento-bsec-ico" aria-hidden="true">
          ❝
        </span>
        <div>
          <h2>Lo que dicen de {quien}</h2>
          <p>Dos voces: los otros contendientes, y lo que dicen columnistas, medios, partidos y ciudadanía</p>
        </div>
      </div>
      <div className="ento-dos">
        <section className="ento-tarjeta" aria-labelledby="conv-dicen-de">
          <h3 id="conv-dicen-de" className="ento-tarjeta-titulo">
            Otros contendientes
          </h3>
          <p className="ento-detalle">Afirmaciones de otros actores del catálogo que lo nombran o se dirigen a él.</p>
          {m.dicen_de.afirmaciones === 0 ? (
            <p className="ento-vacio">
              <strong>Ningún otro actor lo nombra</strong> en lo recolectado y capturado del periodo. No quiere decir que nadie hable de {quien}: la
              percepción está a la derecha.
            </p>
          ) : (
            <>
              <p className="ento-grande">
                <span className="ento-grande-cifra">{entero(m.dicen_de.afirmaciones)}</span> afirmaciones de otros actores
              </p>
              <p className="ent-conteos">
                {Object.entries(m.dicen_de_por_actor)
                  .sort(([, a], [, b]) => b.afirmaciones - a.afirmaciones)
                  .map(([k, c]) => (
                    <span key={k} className="dis-insignia">
                      {nombre(k)}: {c.afirmaciones}
                    </span>
                  ))}
              </p>
              <ListaCitas citas={m.recientes_dicen_de} catalogo={catalogo} etiqueta={`Lo que dicen otros actores de ${quien}`} revision={revision} />
            </>
          )}
        </section>
        <section className="ento-tarjeta" aria-labelledby="conv-percepcion-actor">
          <h3 id="conv-percepcion-actor" className="ento-tarjeta-titulo">
            Percepción
          </h3>
          <p className="ento-detalle">Juicios sobre {quien} en prensa y redes: el tono y quién lo dice.</p>
          <ComoSeDecideElTono />
          {percepcion === null ? (
            <p className="texto-2" role="status">
              Leyendo la percepción…
            </p>
          ) : (
            <VozPercepcion p={percepcion} catalogo={catalogo} />
          )}
        </section>
      </div>

      <div className="ento-bsec" data-tono="actor">
        <span className="ento-bsec-ico" aria-hidden="true">
          ✎
        </span>
        <div>
          <h2>Lo que dice {quien}</h2>
          <p>
            {plural(m.dice.afirmaciones, "afirmación", "afirmaciones")} en {plural(m.dice.documentos, "documento", "documentos")}. Filtra por tema o
            por tipo y lee cada una con su fuente.
          </p>
        </div>
      </div>
      <section className="ento-tarjeta" aria-label={`Lo que dice ${quien}`}>
        {m.dice.afirmaciones === 0 ? (
          <p className="ento-vacio">Sin afirmaciones suyas en el periodo.</p>
        ) : (
          <>
            <Chips titulo="Tema" opciones={temas} valor={tema} cambiar={setTema} />
            <Chips titulo="Tipo" opciones={tipos} valor={tipo} cambiar={setTipo} />
            {Object.keys(m.ataques_y_defensas).length > 0 && (
              <ul className="ento-lista">
                {Object.entries(m.ataques_y_defensas).map(([t, x]) => (
                  <li key={t}>
                    <strong>{nombreEn(catalogo?.tipos, t)}:</strong> {plural(x.afirmaciones, "afirmación", "afirmaciones")}, dirigidas a{" "}
                    {Object.entries(x.blancos)
                      .sort(([, a], [, b]) => b - a)
                      .map(([k, n]) => `${blanco(k)} (${n})`)
                      .join(", ")}
                    .
                  </li>
                ))}
              </ul>
            )}
            {recortadas && (
              <p className="ento-nota">
                Se muestran las {entero(m.recientes_dice.length)} más recientes de {entero(m.dice.afirmaciones)}; acorta el periodo para ver las
                anteriores.
              </p>
            )}
            {citas.length === 0 ? (
              <p className="ento-vacio">Ninguna afirmación con ese filtro.</p>
            ) : (
              <ListaCitas key={`${tema}-${tipo}`} citas={citas} catalogo={catalogo} etiqueta={`Lo que dice ${quien}`} tope={10} revision={revision} />
            )}
          </>
        )}
      </section>
    </div>
  )
}

const ESCALONES = [
  { clave: "idea_general", titulo: "Idea general", vacio: "Ninguna idea general." },
  { clave: "propuesta", titulo: "Propuesta", vacio: "Ninguna propuesta con mecanismo." },
  {
    clave: "compromiso_cifra_fecha",
    titulo: "Compromiso con cifra y fecha",
    vacio: "Ningún compromiso con cifra y plazo.",
  },
] as const

function Fuente({ c }: { c: Cita }) {
  const liga = c.enlace || c.url
  return (
    <li className="ento-fuente">
      <blockquote className="ento-cita-texto">{c.forma === "cita_directa" ? `«${c.texto}»` : c.texto}</blockquote>
      <p className="ento-cita-meta">
        {c.forma === "cita_directa" ? "Cita directa" : "Paráfrasis"} · {c.medio} {c.medio_propio && <MedioPropio />} · {formatearFecha(c.fecha)} ·{" "}
        {c.localizador}{" "}
        {liga ? (
          <a className="enc-enlace" href={liga} target="_blank" rel="noreferrer">
            Ver el original<span className="sr-only">: {c.titulo}</span>
          </a>
        ) : (
          <span>{c.titulo}</span>
        )}
      </p>
    </li>
  )
}

function TarjetaPropuesta({ x, respaldo, catalogo }: { x: PropuestasActor["propuestas"][number]; respaldo: Record<string, Cita>; catalogo: Catalogo | null }) {
  const fuentes = x.afirmaciones.map((k) => respaldo[k]).filter((c): c is Cita => c !== undefined).sort((a, b) => b.fecha.localeCompare(a.fecha))
  const primera = fuentes[0]
  const liga = primera ? primera.enlace || primera.url : ""
  return (
    <li className="ento-prop">
      <span className="ento-prop-tema">{nombreEn(catalogo?.temas, x.tema)}</span>
      <p className="ento-prop-texto">{x.descripcion}</p>
      {primera ? (
        <p className="ento-cita-meta">
          {primera.medio} · {formatearFecha(primera.fecha)}{" "}
          {liga && (
            <a className="enc-enlace" href={liga} target="_blank" rel="noreferrer">
              Ver de dónde salió<span className="sr-only">: {primera.titulo}</span>
            </a>
          )}
        </p>
      ) : (
        <p className="ento-cita-meta">Sin afirmación de respaldo vigente.</p>
      )}
      {x.municipios.length > 0 && (
        <p className="ento-cita-meta">Municipios: {x.municipios.map((cv) => catalogo?.municipios.find((y) => y.cvegeo === cv)?.nombre ?? cv).join(", ")}</p>
      )}
      {fuentes.length > 0 && (
        <details className="ento-respaldo">
          <summary>{plural(fuentes.length, "afirmación de respaldo", "afirmaciones de respaldo")}</summary>
          <ul className="ento-citas">
            {fuentes.map((c) => (
              <Fuente key={c.clave} c={c} />
            ))}
          </ul>
        </details>
      )}
    </li>
  )
}

export function PropuestasDe({ p, catalogo, nombre, revision }: { p: PropuestasActor; catalogo: Catalogo | null; nombre: string; revision?: Revision }) {
  const fuera = p.propuestas.filter((x) => !ESCALONES.some((e) => e.clave === x.concrecion))
  return (
    <div className="conv">
      <section className="ento-tarjeta" aria-labelledby="conv-propuestas">
        <h2 id="conv-propuestas">
          Propuestas de gobierno de {nombre} ({p.propuestas.length})
        </h2>
        <p className="ento-detalle">
          Todas sus propuestas consolidadas, sin filtro de periodo. Qué tan concreta es cada una: de la idea general al compromiso con cifra y
          fecha. Cada tarjeta dice de dónde salió.
        </p>
        <div className="ento-escalera">
          {ESCALONES.map((e, i) => {
            const lista = p.propuestas.filter((x) => x.concrecion === e.clave)
            return (
              <section key={e.clave} className="ento-peldano" data-escalon={i + 1} aria-label={e.titulo}>
                <p className="ento-peldano-cab">
                  <b>{lista.length}</b> {e.titulo}
                </p>
                {lista.length === 0 ? (
                  <p className="ento-vacio">{e.vacio}</p>
                ) : (
                  <ul className="ento-props">
                    {lista.map((x) => (
                      <TarjetaPropuesta key={x.clave} x={x} respaldo={p.respaldo} catalogo={catalogo} />
                    ))}
                  </ul>
                )}
              </section>
            )
          })}
        </div>
        {fuera.length > 0 && (
          <>
            <h3>Con otra concreción ({fuera.length})</h3>
            <ul className="ento-props">
              {fuera.map((x) => (
                <TarjetaPropuesta key={x.clave} x={x} respaldo={p.respaldo} catalogo={catalogo} />
              ))}
            </ul>
          </>
        )}
      </section>
      {p.por_consolidar.length > 0 && (
        <section className="ento-tarjeta" aria-labelledby="conv-por-consolidar">
          <h2 id="conv-por-consolidar">Dichas pero sin consolidar ({p.por_consolidar.length})</h2>
          <p className="ento-detalle">
            Afirmaciones de tipo propuesta o compromiso que todavía no se agrupan en una propuesta (se consolidan en el panel, «Propuestas»).
          </p>
          <ListaCitas citas={p.por_consolidar} catalogo={catalogo} etiqueta="Afirmaciones por consolidar" revision={revision} />
        </section>
      )}
    </div>
  )
}


/** Quién propone qué en cada tema, con su nivel de concreción (de `/api/entorno/temas`). */
export function LadoALado({ t, nombre, elegir }: { t: Temas; nombre: (clave: string) => string; elegir?: (actor: string) => void }) {
  const orden = t.candidato ? [t.candidato, ...t.contendientes.filter((c) => c !== t.candidato)] : t.contendientes
  const filas = t.filas.filter((f) => orden.some((c) => (f.celdas[c]?.propuestas ?? 0) > 0))
  // De gobierno: sin los temas que la campaña excluye de «vacío» (coalición, proceso electoral, estilo…).
  const deGobierno = t.filas.filter((f) => !f.excluido_de_vacio)
  const quienPropone = (f: Temas["filas"][number]) => orden.filter((c) => (f.celdas[c]?.propuestas ?? 0) > 0)
  const banderas = orden
    .map((c) => [c, deGobierno.filter((f) => { const q = quienPropone(f); return q.length === 1 && q[0] === c }).map((f) => f.descripcion)] as const)
    .filter(([, l]) => l.length > 0)
  const nadie = deGobierno.filter((f) => quienPropone(f).length === 0 && orden.some((c) => (f.celdas[c]?.afirmaciones ?? 0) > 0))
  return (
    <section className="ento-tarjeta" aria-labelledby="conv-lado">
      <h2 id="conv-lado">Lado a lado: quién propone qué</h2>
      <p className="ento-detalle">
        Propuestas con respaldo del {formatearFecha(t.periodo.desde)} al {formatearFecha(t.periodo.hasta)} (el periodo de arriba), por tema y
        contendiente, con la más concreta de cada uno. Un guion: no propone nada sobre el tema en ese periodo.
      </p>
      {(banderas.length > 0 || nadie.length > 0) && (
        <div className="ento-dos ento-banderas">
          <div>
            <h3>Temas que solo uno propone</h3>
            {banderas.length === 0 ? (
              <p className="ento-detalle">Ninguno: en cada tema con propuestas proponen dos o más.</p>
            ) : (
              <ul className="ento-lista">
                {banderas.map(([c, l]) => (
                  <li key={c}>
                    <strong>{nombre(c)}:</strong> {l.join(", ")}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <h3>Temas de los que se habla y nadie propone</h3>
            {nadie.length === 0 ? (
              <p className="ento-detalle">Ninguno en el periodo.</p>
            ) : (
              <p>{nadie.map((f) => f.descripcion).join(" · ")}</p>
            )}
          </div>
        </div>
      )}
      {filas.length === 0 ? (
        <p className="ento-vacio">Ningún contendiente tiene propuestas consolidadas en el periodo.</p>
      ) : (
        <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label="Propuestas por tema y contendiente (se desplaza a lo ancho)">
          <table className="enc-tabla ento-ladoalado">
            <caption className="sr-only">Propuestas por tema y contendiente</caption>
            <thead>
              <tr>
                <th scope="col">Tema</th>
                {orden.map((c) => (
                  <th key={c} scope="col">
                    {elegir ? (
                      <button type="button" className="ento-ladoalado-actor" onClick={() => elegir(c)}>
                        {nombre(c)}
                      </button>
                    ) : (
                      nombre(c)
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filas.map((f) => (
                <tr key={f.tema}>
                  <th scope="row">
                    {f.descripcion}
                  </th>
                  {orden.map((c) => {
                    const x = f.celdas[c]
                    if (!x || x.propuestas === 0) return <td key={c} className="ento-ladoalado-vacio">—</td>
                    const n = NIVEL_CONCRECION[x.concrecion ?? ""]
                    return (
                      <td key={c}>
                        <span className="ento-nivel" data-nivel={n?.nivel ?? 0}>
                          {x.propuestas} · {n?.corto ?? x.concrecion}
                        </span>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

const dinero = (v: string | null | undefined, moneda: string) =>
  v === null || v === undefined ? "sin tope" : Number(v).toLocaleString("es-MX", { style: "currency", currency: moneda, maximumFractionDigits: 0 })

/** Barras apiladas por semana: lo de otras fuentes y lo de medio propio (R8), con la cifra escrita en cada barra. */
export function opcionActividad(a: Actividad): EChartsCoreOption {
  const semanas = a.semanas.map((s) => formatearFecha(s.semana))
  const propios = a.semanas.map((s) => s.conteo.afirmaciones_medio_propio)
  const otros = a.semanas.map((s) => s.conteo.afirmaciones - s.conteo.afirmaciones_medio_propio)
  const etiqueta = (color: string) => ({
    show: true,
    fontSize: 12,
    color,
    formatter: (p: { value: number }) => (p.value > 0 ? String(p.value) : ""),
  })
  return {
    animation: false,
    grid: { left: 32, right: 8, top: 36, bottom: 28 },
    tooltip: { trigger: "axis" },
    legend: { top: 0, left: 0, textStyle: { fontSize: 12 } },
    xAxis: { type: "category", data: semanas, axisLabel: { fontSize: 12 } },
    yAxis: { type: "value", minInterval: 1, axisLabel: { fontSize: 12 } },
    series: [
      { name: "Otras fuentes", type: "bar", stack: "total", data: otros, itemStyle: { color: "#2c4466" }, label: etiqueta("#ffffff") },
      { name: "Medio propio", type: "bar", stack: "total", data: propios, itemStyle: { color: "#e0b04b" }, label: etiqueta("#1a222d") },
    ],
  }
}

/** Barras en espejo: el tema al centro, el candidato a un lado y el rival al otro, con las cifras escritas. */
function EspejoTemas({
  filas,
  candidato,
  actor,
  nombre,
}: {
  filas: Temas["filas"]
  candidato: string
  actor: string
  nombre: (clave: string) => string
}) {
  const max = Math.max(1, ...filas.flatMap((f) => [f.celdas[candidato]?.afirmaciones ?? 0, f.celdas[actor]?.afirmaciones ?? 0]))
  const ancho = (n: number) => `${n > 0 ? Math.max(2, (n / max) * 100) : 0}%`
  const detalle = (c: Temas["filas"][number]["celdas"][string] | undefined) =>
    c && (c.propuestas > 0 || c.afirmaciones_medio_propio > 0) ? (
      <>
        {c.propuestas > 0 && <span>{`${c.propuestas} prop. (${concrecion(c.concrecion)})`}</span>}
        {c.afirmaciones_medio_propio > 0 && (
          <span>
            {c.afirmaciones_medio_propio} de medio propio <MedioPropio />
          </span>
        )}
      </>
    ) : null
  return (
    <div className="ento-espejo">
      <p className="ento-espejo-cab">
        <strong>{nombre(candidato)}</strong>
        <strong>{nombre(actor)}</strong>
      </p>
      <ul className="ento-espejo-lista">
        {filas.map((f) => {
          const c = f.celdas[candidato]
          const r = f.celdas[actor]
          return (
            <li key={f.tema} className="ento-espejo-fila">
              <p className="ento-espejo-tema">{f.descripcion}</p>
              <div className="ento-espejo-par">
                <div className="ento-lado ento-lado-izq">
                  <span className="ento-lado-num">{c?.afirmaciones ?? 0}</span>
                  <span className="ento-lado-pista" aria-hidden="true">
                    <span className="ento-lado-barra" data-lado="candidato" style={{ width: ancho(c?.afirmaciones ?? 0) }} />
                  </span>
                </div>
                <div className="ento-lado ento-lado-der">
                  <span className="ento-lado-pista" aria-hidden="true">
                    <span className="ento-lado-barra" data-lado="rival" style={{ width: ancho(r?.afirmaciones ?? 0) }} />
                  </span>
                  <span className="ento-lado-num">{r?.afirmaciones ?? 0}</span>
                </div>
              </div>
              <div className="ento-espejo-notas">
                <p className="ento-nota-izq">{detalle(c)}</p>
                <p className="ento-nota-der">{detalle(r)}</p>
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export function FichaDelRival({
  r,
  a,
  temas,
  catalogo,
  nombre,
  exportar,
  frases,
  revision,
}: {
  r: Rival
  a: Actividad
  temas: Temas | null
  catalogo: Catalogo | null
  nombre: (clave: string) => string
  exportar: () => void
  /** Lo más reciente que dice el rival (de «Lo que se dice»), para abrir la ficha con sus frases. */
  frases?: readonly Cita[]
  revision?: Revision
}) {
  const quien = nombre(r.actor)
  const municipio = (cv: string) => catalogo?.municipios.find((m) => m.cvegeo === cv)?.nombre ?? cv
  const comunes = (temas?.filas ?? []).filter((f) => r.candidato && (f.celdas[r.candidato]?.afirmaciones ?? 0) > 0 && (f.celdas[r.actor]?.afirmaciones ?? 0) > 0)
  // Para ordenar sus frases: los temas de gobierno que los dos tocan (sin los excluidos de «vacío»).
  const temasComunes = new Set(comunes.filter((f) => !f.excluido_de_vacio).map((f) => f.tema))
  const opcion = useMemo(() => opcionActividad(a), [a])
  const totalSemanas = a.semanas.reduce((s, x) => s + x.conteo.afirmaciones, 0)
  const mayor = a.semanas.reduce<Actividad["semanas"][number] | null>((m, x) => (m === null || x.conteo.afirmaciones > m.conteo.afirmaciones ? x : m), null)
  const descripcion = `Barras de afirmaciones de ${quien} por semana: ${plural(totalSemanas, "afirmación", "afirmaciones")} en ${plural(a.semanas.length, "semana", "semanas")}${
    mayor && mayor.conteo.afirmaciones > 0 ? `; la mayor, la semana del ${formatearFecha(mayor.semana)}, con ${mayor.conteo.afirmaciones}` : ""
  }. Los valores están en la tabla de abajo.`
  return (
    <div className="conv">
      <AvisoR10 texto={r.aviso} />
      <div className="ento-ficha-acciones">
        {r.base_candidato && r.candidato ? <TextoBase base={r.base_candidato} nombre={nombre(r.candidato)} /> : <span />}
        <button type="button" className="ento-exportar" onClick={exportar}>
          Exportar ficha del rival
        </button>
      </div>

      {frases && frases.length > 0 && (
        <section className="ento-tarjeta" aria-labelledby="conv-frases">
          <h2 id="conv-frases">Lo que dice</h2>
          <p className="ento-detalle">
            Citas directas y paráfrasis de prensa, marcadas en cada una. Primero las de temas de gobierno en los que también habla{" "}
            {r.candidato ? nombre(r.candidato) : "el candidato"}, y dentro, las citas directas.
          </p>
          <ListaCitas
            citas={[...frases].sort(
              (x, y) =>
                Number(!temasComunes.has(x.tema)) - Number(!temasComunes.has(y.tema)) ||
                Number(x.forma !== "cita_directa") - Number(y.forma !== "cita_directa") ||
                y.fecha.localeCompare(x.fecha),
            )}
            catalogo={catalogo}
            etiqueta={`Lo que dice ${quien}`}
            tope={3}
            revision={revision}
          />
        </section>
      )}

      <section className="ento-tarjeta" aria-labelledby="conv-resumen">
        <h2 id="conv-resumen">Qué hizo en el periodo</h2>
        <div className="ento-kpis ento-kpis-ficha">
          <Kpi
            titulo
            acento
            rotulo="Afirmaciones"
            valor={entero(r.menciones.dice.afirmaciones)}
            detalle={`en ${plural(r.menciones.dice.documentos, "documento", "documentos")}`}
          />
          <Kpi
            titulo
            rotulo="Giras"
            valor={entero(a.visitas.total)}
            detalle={
              a.visitas.total === 0 ? (
                "Sin visitas registradas en el periodo."
              ) : (
                <>
                  {a.visitas.primera && a.visitas.ultima && <span className="ento-bloque">{`Del ${formatearFecha(a.visitas.primera)} al ${formatearFecha(a.visitas.ultima)}.`}</span>}
                  {a.visitas.con_fecha_de_publicacion > 0 && (
                    <span className="ento-bloque">
                      {`${plural(a.visitas.con_fecha_de_publicacion, "lleva", "llevan")} la fecha de la nota, no la del evento.`}
                    </span>
                  )}
                  <span className="ent-conteos">
                    {a.visitas.municipios.map(([cv, n]) => (
                      <span key={cv} className="dis-insignia">
                        {municipio(cv)}: {n}
                      </span>
                    ))}
                  </span>
                </>
              )
            }
          />
          <Kpi
            titulo
            rotulo="Anuncios y gasto"
            valor={entero(a.anuncios.length)}
            detalle={
              a.anuncios.length === 0 ? (
                "Sin anuncios capturados en el periodo."
              ) : (
                <>
                  {a.gasto.map((g) => (
                    <span key={g.moneda} className="ento-bloque">
                      {plural(g.anuncios, "anuncio", "anuncios")}; {g.con_gasto} con rango de gasto publicado: entre {dinero(g.minimo, g.moneda)} y{" "}
                      {dinero(g.maximo, g.moneda)}.
                    </span>
                  ))}
                </>
              )
            }
          />
          <Kpi
            titulo
            rotulo="Sus propuestas"
            valor={entero(r.propuestas)}
            detalle={
              <>
                <span className="ento-bloque">
                  {plural(r.propuestas, "propuesta consolidada", "propuestas consolidadas")}
                  {r.por_consolidar > 0 && ` y ${r.por_consolidar} por consolidar`}.
                </span>
                <span className="ent-conteos">
                  {Object.entries(r.propuestas_por_concrecion).map(([k, n]) => (
                    <span key={k} className="dis-insignia">
                      {concrecion(k)}: {n}
                    </span>
                  ))}
                </span>
              </>
            }
          />
        </div>
      </section>

      <section className="ento-tarjeta" aria-labelledby="conv-actividad">
        <h2 id="conv-actividad">Actividad por semana</h2>
        <Grafica opcion={opcion} descripcion={descripcion} alto={220} />
        <Plegable>
          <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label="Actividad por semana (se desplaza a lo ancho)">
            <table className="enc-tabla">
              <caption className="sr-only">Afirmaciones de {quien} por semana (de lunes a domingo)</caption>
              <thead>
                <tr>
                  <th scope="col">Semana (lunes)</th>
                  <th scope="col">Afirmaciones</th>
                  <th scope="col">Documentos</th>
                  <th scope="col">De medio propio</th>
                </tr>
              </thead>
              <tbody>
                {a.semanas.map((s) => (
                  <tr key={s.semana}>
                    <th scope="row">{formatearFecha(s.semana)}</th>
                    <td>{s.conteo.afirmaciones}</td>
                    <td>{s.conteo.documentos}</td>
                    <td>{s.conteo.afirmaciones_medio_propio}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Plegable>
      </section>

      {a.anuncios.length > 0 && (
        <section className="ento-tarjeta" aria-labelledby="conv-anuncios">
          <h2 id="conv-anuncios">Anuncios capturados</h2>
          <p className="ento-detalle">Captura de la Biblioteca de Anuncios de Meta: rangos publicados, sin datos de quienes los ven.</p>
          <ul className="ento-citas">
            {a.anuncios.map((x) => (
              <li key={x.anuncio_id} className="ento-cita">
                <p className="ento-cita-meta">
                  {x.anunciante}, desde {formatearFecha(x.fecha_inicio)}
                  {x.fecha_fin ? ` al ${formatearFecha(x.fecha_fin)}` : " (activo)"}; {x.plataformas.join(", ")}
                </p>
                <p className="ento-cita-texto">{x.resumen}</p>
                <p className="ento-cita-pie">
                  <a className="enc-enlace" href={x.url_biblioteca} target="_blank" rel="noreferrer">
                    Ver en la Biblioteca de Anuncios<span className="sr-only">: {x.anunciante}</span>
                  </a>
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="ento-tarjeta" aria-labelledby="conv-tema-tema">
        <h2 id="conv-tema-tema">Tema por tema frente a {r.candidato ? nombre(r.candidato) : "el candidato"}</h2>
        {!r.candidato ? (
          <p className="texto-2">La campaña no tiene candidato configurado.</p>
        ) : temas === null ? (
          <p className="texto-2" role="status">
            Leyendo los temas…
          </p>
        ) : comunes.length === 0 ? (
          <p className="texto-2">No hay temas con afirmaciones de los dos en el periodo.</p>
        ) : (
          <>
            <EspejoTemas filas={comunes} candidato={r.candidato} actor={r.actor} nombre={nombre} />
            <Plegable>
              <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label="Tema por tema (se desplaza a lo ancho)">
                <table className="enc-tabla">
                  <caption className="sr-only">Temas con afirmaciones de los dos</caption>
                  <thead>
                    <tr>
                      <th scope="col">Tema</th>
                      <th scope="col">{nombre(r.candidato)}</th>
                      <th scope="col">{quien}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comunes.map((f) => (
                      <tr key={f.tema}>
                        <th scope="row">{f.descripcion}</th>
                        {[r.candidato as string, r.actor].map((k) => {
                          const c = f.celdas[k]
                          return (
                            <td key={k}>
                              {c?.afirmaciones ?? 0} afirm.
                              {c && c.propuestas > 0 && `, ${c.propuestas} prop. (${concrecion(c.concrecion)})`}
                              {c && c.afirmaciones_medio_propio > 0 && (
                                <span className="enc-sub">
                                  {c.afirmaciones_medio_propio} de medio propio <MedioPropio />
                                </span>
                              )}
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

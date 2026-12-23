/**
 * Pestaña «Tendencia» de UI-09: tendencia por escenario sin mezclar escenarios (RF-M3-09), saldo contra
 * conocimiento y candidato contra quien lo postula (sesión 9 de E8). Cada gráfica trae su tabla: lo que dice el
 * lienzo también se lee.
 */
import { useMemo, useState } from "react"

import { formatearFecha } from "../territorial/formato"
import { type Ficha, nombreDe, type Opciones, type Tendencia as DatosTendencia } from "./datos"
import { Eleccion } from "./Eleccion"
import { Grafica } from "./Grafica"
import {
  COLORES,
  CONOCIMIENTO,
  CORTE_CONOCIMIENTO,
  cuentaDiferencia,
  filasCandidatoPartido,
  filasSaldo,
  formatoPct,
  formatoPuntos,
  type Leyendas,
  leyendas,
  MAX_ACTORES,
  nombreMes,
  opcionSaldo,
  opcionTendencia,
  puntosDe,
  SALDO,
  textoPuntos,
  veredictoDiferencia,
} from "./graficas"
import { GRUPOS, NOMBRE_SALDO, ORIGEN_SALDO } from "./rotulos"
import { Ultimas } from "./Ultimas"

interface Props {
  tendencia: DatosTendencia
  fichas: Ficha[]
  opciones: Opciones | null
}

function Leyenda({ ley, nombreCasa }: { ley: Leyendas; nombreCasa: (c: string) => string }) {
  return (
    <div className="enc-leyenda enct-leyenda">
      <p>
        <span className="enc-leyenda-titulo">Color = actor:</span>
        {ley.actores.map((a) => (
          <span key={a.clave} className="enc-leyenda-item">
            <span className="enc-muestra" style={{ background: a.color }} aria-hidden="true" /> {a.nombre}
          </span>
        ))}
      </p>
      <p>
        <span className="enc-leyenda-titulo">Forma = casa:</span>
        {ley.casas.map((c) => (
          <span key={c.clave} className="enc-leyenda-item">
            <span aria-hidden="true">{c.simbolo.texto}</span> {nombreCasa(c.clave)}
          </span>
        ))}
        <span className="enc-leyenda-item">
          <span aria-hidden="true">○</span> Punto hueco: sin margen publicado
        </span>
      </p>
    </div>
  )
}

export function Tendencia({ tendencia, fichas, opciones }: Props) {
  const nombreCasa = (c: string) => nombreDe(opciones?.casas, c)
  const nombreEscenario = (c: string) => nombreDe(opciones?.escenarios, c)
  const nombreMetrica = (c: string) => (c === SALDO ? NOMBRE_SALDO : nombreDe(opciones?.metricas, c))
  const series = tendencia.series

  const [grupo, setGrupo] = useState<string>("candidato")
  const metricas = useMemo(() => [...new Set(series.filter((s) => s.grupo === grupo).map((s) => s.metrica))].sort(), [series, grupo])
  const [metricaElegida, setMetrica] = useState<string | null>(null)
  const metrica = metricaElegida && metricas.includes(metricaElegida) ? metricaElegida : (metricas[0] ?? "")
  const escenarios = useMemo(
    () => [...new Set(series.filter((s) => s.grupo === grupo && s.metrica === metrica).map((s) => s.escenario))].sort(),
    [series, grupo, metrica],
  )
  const [escenarioElegido, setEscenario] = useState<string | null>(null)
  const escenario = escenarioElegido && escenarios.includes(escenarioElegido) ? escenarioElegido : (escenarios[0] ?? "")

  // Actores con datos en la selección, del que tiene más puntos al que tiene menos.
  const disponibles = useMemo(() => {
    const cuenta = new Map<string, { clave: string; nombre: string; n: number }>()
    for (const s of series.filter((x) => x.metrica === metrica && x.escenario === escenario)) {
      const previo = cuenta.get(s.actor) ?? { clave: s.actor, nombre: s.actor_nombre, n: 0 }
      cuenta.set(s.actor, { ...previo, n: previo.n + s.puntos.length })
    }
    return [...cuenta.values()].sort((a, b) => b.n - a.n || a.nombre.localeCompare(b.nombre, "es"))
  }, [series, metrica, escenario])
  const [elegidos, setElegidos] = useState<string[] | null>(null)
  const actores = (elegidos ?? disponibles.slice(0, MAX_ACTORES).map((a) => a.clave)).filter((a) => disponibles.some((d) => d.clave === a))

  const puntos = useMemo(() => puntosDe(series, { escenario, metrica, actores }), [series, escenario, metrica, actores])
  const claveActores = actores.join(",")
  const { grafica } = useMemo(() => {
    const l = leyendas(
      actores.map((a) => ({ clave: a, nombre: disponibles.find((d) => d.clave === a)?.nombre ?? a })),
      puntos.map((p) => p.casa),
    )
    return { grafica: opcionTendencia(puntos, l, nombreCasa) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [puntos, claveActores, disponibles, opciones])

  const alternar = (clave: string) => {
    const ahora = actores.includes(clave) ? actores.filter((a) => a !== clave) : [...actores, clave]
    setElegidos(ahora.slice(0, MAX_ACTORES))
  }

  // Saldo contra conocimiento: todos los actores con saldo, sin filtro de escenario.
  const { saldos, leySaldo, graficaSaldo } = useMemo(() => {
    const s = filasSaldo(series)
    const a = [...new Map(s.map((f) => [f.actor, { clave: f.actor, nombre: f.actorNombre }])).values()]
    const l = leyendas(a, s.map((f) => f.casa))
    return { saldos: s, leySaldo: l, graficaSaldo: opcionSaldo(s, l, nombreCasa) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [series, opciones])

  const diferencias = useMemo(
    () => filasCandidatoPartido(tendencia.candidato_contra_partido, fichas, nombreCasa),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [tendencia, fichas, opciones],
  )
  const [candidatoElegido, setCandidato] = useState<string | null>(null)
  // Mes de la encuesta (fecha de la serie, «AAAA-MM»). Las que no tienen fecha solo salen en «Todos los meses».
  const [mesCP, setMesCP] = useState("")
  const mesesCP = useMemo(
    () => [...new Set(diferencias.flatMap((d) => (d.fecha ? [d.fecha.slice(0, 7)] : [])))].sort().reverse(),
    [diferencias],
  )
  const mesActivoCP = mesesCP.includes(mesCP) ? mesCP : ""
  const enMesCP = mesActivoCP ? ` en ${nombreMes(mesActivoCP)}` : ""
  const delMesCP = mesActivoCP === "" ? diferencias : diferencias.filter((d) => d.fecha?.slice(0, 7) === mesActivoCP)
  const escalaCP = Math.max(10, Math.ceil(Math.max(0, ...diferencias.flatMap((d) => [Number(d.valor_candidato), Number(d.valor_partido)])) / 10) * 10)
  const nombreActor = (c: string) => series.find((s) => s.actor === c)?.actor_nombre ?? nombreDe(opciones?.actores, c)
  // Candidato contra su partido: uno a la vez o todos. Con uno elegido, un resumen contado de sus filas.
  const candidatos = [...new Set(delMesCP.map((d) => d.candidato))]
    .map((c) => ({ clave: c, nombre: nombreActor(c), n: delMesCP.filter((d) => d.candidato === c).length }))
    .sort((a, b) => b.n - a.n || a.nombre.localeCompare(b.nombre, "es"))
  const candidato = candidatoElegido !== null && candidatos.some((c) => c.clave === candidatoElegido) ? candidatoElegido : null
  const visibles = candidato === null ? delMesCP : delMesCP.filter((d) => d.candidato === candidato)
  const resumenCP = (() => {
    if (candidato === null) return null
    const n = visibles.length
    const arriba = visibles.filter((d) => Number(d.diferencia) > 0).length
    const cuentan = visibles.filter((d) => d.supera_margen === true && Number(d.diferencia) > 0).length
    const de = n === 1 ? "en la única encuesta que lo permite" : `en ${arriba} de ${n} encuestas`
    return n === 1
      ? `${nombreActor(candidato)} ${arriba === 1 ? "rinde más" : "no rinde más"} que quien lo postula ${de}${enMesCP}${cuentan === 1 ? ", y la diferencia supera el margen" : ""}.`
      : `${nombreActor(candidato)} rinde más que quien lo postula ${de}${enMesCP}; en ${cuentan} la diferencia supera el margen publicado.`
  })()
  const etiquetaEncuesta = (clave: string) => {
    const f = fichas.find((x) => x.encuesta_id === clave)
    return f ? `${nombreCasa(f.casa)} · ${f.fecha_serie ? formatearFecha(f.fecha_serie) : "sin fecha"}` : clave
  }
  const noComparables = tendencia.candidato_partido_no_comparables

  return (
    <div className="enc-tendencia">
      <Ultimas series={series} nombreCasa={nombreCasa} nombreMetrica={nombreMetrica} />
      <section className="enc-bloque" aria-labelledby="enc-tendencia-titulo">
        <h2 id="enc-tendencia-titulo">¿Cómo se han movido?</h2>
        <p className="enct-nota">
          Cada línea une solo encuestas de la misma casa y de un escenario; no se suman ni se promedian (R10, R11). La preferencia por
          partido va aparte de la de candidato.
        </p>
        <div className="enct-barra-herramientas">
          <div className="enct-selectores">
          <label>
            Grupo
            <select value={grupo} onChange={(e) => setGrupo(e.target.value)}>
              {GRUPOS.map((g) => (
                <option key={g.clave} value={g.clave}>
                  {g.nombre}
                </option>
              ))}
            </select>
          </label>
          <label>
            Métrica
            <select value={metrica} onChange={(e) => setMetrica(e.target.value)}>
              {metricas.map((m) => (
                <option key={m} value={m}>
                  {nombreMetrica(m)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Escenario
            <select value={escenario} onChange={(e) => setEscenario(e.target.value)}>
              {escenarios.map((e) => (
                <option key={e} value={e}>
                  {nombreEscenario(e)}
                </option>
              ))}
            </select>
          </label>
          </div>
          <fieldset className="enc-actores enct-actores">
            <legend>Actores (hasta {MAX_ACTORES} a la vez)</legend>
            {disponibles.map((a) => (
              <label key={a.clave}>
                <input
                  type="checkbox"
                  checked={actores.includes(a.clave)}
                  disabled={!actores.includes(a.clave) && actores.length >= MAX_ACTORES}
                  onChange={() => alternar(a.clave)}
                />{" "}
                {a.nombre} ({a.n})
              </label>
            ))}
          </fieldset>
        </div>
        {tendencia.sin_fecha.length > 0 && (
          <p className="aviso aviso-ambar enc-aviso" role="status">
            <span aria-hidden="true">●</span> {tendencia.sin_fecha.length} encuestas sin ninguna fecha no entran a la tendencia (ver
            «Encuestas»).
          </p>
        )}
        {puntos.length === 0 ? (
          <p className="texto-2">No hay puntos para esta selección.</p>
        ) : (
          <>
            <Grafica opcion={grafica.opcion} descripcion={grafica.descripcion} alto={380} />
            <p className="enct-nota">
              <span aria-hidden="true">○</span> Punto hueco: sin margen publicado. La barra vertical es el margen de error. Cada forma es una
              casa; el color, un actor.
            </p>
            <details className="enc-tabla-plegable">
              <summary>Ver los valores ({puntos.length})</summary>
              <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label="Tabla (se desplaza a lo ancho)">
                <table className="enc-tabla">
                  <caption className="sr-only">Valores de la tendencia</caption>
                  <thead>
                    <tr>
                      <th scope="col">Fecha</th>
                      <th scope="col">Casa</th>
                      <th scope="col">Actor</th>
                      <th scope="col">Valor</th>
                      <th scope="col">Margen de error</th>
                    </tr>
                  </thead>
                  <tbody>
                    {puntos.map((p) => (
                      <tr key={`${p.encuesta}|${p.actor}`}>
                        <td>
                          {formatearFecha(p.fecha)}
                          {p.tipoFecha === "publicacion" && <span className="enc-sub">Fecha de publicación de la nota</span>}
                        </td>
                        <td>{nombreCasa(p.casa)}</td>
                        <td>{p.actorNombre}</td>
                        <td>{formatoPct(p.valor)}</td>
                        <td>{p.margen === null ? <span className="enc-ambar">Sin margen publicado</span> : `± ${formatoPct(p.margen)}`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </>
        )}
      </section>

      <section className="enc-bloque" aria-labelledby="enc-saldo-titulo">
        <h2 id="enc-saldo-titulo">¿Qué tan conocido y qué tan bien visto?</h2>
        <p className="enct-nota">
          Saldo = opinión buena − mala, calculado; solo cuando la casa no publica el desglose se usa el saldo que publicó. Las líneas
          marcan saldo 0 y {CORTE_CONOCIMIENTO} % de conocimiento: son solo referencias para leer la gráfica.
        </p>
        {saldos.length === 0 ? (
          <p className="texto-2">Ninguna encuesta registrada trae opinión de los actores.</p>
        ) : (
          <>
            <Grafica opcion={graficaSaldo.opcion} descripcion={graficaSaldo.descripcion} alto={380} />
            <Leyenda ley={leySaldo} nombreCasa={nombreCasa} />
            <details className="enc-tabla-plegable">
            <summary>Ver los valores ({saldos.length})</summary>
            <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label="Tabla (se desplaza a lo ancho)">
              <table className="enc-tabla">
                <caption className="sr-only">Saldo de opinión y conocimiento por encuesta</caption>
                <thead>
                  <tr>
                    <th scope="col">Casa y fecha</th>
                    <th scope="col">Actor</th>
                    <th scope="col">Conocimiento</th>
                    <th scope="col">Saldo</th>
                    <th scope="col">Origen del saldo</th>
                  </tr>
                </thead>
                <tbody>
                  {saldos.map((f) => (
                    <tr key={`${f.encuesta}|${f.escenario}|${f.actor}`}>
                      <td>
                        {nombreCasa(f.casa)} · {formatearFecha(f.fecha)}
                      </td>
                      <td>{f.actorNombre}</td>
                      <td>{f.conocimiento === null ? <span className="enc-ambar">Sin conocimiento publicado</span> : formatoPct(f.conocimiento)}</td>
                      <td>{formatoPuntos(f.saldo)}</td>
                      <td>{ORIGEN_SALDO[f.origen] ?? f.origen}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            </details>
          </>
        )}
        <p className="enct-nota">Métrica de conocimiento: {nombreMetrica(CONOCIMIENTO)}.</p>
      </section>

      <section className="enc-bloque" aria-labelledby="enc-cp-titulo">
        <h2 id="enc-cp-titulo">Candidato contra su partido</h2>
        <p className="enct-nota">
          Misma encuesta y mismo escenario, solo intención bruta. Se compara contra el partido o la coalición que la encuesta
          plantea; si no lo dice, contra su partido. No se suman partidos. Solo cuenta la diferencia que supera el margen
          publicado (regla prudente, no prueba estadística).
        </p>
        {diferencias.length === 0 ? (
          <p className="aviso aviso-ambar enc-aviso" role="status">
            <span aria-hidden="true">●</span> Sin comparaciones: ninguna encuesta publica la preferencia por el partido o la
            coalición de sus candidatos. Quién postula a cada uno y su partido se registran en el{" "}
            <a href="/admin/" className="enc-enlace">
              panel de administración
            </a>
            .
          </p>
        ) : (
          <>
            <div className="enct-ultimas-filtros">
              <label className="enct-mes">
                Mes
                <select
                  value={mesActivoCP}
                  onChange={(e) => {
                    const nuevo = e.target.value
                    setMesCP(nuevo)
                    // Si el candidato elegido no aparece en ese mes se vuelve a «Todos» y no reaparece solo después.
                    if (candidatoElegido !== null && !diferencias.some((d) => d.candidato === candidatoElegido && (nuevo === "" || d.fecha?.slice(0, 7) === nuevo)))
                      setCandidato(null)
                  }}
                >
                  <option value="">Todos los meses</option>
                  {mesesCP.map((m) => (
                    <option key={m} value={m}>
                      {nombreMes(m)}
                    </option>
                  ))}
                </select>
              </label>
              <Eleccion etiqueta="Candidato" todas="Todos" opciones={candidatos} valor={candidato} elegir={setCandidato} />
            </div>
            {resumenCP && (
              <p className="enct-cp-resumen" role="status">
                {resumenCP}
              </p>
            )}
            <ul className="enct-cp" aria-label="Candidato contra su partido, una fila por encuesta">
              {visibles.map((d) => (
                <li key={`${d.encuesta_id}|${d.escenario}|${d.candidato}|${d.partido}`} className="enct-cp-fila" data-cuenta={String(d.supera_margen)}>
                  <div className="enct-cp-quien">
                    <strong>{d.etiqueta}</strong>
                    <span>{nombreEscenario(d.escenario)}</span>
                  </div>
                  <div className="enct-cp-barras">
                    {[
                      { nombre: nombreActor(d.candidato), valor: Number(d.valor_candidato), color: COLORES[0] },
                      { nombre: nombreActor(d.partido), valor: Number(d.valor_partido), color: COLORES[1] },
                    ].map((b) => (
                      <div key={b.nombre} className="enct-cp-barra">
                        <span className="enct-barra-nombre">{b.nombre}</span>
                        <span className="enct-pista" aria-hidden="true">
                          <span className="enct-barra" style={{ width: `${(b.valor / escalaCP) * 100}%`, background: b.color }} />
                        </span>
                        <span className="enct-barra-valor">{formatoPct(b.valor)}</span>
                      </div>
                    ))}
                  </div>
                  <div className="enct-cp-dif">
                    <strong className="enct-cp-grande">{textoPuntos(Number(d.diferencia))}</strong>
                    <span>{veredictoDiferencia(d)}</span>
                  </div>
                </li>
              ))}
            </ul>
            <details className="enc-tabla-plegable">
            <summary>Ver los valores ({visibles.length})</summary>
            <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label="Tabla (se desplaza a lo ancho)">
              <table className="enc-tabla">
                <caption className="sr-only">Candidato contra quien lo postula</caption>
                <thead>
                  <tr>
                    <th scope="col">Encuesta</th>
                    <th scope="col">Escenario</th>
                    <th scope="col">Candidato</th>
                    <th scope="col">Contra</th>
                    <th scope="col">Diferencia</th>
                    <th scope="col">¿Cuenta?</th>
                  </tr>
                </thead>
                <tbody>
                  {visibles.map((d) => (
                    <tr key={`${d.encuesta_id}|${d.escenario}|${d.candidato}|${d.partido}`}>
                      <td>{d.etiqueta}</td>
                      <td>{nombreEscenario(d.escenario)}</td>
                      <td>
                        {nombreActor(d.candidato)}: {formatoPct(Number(d.valor_candidato))}
                      </td>
                      <td>
                        {nombreActor(d.partido)}: {formatoPct(Number(d.valor_partido))}
                        <span className="enc-sub">
                          {d.contra === "postulacion" ? "Lo postula según la encuesta" : "Su partido (la encuesta no dice quién lo postula)"}
                        </span>
                      </td>
                      <td>{formatoPuntos(Number(d.diferencia))} puntos</td>
                      <td>{d.supera_margen ? cuentaDiferencia(d) : <span className="enc-ambar">{cuentaDiferencia(d)}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            </details>
          </>
        )}
        {noComparables.length > 0 && (
          <details className="enc-tabla-plegable">
            <summary>No se pudieron comparar ({noComparables.length})</summary>
            <ul className="enc-no-comparables">
              {noComparables.map((n) => (
                <li key={`${n.encuesta_id}|${n.escenario}|${n.candidato}|${n.partido}`}>
                  {etiquetaEncuesta(n.encuesta_id)}
                  {n.candidato && (
                    <>
                      {" "}
                      · {nombreActor(n.candidato)} en «{nombreEscenario(n.escenario)}»
                      {n.partido && <> (contra {nombreActor(n.partido)})</>}
                    </>
                  )}
                  : {n.texto}.
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>
    </div>
  )
}

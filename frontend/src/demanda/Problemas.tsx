/**
 * Bloques del rediseño de «Dolor y demanda» (3 dic 2026): la unidad es el problema concreto (asunto), no el tema
 * ni el documento. «Los problemas que más se repiten» (tabla en escritorio, tarjetas en el teléfono), el resumen
 * por municipio en oraciones de plantilla, los municipios sin cobertura (no son 0) y el apartado de redes. Todo
 * agregado: la única cita es un fragmento ya anonimizado y verificado contra su párrafo (R5); son señales de lo
 * que se publica, no una encuesta (R10, R11).
 */
import { useState } from "react"

import { formatearFecha } from "../discurso/Piezas"
import {
  type DemandaEstatal,
  desgloseQuien,
  MARCA_SIN_VOZ,
  marcasProblema,
  NOMBRE_TONO,
  nombresMunicipios,
  type PercepcionSobre,
  type ProblemaDemanda,
  type RedesDemanda,
  textoFechas,
  textoFuentes,
  textoMunicipios,
  textoSenales,
  useEscritorio,
  vocesProblema,
} from "./datos"

const PROBLEMAS_INICIALES = 12
const MUNICIPIOS_INICIALES = 10

function Marcas({ p }: { p: ProblemaDemanda }) {
  const marcas = marcasProblema(p)
  if (marcas.length === 0) return null
  return (
    <span className="dem-marcas">
      {marcas.map((m) => (
        <span
          key={m}
          className={`dem-marca dem-marca-${m === "Nuevo" ? "nuevo" : m === MARCA_SIN_VOZ ? "sinvoz" : "persistente"}`}
          title={m === MARCA_SIN_VOZ ? "En lo recolectado: puede faltar recolección, no queja" : undefined}
        >
          {m}
        </span>
      ))}
    </span>
  )
}

/** R-17: quién lo plantea, en dos renglones (la gente; la autoridad o el medio) y el desglose debajo. */
function Voces({ p }: { p: ProblemaDemanda }) {
  const voces = vocesProblema(p)
  return (
    <>
      {voces.map((v) => (
        <span key={v.rotulo} className="dem-voz">
          <strong>{v.rotulo}:</strong> {v.texto}
        </span>
      ))}
      <span className="dem-celda-sub">{desgloseQuien(p.quien)}</span>
    </>
  )
}

function CitaEjemplo({ p }: { p: ProblemaDemanda }) {
  if (!p.cita) return <span className="dem-sin-cita">Sin cita verificada</span>
  return (
    <figure className="dem-cita">
      <blockquote>«{p.cita.texto}»</blockquote>
      <figcaption>
        {p.cita.fuente}, {formatearFecha(p.cita.fecha)}
      </figcaption>
    </figure>
  )
}

interface PropsProblemas {
  problemas: ProblemaDemanda[]
  /** Nombre accesible de la lista (y de la tabla). */
  nombre: string
  /** «fuentes» en general; en redes son grupos. */
  fuentes?: "fuentes" | "grupos"
}

/** La lista de problemas por amplitud (municipios × fuentes): las primeras 12 y «Ver más». */
export function ListaProblemas({ problemas, nombre, fuentes = "fuentes" }: PropsProblemas) {
  const [todos, setTodos] = useState(false)
  const escritorio = useEscritorio()
  const visibles = todos ? problemas : problemas.slice(0, PROBLEMAS_INICIALES)
  const textoF = (n: number) => (fuentes === "grupos" ? `${n} ${n === 1 ? "grupo" : "grupos"}` : textoFuentes(n))
  return (
    <>
      {escritorio ? (
        <div className="dem-tabla-marco" tabIndex={0} role="region" aria-label={`${nombre} (se desplaza a lo ancho)`}>
          <table className="dem-tabla dem-tabla-problemas">
            <caption className="sr-only">{nombre}, de más a menos amplio (municipios por fuentes distintas)</caption>
            <thead>
              <tr>
                <th scope="col">Problema</th>
                <th scope="col">Municipios</th>
                <th scope="col">{fuentes === "grupos" ? "Grupos distintos" : "Fuentes distintas"}</th>
                <th scope="col">Quién lo plantea</th>
                <th scope="col">Fechas</th>
                <th scope="col">Cita de ejemplo</th>
              </tr>
            </thead>
            <tbody>
              {visibles.map((p) => (
                <tr key={p.clave}>
                  <th scope="row">
                    <span className="dem-asunto">{p.asunto}</span>
                    <span className="dem-etiqueta">{p.tema_nombre}</span>
                    <Marcas p={p} />
                  </th>
                  <td>
                    <strong>{textoMunicipios(p.municipios.length)}</strong>
                    <span className="dem-celda-sub">{nombresMunicipios(p.municipios)}</span>
                  </td>
                  <td>
                    <strong>{textoF(p.fuentes)}</strong>
                    <span className="dem-celda-sub">{textoSenales(p.senales)}</span>
                  </td>
                  <td className="dem-celda-ancha">
                    <Voces p={p} />
                  </td>
                  <td>{textoFechas(p.primera, p.ultima)}</td>
                  <td className="dem-celda-cita">
                    <CitaEjemplo p={p} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ol className="dem-tarjetas" aria-label={nombre}>
          {visibles.map((p) => (
            <li key={p.clave}>
              <article className="dem-tarjeta" aria-label={p.asunto}>
                <h3 className="dem-asunto">{p.asunto}</h3>
                <p className="dem-tarjeta-tema">
                  <span className="dem-etiqueta">{p.tema_nombre}</span>
                  <Marcas p={p} />
                </p>
                <dl className="dem-tarjeta-datos">
                  <div>
                    <dt>Municipios</dt>
                    <dd>
                      {textoMunicipios(p.municipios.length)}: {nombresMunicipios(p.municipios)}
                    </dd>
                  </div>
                  <div>
                    <dt>{fuentes === "grupos" ? "Grupos" : "Fuentes"}</dt>
                    <dd>
                      {textoF(p.fuentes)}, {textoSenales(p.senales)}
                    </dd>
                  </div>
                  <div>
                    <dt>Quién lo plantea</dt>
                    <dd>
                      <Voces p={p} />
                    </dd>
                  </div>
                  <div>
                    <dt>Fechas</dt>
                    <dd>{textoFechas(p.primera, p.ultima)}</dd>
                  </div>
                </dl>
                <CitaEjemplo p={p} />
              </article>
            </li>
          ))}
        </ol>
      )}
      {!todos && problemas.length > PROBLEMAS_INICIALES && (
        <button type="button" className="dem-mas" onClick={() => setTodos(true)}>
          Ver más ({problemas.length - PROBLEMAS_INICIALES})
        </button>
      )}
    </>
  )
}

/** «En Fresnillo lo más reportado: …» (plantilla, no IA) y, aparte, los municipios sin cobertura. */
export function ResumenMunicipios({ d }: { d: DemandaEstatal }) {
  const [todos, setTodos] = useState(false)
  const lista = todos ? d.resumen_municipios : d.resumen_municipios.slice(0, MUNICIPIOS_INICIALES)
  return (
    <section className="dem-bloque" aria-labelledby="dem-resumen">
      <h2 id="dem-resumen">Lo más reportado en cada municipio</h2>
      {d.resumen_municipios.length === 0 ? (
        <p className="dem-sin">Ningún municipio tiene señales con estos filtros en el periodo.</p>
      ) : (
        <ul className="dem-oraciones">
          {lista.map((m) => (
            <li key={m.cvegeo}>{m.oracion}</li>
          ))}
        </ul>
      )}
      {!todos && d.resumen_municipios.length > MUNICIPIOS_INICIALES && (
        <button type="button" className="dem-mas" onClick={() => setTodos(true)}>
          Ver los {d.resumen_municipios.length} municipios
        </button>
      )}
      {d.sin_cobertura.length > 0 && (
        <details className="dem-todos dem-sin-cobertura">
          <summary>
            {d.sin_cobertura.length === 1 ? "1 municipio sin cobertura" : `${d.sin_cobertura.length} municipios sin cobertura`}
          </summary>
          <p className="dem-sub">
            Sin señales publicadas con estos filtros en el periodo. Sin cobertura no es «sin problemas»: puede que nadie lo haya
            publicado.
          </p>
          <p className="dem-lista-municipios">{d.sin_cobertura.map((m) => m.municipio).join(", ")}</p>
        </details>
      )}
    </section>
  )
}

function TablaPercepcion({ filas }: { filas: PercepcionSobre[] }) {
  return (
    <div className="dem-tabla-marco" tabIndex={0} role="region" aria-label="Lo que se dice de actores y gobiernos (se desplaza a lo ancho)">
      <table className="dem-tabla">
        <caption className="sr-only">Lo que se dice en redes de cada actor o gobierno, por tono</caption>
        <thead>
          <tr>
            <th scope="col">Sobre</th>
            <th scope="col">{NOMBRE_TONO.desfavorable}</th>
            <th scope="col">{NOMBRE_TONO.mixto}</th>
            <th scope="col">{NOMBRE_TONO.favorable}</th>
            <th scope="col">Lo que más se dice</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((x) => (
            <tr key={x.sobre}>
              <th scope="row">{x.nombre}</th>
              <td>{x.desfavorable}</td>
              <td>{x.mixto}</td>
              <td>{x.favorable}</td>
              <td className="dem-celda-ancha">{x.asuntos.join("; ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** «Lo que dice la gente en redes»: separado de la prensa; fuente = grupo. */
export function Redes({ r }: { r: RedesDemanda }) {
  const municipios = r.municipios.slice(0, MUNICIPIOS_INICIALES)
  const vacio = r.publicaciones === 0
  return (
    <section className="dem-bloque dem-redes" aria-labelledby="dem-redes">
      <h2 id="dem-redes">Lo que dice la gente en redes</h2>
      <p className="dem-nota-redes" role="note">
        <span aria-hidden="true">ⓘ</span> {r.nota}
      </p>
      {vacio ? (
        <p className="dem-sin">No hay publicaciones de redes con estos filtros en el periodo.</p>
      ) : (
        <>
          <p className="dem-sub">
            {r.publicaciones === 1 ? "1 publicación" : `${r.publicaciones} publicaciones`} de{" "}
            {r.grupos === 1 ? "1 grupo" : `${r.grupos} grupos`}: {textoSenales(r.senales)} de demanda y{" "}
            {r.percepciones === 1 ? "1 opinión" : `${r.percepciones} opiniones`} sobre actores y gobiernos.
          </p>
          <h3>Los problemas más repetidos en redes</h3>
          {r.problemas.length === 0 ? (
            <p className="dem-sin">Las publicaciones no traen señales de demanda con estos filtros.</p>
          ) : (
            <ListaProblemas problemas={r.problemas} nombre="Problemas más repetidos en redes" fuentes="grupos" />
          )}
          {municipios.length > 0 && (
            <>
              <h3>Municipios con más conversación</h3>
              <ol className="dem-conversacion">
                {municipios.map((m) => (
                  <li key={m.cvegeo}>
                    <strong>{m.municipio}</strong>{" "}
                    <span>
                      {m.publicaciones === 1 ? "1 publicación" : `${m.publicaciones} publicaciones`},{" "}
                      {m.grupos === 1 ? "1 grupo" : `${m.grupos} grupos`}
                    </span>
                  </li>
                ))}
              </ol>
            </>
          )}
          {r.percepcion.length > 0 && (
            <>
              <h3>Lo que dicen de actores y gobiernos</h3>
              <p className="dem-sub">Opiniones publicadas, contadas por tono. Nunca se dice quién las escribió.</p>
              <TablaPercepcion filas={r.percepcion} />
            </>
          )}
        </>
      )}
    </section>
  )
}

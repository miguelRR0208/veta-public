/**
 * UI-14 «Dolor y demanda» (E11, sesión 5; rediseño visual C-49; reestructura del 3 dic 2026).
 * La unidad es el problema concreto (asunto), no el tema ni el documento: contar documentos por tema medía la
 * cobertura de los medios y repetía la misma noticia. Arriba, la franja (señales, problemas distintos, municipios
 * con señales y periodo) y la nota de honestidad (R10, R11); después los filtros (periodo, «Quién lo dice» y
 * «Fuente») y «Ver en el mapa»; «Los problemas que más se repiten» por amplitud (municipios × fuentes distintas);
 * lo más reportado en cada municipio en oraciones de plantilla, con los municipios sin cobertura aparte (no son
 * 0); con campaña activa, «Dónde coincide lo que se pide con un indicador adverso» («coincidencia, no causa»); el
 * apartado «Lo que dice la gente en redes», separado de la prensa; y al final «Notas por tema y municipio» (C-38).
 * Sin nombres de personas (R5): la única cita es un fragmento anonimizado y verificado.
 */
import { type MouseEvent, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { formatearFecha } from "../discurso/Piezas"
import {
  type CruceDemanda,
  type DemandaEstatal,
  type FuenteDemanda,
  FUENTES_DEMANDA,
  NOMBRE_FUENTE,
  NOMBRE_PERIODO_DEMANDA,
  NOMBRE_QUIEN,
  PERIODO_POR_OMISION,
  PERIODOS_DEMANDA,
  type PeriodoDemanda,
  QUIEN_DEMANDA,
  type QuienDemanda,
  rutaMapaDemanda,
  temaPorOmision,
  textoDocumentos,
  textoFuentes,
  textoSenales,
  textoSentido,
  useDemandaEstatal,
} from "./datos"
import { CitasRedes } from "./CitasRedes"
import { NotasAutomaticas } from "./NotasAutomaticas"
import { ListaProblemas, Redes, ResumenMunicipios } from "./Problemas"
import "../entorno/entorno.css"
import "./demanda.css"

type Api = ReturnType<typeof crearCliente>
const formatoNumero = new Intl.NumberFormat("es-MX")

function Cruce({ cruce, nota, minimo }: { cruce: CruceDemanda[]; nota: string; minimo: number }) {
  return (
    <section className="dem-bloque" aria-label="Cruce con indicadores">
      <h2>Dónde coincide lo que se pide con un indicador adverso</h2>
      <div className="dem-regla">
        <p>
          <span aria-hidden="true">ⓘ</span> {nota}
        </p>
        <details className="dem-ayuda">
          <summary aria-label="Cuándo coinciden">¿Cuándo coinciden?</summary>
          <p>
            Coinciden: el municipio está en el quintil adverso del indicador y tiene al menos {minimo}{" "}
            {minimo === 1 ? "documento" : "documentos"} de cualquier medio, incluido el medio propio. Los indicadores de
            cada tema se asignan en la configuración de la campaña (panel).
          </p>
        </details>
      </div>
      {cruce.length === 0 && (
        <div className="dem-vacio">
          <span className="dem-vacio-cifra">0</span>
          <p>La campaña no tiene indicadores asignados a los temas de la demanda.</p>
        </div>
      )}
      {cruce.map((c) => {
        const coinciden = c.filas.filter((f) => f.coincide)
        return (
          <article key={`${c.tema}|${c.indicador}`} className="dem-cruce">
            <h3>
              {c.tema_nombre} frente a {c.indicador_nombre}
            </h3>
            <p className="dem-sub">
              {textoSentido(c.sentido)}
              {c.periodo && `, periodo ${c.periodo}`}
            </p>
            {c.filas.length === 0 ? (
              <p className="dem-sin">Ningún municipio con demanda de este tema en el periodo.</p>
            ) : (
              <>
                {coinciden.length > 0 ? (
                  <ul className="dem-fichas" aria-label={`Municipios donde coinciden: ${c.tema_nombre} frente a ${c.indicador_nombre}`}>
                    {coinciden.map((f) => (
                      <li key={f.cvegeo} className="dem-ficha">
                        <span className="dem-coincide">Coinciden</span>
                        <strong className="dem-ficha-nombre">{f.municipio}</strong>
                        <span className="dem-ficha-dato">{textoDocumentos(f.documentos)}</span>
                        <span className="dem-ficha-dato">Indicador: {f.valor ?? "Sin dato"}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="dem-sin">Ningún municipio coincide en este periodo.</p>
                )}
                <details className="dem-todos">
                  <summary>Ver todos los municipios ({c.filas.length})</summary>
                  <div className="dem-tabla-marco" tabIndex={0} role="region" aria-label={`${c.tema_nombre} frente a ${c.indicador_nombre} (se desplaza a lo ancho)`}>
                    <table className="dem-tabla">
                      <caption className="sr-only">
                        Documentos de {c.tema_nombre} por municipio frente a {c.indicador_nombre}
                      </caption>
                      <thead>
                        <tr>
                          <th scope="col">Municipio</th>
                          <th scope="col">Documentos</th>
                          <th scope="col">Valor del indicador</th>
                          <th scope="col">Quintil adverso</th>
                          <th scope="col">Coinciden</th>
                        </tr>
                      </thead>
                      <tbody>
                        {c.filas.map((f) => (
                          <tr key={f.cvegeo}>
                            <th scope="row">{f.municipio}</th>
                            <td>{textoDocumentos(f.documentos)}</td>
                            <td>{f.valor ?? "Sin dato"}</td>
                            <td>{f.desfavorable ? "Sí" : "No"}</td>
                            <td>{f.coincide ? <span className="dem-coincide">◆ Coinciden</span> : "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              </>
            )}
          </article>
        )
      })}
    </section>
  )
}

function Franja({ d, meses }: { d: DemandaEstatal; meses: PeriodoDemanda }) {
  const fechas = d.desde ? `${formatearFecha(d.desde)} al ${formatearFecha(d.hasta)}` : `Hasta el ${formatearFecha(d.hasta)}`
  const conSenales = d.resumen_municipios.length
  return (
    <dl className="dem-franja">
      <div className="dem-cifra-grande dem-cifra-tema">
        <dt>señales de demanda</dt>
        <dd>
          <span className="dem-cifra-num">{formatoNumero.format(d.senales)}</span>
          <span className="dem-tema-cifra">de {textoFuentes(d.fuentes)} distintas</span>
        </dd>
      </div>
      <div className="dem-cifra-grande">
        <dt>{d.problemas.length === 1 ? "problema distinto" : "problemas distintos"}</dt>
        <dd>{formatoNumero.format(d.problemas.length)}</dd>
      </div>
      <div className="dem-cifra-grande dem-cifra-tema">
        <dt>{conSenales === 1 ? "municipio con señales" : "municipios con señales"}</dt>
        <dd>
          <span className="dem-cifra-num">{formatoNumero.format(conSenales)}</span>
          <span className="dem-tema-cifra">{d.sin_cobertura.length} sin cobertura</span>
        </dd>
      </div>
      <div className="dem-cifra-grande dem-cifra-periodo">
        <dt>periodo</dt>
        <dd>
          <span className="dem-tema-nombre">{meses === 0 ? "Todo el historial" : `Últimos ${NOMBRE_PERIODO_DEMANDA[meses]}`}</span>
          <span className="dem-tema-cifra">{fechas}</span>
        </dd>
      </div>
    </dl>
  )
}

function Vacio({ d }: { d: DemandaEstatal }) {
  return (
    <div className="dem-vacio" role="status">
      <span className="dem-vacio-cifra">0</span>
      <p>
        {d.meses === 0 ? "Todavía no hay" : `En los últimos ${d.meses} meses no hay`} señales de demanda con estos filtros. Que no
        haya señales no significa que no haya problemas.
      </p>
    </div>
  )
}

interface Props {
  api: Api
  campanaId: number | null
  navegar?: (ruta: string) => void
}

function Botones<T extends string | number>({
  nombre,
  opciones,
  valor,
  elegir,
  texto,
}: {
  nombre: string
  opciones: readonly T[]
  valor: T
  elegir: (v: T) => void
  texto: (v: T) => string
}) {
  return (
    <div className="dem-filtro">
      <span className="dem-filtro-nombre" aria-hidden="true">
        {nombre}
      </span>
      <div className="dem-grupo-botones" role="group" aria-label={nombre}>
        {opciones.map((o) => (
          <button key={o} type="button" aria-pressed={o === valor} onClick={() => elegir(o)}>
            {texto(o)}
          </button>
        ))}
      </div>
    </div>
  )
}

export function Demanda({ api, campanaId, navegar }: Props) {
  const [meses, setMeses] = useState<PeriodoDemanda>(PERIODO_POR_OMISION)
  const [quien, setQuien] = useState<QuienDemanda>("todos")
  const [fuente, setFuente] = useState<FuenteDemanda>("todas")
  const lectura = useDemandaEstatal(api, true, meses, campanaId, quien, fuente)
  const d = lectura?.estado === "listo" ? lectura.datos : null
  const ruta = rutaMapaDemanda(d ? temaPorOmision(d) : null)
  const alMapa = (e: MouseEvent<HTMLAnchorElement>) => {
    if (!navegar || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
    e.preventDefault()
    navegar(ruta)
  }

  return (
    <section className="dem" aria-label="Dolor y demanda">
      {d && d.senales > 0 && <Franja d={d} meses={meses} />}
      <p className="dem-nota dem-honestidad" role="note">
        <span aria-hidden="true">ⓘ</span>{" "}
        {d?.nota_honestidad ??
          "Son señales de lo que se publica, no una encuesta. Que un municipio no tenga señales no significa que no tenga problemas."}
      </p>

      <div className="dem-barra-herr">
        <Botones
          nombre="Periodo (fecha de publicación de la nota)"
          opciones={PERIODOS_DEMANDA}
          valor={meses}
          elegir={setMeses}
          texto={(p) => NOMBRE_PERIODO_DEMANDA[p]}
        />
        <Botones nombre="Quién lo dice" opciones={QUIEN_DEMANDA} valor={quien} elegir={setQuien} texto={(q) => NOMBRE_QUIEN[q]} />
        <Botones nombre="Fuente" opciones={FUENTES_DEMANDA} valor={fuente} elegir={setFuente} texto={(f) => NOMBRE_FUENTE[f]} />
        <a className="dem-mapa" href={ruta} onClick={alMapa}>
          Ver en el mapa
        </a>
      </div>

      {lectura?.estado === "error" && (
        <div className="dem-vacio dem-error" role="alert">
          <span className="dem-vacio-cifra" aria-hidden="true">✕</span>
          <p>No se pudo leer la demanda del estado.</p>
        </div>
      )}
      {lectura?.estado === "cargando" && (
        <p className="texto-2" role="status">
          Leyendo la demanda…
        </p>
      )}
      {d && (
        <section className="dem-bloque" aria-labelledby="dem-problemas">
          <h2 id="dem-problemas">Los problemas que más se repiten</h2>
          {d.senales === 0 ? (
            <Vacio d={d} />
          ) : (
            <>
              <p className="dem-sub">
                Ordenados por amplitud: en cuántos municipios aparece por cuántas fuentes distintas lo publicaron (un medio o un
                grupo cuenta una vez, aunque repita la nota). {textoSenales(d.senales)} en total.
                {d.senales_sin_asunto > 0 && ` ${textoSenales(d.senales_sin_asunto)} sin asunto no se cuentan aquí.`}
              </p>
              <ListaProblemas problemas={d.problemas} nombre="Los problemas que más se repiten" />
            </>
          )}
        </section>
      )}
      {d && d.senales > 0 && <ResumenMunicipios d={d} />}
      {d?.cruce && <Cruce cruce={d.cruce} nota={d.nota_cruce} minimo={d.minimo_documentos} />}
      {d && d.cruce === null && (
        <p className="dem-sin">El cruce con indicadores es de la campaña: elige una campaña activa para verlo.</p>
      )}
      {d?.redes && <Redes r={d.redes} />}
      {d?.redes && <CitasRedes api={api} meses={meses} quien={quien} />}
      <NotasAutomaticas api={api} />
      <p className="dem-pie">
        Lo que se pide en todo el estado según lo que se publica (notas, videos, registros y grupos públicos de redes): quejas,
        peticiones y problemas reportados, por asunto y por municipio. {textoDocumentos(d?.documentos ?? 0)} con señales en el
        periodo.
      </p>
    </section>
  )
}

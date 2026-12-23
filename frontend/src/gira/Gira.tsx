/**
 * UI-07 «Gira y cobertura» (E11, sesión 4; diseño aprobado el 12 nov; rediseño C-50). Arriba, una barra de
 * herramientas: el selector de actor (píldoras si son 5 o menos; el candidato por omisión), «Ver en el mapa», el
 * aviso «Solo lo que publica la prensa» y, plegada, la base de cálculo del actor. Tres bloques:
 * 1. **Prioritarios que no ha visitado:** los N primeros del índice de prioridad de la campaña sin visita publicada
 *    en la ventana, en tarjetas con su lugar, los días desde la última visita (todo el historial; rotulada si la
 *    fecha es de la nota), el índice como barra y la clase. Para un rival se ve la misma lista, con la prioridad de
 *    la campaña.
 * 2. **¿Cómo va la cobertura de los municipios?:** cuatro tarjetas de cifra, una por clase, que filtran la tabla de
 *    los 58 por índice (visitas con las de medio propio aparte, menciones por tipo plegables, temas y última
 *    visita); en el teléfono, tarjetas.
 * 3. **Visitas:** línea de tiempo por mes con el medio propio marcado, la fecha de nota rotulada y los temas.
 *
 * «Ver en el mapa» abre la capa «Cobertura». VETA informa: no sugiere a dónde ir ni qué decir (decisión 19).
 * Nada `sticky` encima de controles (axe `target-size` a 390 px).
 */
import { type CSSProperties, type MouseEvent, type ReactNode, useEffect, useMemo, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { type Categoria, formatearIndice } from "../campana/formato"
import type { Referencia } from "../discurso/datos"
import { FechaDePublicacion, formatearFecha, MedioPropio, plural } from "../discurso/Piezas"
import { legible, rotuloTipoAfirmacion, rotuloTipoEvento } from "../discurso/rotulos"
import { VisorEvidencia } from "../discurso/VisorEvidencia"
import { useCatalogo } from "../entorno/conversacion"
import {
  type Cobertura,
  coberturaDe,
  conteoPorClase,
  desdeMeses,
  type FilaCobertura,
  type FiltroClase,
  filtrarPorClase,
  NOMBRE_PERIODO,
  nombreMes,
  PERIODOS_VISITAS,
  type PeriodoVisitas,
  porMes,
  rutaFicha,
  rutaMapaCobertura,
  temasOrdenados,
  textoDias,
  useCobertura,
  useVisitasEstado,
  type VisitasEstado,
} from "./datos"
import "../discurso/discurso.css"
import "../encuestas/encuestas.css"
import "./gira.css"

type Api = ReturnType<typeof crearCliente>

/** Los 9 tipos de afirmación tal cual (decisión 3), en el orden del catálogo. */
const TIPOS_MENCION = ["vision", "diagnostico", "propuesta", "compromiso", "ataque", "defensa", "alianza", "dato_citado", "otro"] as const
const TEMAS_VISIBLES = 3
/** Hasta cuántos actores se ven como píldoras; con más, un selector. */
const MAX_PILDORAS = 5

/** Ancho de escritorio con escucha: la tabla pasa a tarjetas en el teléfono. */
function useAncho(): boolean {
  const consulta = "(min-width: 768px)"
  const [ancho, setAncho] = useState(() => window.matchMedia?.(consulta).matches ?? true)
  useEffect(() => {
    const m = window.matchMedia?.(consulta)
    if (!m) return
    const cambiar = () => setAncho(m.matches)
    m.addEventListener("change", cambiar)
    return () => m.removeEventListener("change", cambiar)
  }, [])
  return ancho
}

/** Chip de la clase de cobertura: icono (con el color de la categoría) y nombre; el color nunca va solo. */
function Clase({ categoria }: { categoria: Categoria | null }) {
  if (!categoria) return <span className="gir-chip">Sin clase</span>
  return (
    <span className="gir-chip">
      <span className="gir-icono" style={{ color: categoria.color }} aria-hidden="true">
        {categoria.icono}
      </span>
      {categoria.nombre}
    </span>
  )
}

/** Índice de prioridad (0 a 100) como barra corta, con la cifra escrita al lado. */
function Indice({ indice, rotulo = false }: { indice: string | null; rotulo?: boolean }) {
  const n = Number(indice)
  const pct = indice === null || Number.isNaN(n) ? 0 : Math.max(0, Math.min(100, n))
  if (indice === null || Number.isNaN(n)) return <span className="gir-sub-dato">Sin índice</span>
  return (
    <span className="gir-indice">
      <span className="gir-barra" aria-hidden="true">
        <span className="gir-barra-relleno" style={{ width: `${pct}%` }} />
      </span>
      <span className="gir-indice-n">
        {rotulo ? "Índice " : <span className="sr-only">Índice </span>}
        {formatearIndice(indice)}
      </span>
    </span>
  )
}

function UltimaVisita({ fecha, esNota, dias }: { fecha: string | null; esNota: boolean | null; dias: number | null }) {
  if (!fecha) return <span className="texto-2">Sin visita registrada</span>
  return (
    <span className="gir-fecha-ultima">
      <span>{formatearFecha(fecha)}</span>
      <span className="gir-sub-dato">{textoDias(dias)}</span>
      {esNota && <FechaDePublicacion />}
    </span>
  )
}

function Enlace({ href, navegar, children }: { href: string; navegar?: (ruta: string) => void; children: ReactNode }) {
  const alPulsar = (e: MouseEvent<HTMLAnchorElement>) => {
    if (!navegar || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
    e.preventDefault()
    navegar(href)
  }
  return (
    <a className="gir-enlace" href={href} onClick={alPulsar}>
      {children}
    </a>
  )
}

// ------------------------------------------------------------------------------------- bloque 1

function Prioritarios({ c, navegar }: { c: Cobertura; navegar?: (ruta: string) => void }) {
  const sinVisita = c.prioritarios_sin_visita
  return (
    <section className="gir-bloque" aria-labelledby="gira-prioritarios">
      <h2 id="gira-prioritarios">Prioritarios que no ha visitado</h2>
      <p className="gir-sub">
        De los {c.prioritarios_n} primeros lugares del índice de prioridad de la campaña, los que no tienen una visita publicada de{" "}
        {c.actor.nombre} en el periodo. Los días cuentan desde la última visita de todo el historial.
      </p>
      {sinVisita.length === 0 ? (
        <p className="texto-2 gir-vacio">Todos los prioritarios tienen al menos una visita publicada en el periodo.</p>
      ) : (
        <ol className="gir-prioritarios">
          {sinVisita.map((p) => (
            <li key={p.cvegeo} className="gir-prio">
              <div className="gir-prio-cab">
                <span className="gir-lugar" aria-label={`Lugar ${p.lugar}`}>
                  {p.lugar}
                </span>
                <Enlace href={rutaFicha(p.cvegeo)} navegar={navegar}>
                  {p.municipio}
                </Enlace>
              </div>
              <p className="gir-prio-dias">{p.ultima_visita ? textoDias(p.dias_desde_ultima) : "Sin visita registrada"}</p>
              {p.ultima_visita && (
                <p className="gir-prio-nota">
                  <span>Última visita: {formatearFecha(p.ultima_visita)}</span>
                  {p.ultima_visita_es_publicacion && <FechaDePublicacion />}
                </p>
              )}
              <Indice indice={p.indice} rotulo />
              <Clase categoria={coberturaDe(p.clasificacion)} />
            </li>
          ))}
        </ol>
      )}
      {c.sin_indice.length > 0 && (
        <p className="gir-sub gir-sin-indice">Sin índice (le falta un componente): {c.sin_indice.map((m) => m.municipio).join(", ")}.</p>
      )}
    </section>
  )
}

// ------------------------------------------------------------------------------------- bloque 2

function Menciones({ f }: { f: FilaCobertura }) {
  const tipos = TIPOS_MENCION.filter((t) => (f.menciones_por_tipo[t] ?? 0) > 0)
  if (f.menciones === 0) return <>0</>
  return (
    <details className="gir-plegable">
      <summary>{plural(f.menciones, "mención", "menciones")}</summary>
      <ul>
        {tipos.map((t) => (
          <li key={t}>
            {rotuloTipoAfirmacion(t)}: {f.menciones_por_tipo[t]}
          </li>
        ))}
      </ul>
    </details>
  )
}

function Temas({ temas, nombre }: { temas: Record<string, number>; nombre: (clave: string) => string }) {
  const lista = temasOrdenados(temas, nombre)
  if (lista.length === 0) return <span className="texto-2">Sin temas</span>
  const visibles = lista.slice(0, TEMAS_VISIBLES)
  return (
    <span>
      {visibles.map((t) => `${t.nombre} (${t.n})`).join(", ")}
      {lista.length > TEMAS_VISIBLES && ` y ${plural(lista.length - TEMAS_VISIBLES, "tema más", "temas más")}`}
    </span>
  )
}

function Visitas({ f }: { f: FilaCobertura }) {
  return (
    <>
      <span className="gir-n">{f.visitas}</span>
      {f.visitas_solo_medio_propio > 0 && <span className="gir-sub-dato">{f.visitas_solo_medio_propio} solo en medio propio</span>}
    </>
  )
}

function TablaCobertura({
  filas,
  nombre,
  tipos,
  navegar,
}: {
  filas: FilaCobertura[]
  nombre: (clave: string) => string
  tipos: boolean
  navegar?: (ruta: string) => void
}) {
  return (
    <div className="gir-tabla-marco" tabIndex={0} role="region" aria-label="Cobertura por municipio (se desplaza a lo ancho)">
      <table className="gir-tabla">
        <caption className="sr-only">Cobertura por municipio, ordenada por índice de prioridad</caption>
        <thead>
          <tr>
            <th scope="col">Lugar</th>
            <th scope="col">Municipio</th>
            <th scope="col">Clase</th>
            <th scope="col">Visitas</th>
            {tipos ? (
              TIPOS_MENCION.map((t) => (
                <th key={t} scope="col">
                  {rotuloTipoAfirmacion(t)}
                </th>
              ))
            ) : (
              <th scope="col">Menciones</th>
            )}
            <th scope="col">Temas</th>
            <th scope="col">Última visita</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((f) => (
            <tr key={f.cvegeo}>
              <td className="gir-celda-lugar">{f.lugar ?? "—"}</td>
              <th scope="row">
                <Enlace href={rutaFicha(f.cvegeo)} navegar={navegar}>
                  {f.municipio}
                </Enlace>
                <Indice indice={f.indice} />
              </th>
              <td>
                <Clase categoria={coberturaDe(f.clasificacion)} />
              </td>
              <td>
                <Visitas f={f} />
              </td>
              {tipos ? (
                TIPOS_MENCION.map((t) => <td key={t}>{f.menciones_por_tipo[t] ?? 0}</td>)
              ) : (
                <td>
                  <Menciones f={f} />
                </td>
              )}
              <td>
                <Temas temas={f.temas} nombre={nombre} />
              </td>
              <td>
                <UltimaVisita fecha={f.ultima_visita} esNota={f.ultima_visita_es_publicacion} dias={f.dias_desde_ultima} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function TarjetasCobertura({ filas, nombre, navegar }: { filas: FilaCobertura[]; nombre: (clave: string) => string; navegar?: (ruta: string) => void }) {
  return (
    <ul className="gir-tarjetas">
      {filas.map((f) => (
        <li key={f.cvegeo}>
          <article className="gir-tarjeta" aria-label={`Cobertura de ${f.municipio}`}>
            <div className="gir-tarjeta-cab">
              <span className="gir-lugar" aria-label={f.lugar === null ? "Sin lugar" : `Lugar ${f.lugar}`}>
                {f.lugar ?? "—"}
              </span>
              <div>
                <Enlace href={rutaFicha(f.cvegeo)} navegar={navegar}>
                  {f.municipio}
                </Enlace>
                <Indice indice={f.indice} rotulo />
              </div>
            </div>
            <Clase categoria={coberturaDe(f.clasificacion)} />
            <dl className="gir-datos">
              <div>
                <dt>Visitas</dt>
                <dd>
                  <Visitas f={f} />
                </dd>
              </div>
              <div>
                <dt>Menciones</dt>
                <dd>
                  <Menciones f={f} />
                </dd>
              </div>
              <div className="gir-dato-ancho">
                <dt>Temas</dt>
                <dd>
                  <Temas temas={f.temas} nombre={nombre} />
                </dd>
              </div>
              <div className="gir-dato-ancho">
                <dt>Última visita</dt>
                <dd>
                  <UltimaVisita fecha={f.ultima_visita} esNota={f.ultima_visita_es_publicacion} dias={f.dias_desde_ultima} />
                </dd>
              </div>
            </dl>
          </article>
        </li>
      ))}
    </ul>
  )
}

function CoberturaContraPrioridad({ c, nombre, navegar }: { c: Cobertura; nombre: (clave: string) => string; navegar?: (ruta: string) => void }) {
  const ancho = useAncho()
  const [clase, setClase] = useState<FiltroClase>("todas")
  const [tipos, setTipos] = useState(false)
  const conteo = conteoPorClase(c.filas)
  const filas = filtrarPorClase(c.filas, clase)
  return (
    <section className="gir-bloque" aria-labelledby="gira-cobertura">
      <h2 id="gira-cobertura">¿Cómo va la cobertura de los municipios?</h2>
      <p className="gir-sub">Cada municipio cae en una clase según lo que la prensa publicó del actor en el periodo. Pulsa una clase para ver solo esos municipios.</p>
      <div className="gir-filtro" role="group" aria-label="Municipios por clase">
        <button type="button" className="gir-todos" aria-pressed={clase === "todas"} onClick={() => setClase("todas")}>
          Todos ({c.filas.length})
        </button>
        <div className="gir-clases">
          {conteo.map(({ categoria, municipios }) => (
            <button
              key={categoria.clave}
              type="button"
              className="gir-clase-card"
              style={{ "--gir-color": categoria.color } as CSSProperties}
              aria-pressed={clase === categoria.clave}
              onClick={() => setClase(clase === categoria.clave ? "todas" : (categoria.clave as FiltroClase))}
            >
              <span className="gir-clase-num">{municipios}</span>{" "}
              <span className="gir-clase-nombre">
                <span className="gir-icono" style={{ color: categoria.color }} aria-hidden="true">
                  {categoria.icono}
                </span>
                {categoria.nombre}
              </span>{" "}
              <span className="gir-clase-def">{categoria.descripcion}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="gir-tabla-barra">
        <p className="gir-conteo-filas">
          Mostrando {filas.length} de {c.filas.length} municipios, por índice de prioridad
        </p>
        {ancho && (
          <button type="button" className="dis-boton dis-boton-suave gir-tipos" aria-pressed={tipos} onClick={() => setTipos(!tipos)}>
            {tipos ? "Ocultar los tipos de mención" : "Mostrar los 9 tipos de mención"}
          </button>
        )}
      </div>
      {filas.length === 0 ? (
        <p className="texto-2 gir-vacio">Ningún municipio en esa clase.</p>
      ) : ancho ? (
        <TablaCobertura filas={filas} nombre={nombre} tipos={tipos} navegar={navegar} />
      ) : (
        <TarjetasCobertura filas={filas} nombre={nombre} navegar={navegar} />
      )}
    </section>
  )
}

// ------------------------------------------------------------------------------------- bloque 3

function LineaDeTiempo({ v, nombre, abrir }: { v: VisitasEstado; nombre: (clave: string) => string; abrir: (r: Referencia) => void }) {
  if (v.total === 0) return <p className="texto-2 gir-vacio">No hay visitas publicadas en el periodo.</p>
  return (
    <>
      <dl className="gir-franja">
        <div>
          <dt>Visitas publicadas</dt>
          <dd>{v.total}</dd>
        </div>
        <div>
          <dt>Municipios visitados</dt>
          <dd>{v.municipios}</dd>
        </div>
        {v.con_fecha_de_publicacion > 0 && (
          <div>
            <dt>Con la fecha de la nota que las informa</dt>
            <dd>{v.con_fecha_de_publicacion}</dd>
          </div>
        )}
        {v.en_medio_propio > 0 && (
          <div>
            <dt>Salieron en medio propio</dt>
            <dd>{v.en_medio_propio}</dd>
          </div>
        )}
      </dl>
      {porMes(v.visitas).map(({ mes, visitas }) => (
        <section key={mes} className="gir-mes" aria-label={nombreMes(mes)}>
          <h3 className="gir-mes-tit">
            <span>{nombreMes(mes)}</span>
            <span className="gir-mes-n">{plural(visitas.length, "visita", "visitas")}</span>
          </h3>
          <ul className="gir-visitas">
            {visitas.map((x) => {
              const temas = temasOrdenados(x.temas, nombre)
              return (
                <li key={x.evento_id}>
                  <article className="gir-visita" aria-label={`Visita a ${x.municipio}, ${formatearFecha(x.fecha)}`}>
                    <span className="gir-fecha-chip">{formatearFecha(x.fecha)}</span>
                    <div className="gir-visita-cuerpo">
                      <div className="gir-visita-cab">
                        <strong>{x.municipio}</strong>
                        <span className="dis-insignia">{rotuloTipoEvento(x.tipo)}</span>
                        {x.acompana && <span className="dis-insignia">Acompaña a {x.actor_nombre}</span>}
                        {x.fecha_es_publicacion && <FechaDePublicacion />}
                      </div>
                      {x.localidad && <p className="gir-linea">{x.localidad}</p>}
                      {temas.length === 0 ? (
                        <p className="gir-linea">Sin temas registrados</p>
                      ) : (
                        <ul className="gir-temas" aria-label="Temas tratados">
                          {temas.map((t) => (
                            <li key={t.clave} className="gir-tema">
                              {t.nombre} ({t.n})
                            </li>
                          ))}
                        </ul>
                      )}
                      {x.con_quien.length > 0 && <p className="gir-linea">Con: {x.con_quien.join(", ")}</p>}
                      <p className="gir-linea">
                        {x.documento_titulo ?? "Documento sin título"}
                        {x.medio && `, ${x.medio}`} {x.medio_propio && <MedioPropio />}
                      </p>
                      <button type="button" className="dis-boton dis-boton-suave gir-evidencia" onClick={() => abrir({ tipo: "evento", clave: x.evento_id })}>
                        Ver evidencia
                      </button>
                    </div>
                  </article>
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </>
  )
}

function BloqueVisitas({ api, actor, nombre }: { api: Api; actor: string | null; nombre: (clave: string) => string }) {
  const [meses, setMeses] = useState<PeriodoVisitas>(0)
  const [evidencia, setEvidencia] = useState<Referencia | null>(null)
  const desde = useMemo(() => desdeMeses(meses, new Date()), [meses])
  const lectura = useVisitasEstado(api, actor, desde)
  return (
    <section className="gir-bloque" aria-labelledby="gira-visitas">
      <h2 id="gira-visitas">Visitas</h2>
      <div className="gir-periodo" role="group" aria-label="Periodo de las visitas">
        {PERIODOS_VISITAS.map((p) => (
          <button key={p} type="button" aria-pressed={p === meses} onClick={() => setMeses(p)}>
            {NOMBRE_PERIODO[p]}
          </button>
        ))}
      </div>
      {lectura?.estado === "error" && <p className="aviso aviso-critico">No se pudieron leer las visitas.</p>}
      {(lectura === null || lectura.estado === "cargando") && (
        <p className="texto-2 gir-vacio" role="status">
          Leyendo las visitas…
        </p>
      )}
      {lectura?.estado === "listo" && <LineaDeTiempo v={lectura.datos} nombre={nombre} abrir={setEvidencia} />}
      {evidencia && <VisorEvidencia key={`${evidencia.tipo}/${evidencia.clave}`} api={api} inicial={evidencia} cerrar={() => setEvidencia(null)} />}
    </section>
  )
}

// ------------------------------------------------------------------------------------- pantalla

interface Props {
  api: Api
  hayCampana: boolean
  candidato: string | null
  navegar?: (ruta: string) => void
}

function SelectorActor({ c, elegir }: { c: Cobertura; elegir: (clave: string) => void }) {
  if (c.actores.length > MAX_PILDORAS) {
    return (
      <label className="gir-selector">
        Actor
        <select value={c.actor.clave} onChange={(e) => elegir(e.target.value)}>
          {c.actores.map((a) => (
            <option key={a.clave} value={a.clave}>
              {a.nombre}
              {a.es_candidato ? " (candidato de la campaña)" : ""}
            </option>
          ))}
        </select>
      </label>
    )
  }
  return (
    <div className="gir-actor" role="group" aria-label="Actor">
      {c.actores.map((a) => (
        <button key={a.clave} type="button" className="gir-pildora" aria-pressed={a.clave === c.actor.clave} onClick={() => elegir(a.clave)}>
          {a.nombre}
          {a.es_candidato && <span className="gir-pildora-sub">candidato de la campaña</span>}
        </button>
      ))}
    </div>
  )
}

export function Gira({ api, hayCampana, candidato, navegar }: Props) {
  const [elegido, setElegido] = useState<string | null>(null)
  const lectura = useCobertura(api, hayCampana, elegido)
  const c = lectura?.estado === "listo" ? lectura.datos : null
  const catalogo = useCatalogo(api)
  const temas = catalogo.estado === "listo" ? catalogo.datos.temas : []
  const nombreTema = (clave: string) => temas.find((t) => t.clave === clave)?.nombre ?? legible(clave)

  return (
    <section className="enc gira" aria-label="Gira y cobertura">
      {!hayCampana && <p className="aviso aviso-ambar">Esta pantalla es de la campaña: elige una campaña activa para verla.</p>}
      {lectura?.estado === "error" && <p className="aviso aviso-critico">No se pudo leer la cobertura de la campaña.</p>}
      {lectura?.estado === "cargando" && (
        <p className="texto-2" role="status">
          Leyendo la cobertura…
        </p>
      )}
      {c && (
        <>
          <div className="gir-barra-herr">
            <div className="gir-fila">
              <SelectorActor c={c} elegir={setElegido} />
              <a
                className="gir-mapa"
                href={rutaMapaCobertura(c.actor.clave, candidato)}
                onClick={(e) => {
                  if (!navegar || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
                  e.preventDefault()
                  navegar(rutaMapaCobertura(c.actor.clave, candidato))
                }}
              >
                Ver en el mapa
              </a>
            </div>
            <p className="gir-aviso" role="note">
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                <circle cx="8" cy="8" r="6.5" />
                <path d="M8 7v4.5M8 4.6v.1" strokeLinecap="round" />
              </svg>
              <span>{c.aviso}</span>
            </p>
            {c.base && (
              <details className="gir-base">
                <summary>¿De dónde salen estos números?</summary>
                <p>
                  Base de cálculo de {c.actor.nombre}: {plural(c.base.documentos, "documento", "documentos")} del {formatearFecha(c.base.periodo_inicio)} al{" "}
                  {formatearFecha(c.base.periodo_fin)} (mínimo {c.base.minimo}).
                </p>
              </details>
            )}
          </div>
          {c.base?.aviso && (
            <p className="aviso aviso-ambar gir-ambar" role="status">
              <span aria-hidden="true">▲</span> {c.base.aviso}
            </p>
          )}
          <Prioritarios c={c} navegar={navegar} />
          <CoberturaContraPrioridad key={c.actor.clave} c={c} nombre={nombreTema} navegar={navegar} />
        </>
      )}
      {c && <BloqueVisitas key={c.actor.clave} api={api} actor={c.actor.clave} nombre={nombreTema} />}
    </section>
  )
}

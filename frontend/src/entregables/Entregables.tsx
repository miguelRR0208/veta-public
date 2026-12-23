/**
 * Exportación (UI-12; RF-G-08, RT-08, R7; diseño del 6 nov 2026, rediseño C-50). Formulario en tres pasos a la
 * izquierda (qué entregar, detalles, para quién y en qué formato), vista previa a la derecha dibujada con la
 * misma vista de impresión que usa el exportador, y abajo lo que ya se exportó. En el teléfono, todo en una columna.
 *
 * Llega prellenada desde los accesos directos (ficha, capas y bandeja) por la dirección. El trabajador genera
 * el archivo de uno en uno: la fila queda «En cola» y la pantalla consulta el estado cada pocos segundos hasta
 * que se puede descargar. El backend valida todo otra vez (R7: solo hallazgos revisados; veda de encuestas).
 */
import { useEffect, useMemo, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { useEscenarios } from "../campana/datos"
import { useBandeja } from "../hallazgos/datos"
import { Impresion } from "../impresion/Impresion"
import { type DatosImpresion, NOMBRE_ENTREGABLE } from "../impresion/tipos"
import { useBusqueda } from "../territorial/datos"
import { formatearFecha } from "../territorial/formato"
import {
  DESCRIPCION_ENTREGABLE,
  type Exportacion,
  exportar,
  FORMATOS,
  type Formato,
  leerPrellenado,
  MUNICIPALES,
  NOMBRE_ESTADO,
  NOMBRE_FORMATO,
  pedirVistaPrevia,
  type Solicitud,
  TIPOS_ENTREGABLE,
  type TipoEntregable,
  useOpciones,
  useRegistro,
} from "./datos"
import "../discurso/discurso.css"
import "../territorial/territorial.css"
import "../impresion/impresion.css"
import "./entregables.css"

type Api = ReturnType<typeof crearCliente>

const FECHA_HORA = new Intl.DateTimeFormat("es-MX", { dateStyle: "medium", timeStyle: "short" })
const fechaHora = (iso: string) => {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : FECHA_HORA.format(d)
}

function ElegirMunicipio({ api, elegido, elegir }: { api: Api; elegido: { cvegeo: string; nombre: string } | null; elegir: (m: { cvegeo: string; nombre: string } | null) => void }) {
  const [texto, setTexto] = useState("")
  const resultados = useBusqueda(api, elegido ? "" : texto).filter((t) => t.nivel === "municipio")
  if (elegido) {
    return (
      <div className="entg-campo">
        <p>
          Municipio: <strong>{elegido.nombre}</strong> ({elegido.cvegeo})
        </p>
        <button type="button" className="dis-boton dis-boton-suave" onClick={() => elegir(null)}>
          Cambiar de municipio
        </button>
      </div>
    )
  }
  return (
    <div className="entg-campo">
      <label htmlFor="ent-municipio">Municipio del resumen</label>
      <input id="ent-municipio" type="search" value={texto} onChange={(ev) => setTexto(ev.target.value)} placeholder="Escribe el nombre" autoComplete="off" />
      {resultados.length > 0 && (
        <ul className="entg-resultados" aria-label="Municipios encontrados">
          {resultados.map((t) => (
            <li key={t.cvegeo}>
              <button type="button" className="dis-boton dis-boton-suave" onClick={() => elegir({ cvegeo: t.cvegeo, nombre: t.nombre })}>
                {t.nombre}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function ElegirHallazgos({ api, marcados, marcar }: { api: Api; marcados: Set<string>; marcar: (id: string) => void }) {
  const lectura = useBandeja(api, { estado: "revisado", caducados: false }, 0)
  const revisados = lectura?.estado === "listo" ? lectura.datos.hallazgos.filter((h) => h.exportable) : []
  return (
    <fieldset className="entg-campo entg-hallazgos">
      <legend>Hallazgos</legend>
      <p className="terr-nota">Solo salen hallazgos revisados por una persona y vigentes (R7). Si no marcas ninguno, salen todos.</p>
      {lectura?.estado === "cargando" && (
        <p className="texto-2" role="status">
          Leyendo los hallazgos revisados…
        </p>
      )}
      {lectura?.estado === "listo" && revisados.length === 0 && <p className="texto-2">No hay hallazgos revisados y vigentes.</p>}
      {revisados.map((h) => (
        <label key={h.hallazgo_id} className="entg-opcion">
          <input type="checkbox" checked={marcados.has(h.hallazgo_id)} onChange={() => marcar(h.hallazgo_id)} />
          <span>
            {h.oracion} <span className="terr-nota">({h.hallazgo_id})</span>
          </span>
        </label>
      ))}
    </fieldset>
  )
}

function Registro({ filas, error }: { filas: Exportacion[] | null; error: boolean }) {
  return (
    <section className="entg-registro" aria-labelledby="ent-registro-titulo">
      <h2 id="ent-registro-titulo">Lo que ya se exportó</h2>
      <p className="entg-ayuda">Qué se exportó, en qué formato y para quién (RT-08).</p>
      {error && <p className="aviso aviso-critico">No se pudo leer el registro.</p>}
      {filas === null && !error && (
        <p className="texto-2" role="status">
          Leyendo el registro…
        </p>
      )}
      {filas !== null && filas.length === 0 && <p className="texto-2">Todavía no se ha exportado nada en esta campaña.</p>}
      {filas !== null && filas.length > 0 && (
        <ul className="entg-filas">
          {filas.map((f) => {
            const nombre = NOMBRE_ENTREGABLE[f.tipo as TipoEntregable] ?? f.tipo
            return (
              <li key={f.id} className="entg-fila">
                <div className="entg-fila-texto">
                  <p className="entg-fila-nombre">{nombre}</p>
                  <p className="entg-fila-para">Para: {f.destinatario}</p>
                  <p className="entg-fila-fecha">
                    <time dateTime={f.creado_en}>{fechaHora(f.creado_en)}</time>
                  </p>
                </div>
                <div className="entg-fila-estado">
                  <span className="entg-chip">{f.formato.toUpperCase()}</span>
                  <span className="entg-pildora" data-estado={f.estado}>
                    {NOMBRE_ESTADO[f.estado]}
                  </span>
                  {f.estado === "fallida" && f.error && <span className="entg-motivo">{f.error}</span>}
                </div>
                {f.descarga && (
                  <a className="entg-descargar" href={f.descarga} download>
                    Descargar <span className="sr-only">{`${nombre} del ${fechaHora(f.creado_en)}`}</span>
                  </a>
                )}
                {f.sha256 && (
                  <details className="entg-huella">
                    <summary>Huella del archivo</summary>
                    <p>
                      Sirve para comprobar que el archivo no cambió (SHA-256).
                      <code title={f.sha256}>{f.sha256}</code>
                    </p>
                  </details>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

/** El domingo de la semana que empieza en `lunes` (AAAA-MM-DD), sin pasar por la zona horaria. */
function domingo(lunes: string): string {
  const [a, m, d] = lunes.split("-").map(Number)
  const f = new Date(Date.UTC(a ?? 0, (m ?? 1) - 1, (d ?? 1) + 6))
  return f.toISOString().slice(0, 10)
}

function Paso({ n, id, titulo, children }: { n: number; id: string; titulo: string; children: React.ReactNode }) {
  return (
    <section className="entg-paso" aria-labelledby={id}>
      <h2 id={id} className="entg-paso-titulo">
        <span className="entg-numero" aria-hidden="true">
          {n}
        </span>
        <span className="sr-only">{n}. </span>
        {titulo}
      </h2>
      {children}
    </section>
  )
}

interface Props {
  api: Api
  hayCampana: boolean
  /** Cada cuánto se consulta el estado de lo que está en cola (milisegundos). */
  intervalo?: number
}

export function Entregables({ api, hayCampana, intervalo = 3000 }: Props) {
  const inicial = useMemo(() => leerPrellenado(window.location.search), [])
  const [tipo, setTipo] = useState<TipoEntregable>(inicial.tipo)
  const [formato, setFormato] = useState<Formato>(FORMATOS[inicial.tipo][0] ?? "pdf")
  const [municipio, setMunicipio] = useState(inicial.cvegeo ? { cvegeo: inicial.cvegeo, nombre: inicial.nombre ?? inicial.cvegeo } : null)
  const [escenarioId, setEscenarioId] = useState<number | null>(inicial.escenario ?? null)
  const [marcados, setMarcados] = useState<Set<string>>(() => new Set(inicial.hallazgos))
  const [semana, setSemana] = useState<string | null>(null)
  const [rival, setRival] = useState<string | null>(inicial.actor ?? null)
  const [destinatario, setDestinatario] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [vista, setVista] = useState<DatosImpresion | null>(null)
  const [vuelta, setVuelta] = useState(0)

  const lecturaRegistro = useRegistro(api, hayCampana, vuelta)
  // El último registro leído se queda a la vista mientras se consulta otra vez (sin parpadeo).
  const [registro, setRegistro] = useState<Exportacion[] | null>(null)
  if (lecturaRegistro?.estado === "listo" && lecturaRegistro.datos !== registro) setRegistro(lecturaRegistro.datos)
  const enCola = registro?.some((f) => f.estado === "encolada") ?? false
  useEffect(() => {
    if (!enCola) return
    const espera = setTimeout(() => setVuelta((v) => v + 1), intervalo)
    return () => clearTimeout(espera)
  }, [enCola, intervalo, registro])

  const lecturaEscenarios = useEscenarios(api, hayCampana && tipo === "escenarios", 0)
  const escenarios = lecturaEscenarios?.estado === "listo" ? lecturaEscenarios.datos : []
  const lecturaOpciones = useOpciones(api, hayCampana && (tipo === "reporte_semanal" || tipo === "ficha_rival"))
  const opciones = lecturaOpciones?.estado === "listo" ? lecturaOpciones.datos : null
  const destinatarios = [...new Set((registro ?? []).map((f) => f.destinatario))]
  const pideDetalles = MUNICIPALES.includes(tipo) || tipo === "escenarios" || tipo === "hallazgos" || tipo === "reporte_semanal" || tipo === "ficha_rival"

  const cambiarTipo = (nuevo: TipoEntregable) => {
    setTipo(nuevo)
    setFormato(FORMATOS[nuevo][0] ?? "pdf")
    setVista(null)
    setError(null)
  }
  const marcar = (id: string) => {
    const nuevos = new Set(marcados)
    if (nuevos.has(id)) nuevos.delete(id)
    else nuevos.add(id)
    setMarcados(nuevos)
  }

  const solicitud = (): Solicitud | string => {
    const para = destinatario.trim()
    if (para === "") return "Escribe para quién es el entregable."
    if (MUNICIPALES.includes(tipo) && !municipio) return "Elige el municipio del resumen."
    if (tipo === "escenarios" && !escenarioId) return "Elige el escenario."
    if (tipo === "ficha_rival" && !rival) return "Elige el rival."
    return {
      tipo,
      formato,
      destinatario: para,
      cvegeo: MUNICIPALES.includes(tipo) ? (municipio?.cvegeo ?? null) : null,
      escenario_id: tipo === "escenarios" ? escenarioId : null,
      hallazgos: tipo === "hallazgos" && marcados.size > 0 ? [...marcados] : null,
      semana: tipo === "reporte_semanal" ? semana : null,
      actor: tipo === "ficha_rival" ? rival : null,
    }
  }

  const previa = async () => {
    const s = solicitud()
    if (typeof s === "string") return setError(s)
    setOcupado(true)
    setError(null)
    const r = await pedirVistaPrevia(api, s)
    setOcupado(false)
    if ("error" in r) return setError(r.error)
    setVista(r.datos)
  }

  const pedir = async () => {
    const s = solicitud()
    if (typeof s === "string") return setError(s)
    setOcupado(true)
    setError(null)
    const r = await exportar(api, s)
    setOcupado(false)
    if ("error" in r) return setError(r.error)
    setVuelta((v) => v + 1)
  }

  return (
    <section className="entg" aria-label="Entregables">
      {!hayCampana ? (
        <p className="aviso aviso-ambar entg-aviso" role="status">
          <span aria-hidden="true">●</span> Elige una campaña activa para exportar.
        </p>
      ) : (
        <>
          <div className="entg-cuerpo">
            <form
              className="entg-formulario"
              aria-label="Qué exportar"
              onSubmit={(ev) => {
                ev.preventDefault()
                void pedir()
              }}
            >
              <Paso n={1} id="ent-paso-1" titulo="¿Qué quieres entregar?">
                <div role="radiogroup" aria-label="Entregable" className="entg-tarjetas">
                  {TIPOS_ENTREGABLE.map((t) => (
                    <label key={t} className="entg-tarjeta">
                      <input type="radio" name="tipo" value={t} checked={tipo === t} onChange={() => cambiarTipo(t)} />
                      <span className="entg-tarjeta-cuerpo">
                        <span className="entg-tarjeta-nombre">{NOMBRE_ENTREGABLE[t]}</span>
                        <span className="entg-tarjeta-detalle">{DESCRIPCION_ENTREGABLE[t]}</span>
                        <svg className="entg-palomita" viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" focusable="false">
                          <circle cx="10" cy="10" r="10" />
                          <path d="M5.5 10.5l3 3 6-6.5" />
                        </svg>
                      </span>
                    </label>
                  ))}
                </div>
              </Paso>

              <Paso n={2} id="ent-paso-2" titulo="Detalles">
                {!pideDetalles && <p className="entg-vacio">Este entregable no necesita más datos.</p>}
                {MUNICIPALES.includes(tipo) && <ElegirMunicipio api={api} elegido={municipio} elegir={setMunicipio} />}
                {tipo === "escenarios" && (
                  <div className="entg-campo">
                    <label htmlFor="ent-escenario">Escenario</label>
                    <select id="ent-escenario" value={escenarioId ?? ""} onChange={(ev) => setEscenarioId(Number(ev.target.value) || null)}>
                      <option value="">Elige un escenario…</option>
                      {escenarios.map((e) => (
                        <option key={e.id} value={e.id}>
                          {e.nombre}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                {tipo === "hallazgos" && <ElegirHallazgos api={api} marcados={marcados} marcar={marcar} />}
                {tipo === "reporte_semanal" && (
                  <div className="entg-campo">
                    <label htmlFor="ent-semana">Semana (de lunes a domingo)</label>
                    <select id="ent-semana" value={semana ?? ""} onChange={(ev) => setSemana(ev.target.value || null)}>
                      <option value="">La última semana cerrada</option>
                      {(opciones?.semanas ?? []).map((lunes) => (
                        <option key={lunes} value={lunes}>
                          Del {formatearFecha(lunes)} al {formatearFecha(domingo(lunes))}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                {tipo === "ficha_rival" && (
                  <div className="entg-campo">
                    <label htmlFor="ent-rival">Rival</label>
                    <select id="ent-rival" value={rival ?? ""} onChange={(ev) => setRival(ev.target.value || null)}>
                      <option value="">Elige un rival…</option>
                      {(opciones?.rivales ?? []).map((r) => (
                        <option key={r.clave} value={r.clave}>
                          {r.nombre}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </Paso>

              <Paso n={3} id="ent-paso-3" titulo="¿Para quién y en qué formato?">
                <div className="entg-campo">
                  <span className="entg-etiqueta" id="ent-formato">
                    Formato
                  </span>
                  <div role="radiogroup" aria-labelledby="ent-formato" className="entg-formatos">
                    {FORMATOS[tipo].map((f) => (
                      <label key={f} className="entg-formato">
                        <input type="radio" name="formato" value={f} checked={formato === f} onChange={() => setFormato(f)} />
                        <span className="entg-formato-cuerpo">{NOMBRE_FORMATO[f]}</span>
                      </label>
                    ))}
                  </div>
                </div>

                <div className="entg-campo">
                  <label htmlFor="ent-destinatario">Para quién es (se imprime «Para: …»)</label>
                  <input
                    id="ent-destinatario"
                    list="ent-destinatarios"
                    value={destinatario}
                    onChange={(ev) => setDestinatario(ev.target.value)}
                    required
                    maxLength={200}
                    autoComplete="off"
                    aria-describedby="ent-destinatario-aviso"
                  />
                  <datalist id="ent-destinatarios">
                    {destinatarios.map((d) => (
                      <option key={d} value={d} />
                    ))}
                  </datalist>
                  <p id="ent-destinatario-aviso" className="terr-nota">
                    Escribe el cargo o el área, no datos personales (R2).
                  </p>
                </div>
              </Paso>

              {error && (
                <p className="aviso aviso-critico entg-error" role="alert">
                  <span aria-hidden="true">✕</span> {error}
                </p>
              )}
              <div className="entg-acciones">
                <button type="submit" className="entg-boton entg-boton-principal" disabled={ocupado}>
                  Exportar
                </button>
                <button type="button" className="entg-boton entg-boton-secundario" disabled={ocupado} onClick={() => void previa()}>
                  Ver vista previa
                </button>
              </div>
            </form>

            <section className="entg-vista" aria-label="Vista previa">
              <h2 className="entg-vista-cabecera">Vista previa</h2>
              <div className="entg-vista-cuerpo">
                {vista ? (
                  <Impresion datos={vista} incrustada />
                ) : (
                  <div className="entg-vacia">
                    <div className="entg-hoja" aria-hidden="true">
                      <span className="entg-hoja-titulo" />
                      <span className="entg-hoja-linea" />
                      <span className="entg-hoja-bloque" />
                      <span className="entg-hoja-linea" />
                      <span className="entg-hoja-linea entg-hoja-corta" />
                      <span className="entg-hoja-bloque" />
                    </div>
                    <p>Pulsa “Ver vista previa”: se dibuja igual que el archivo.</p>
                  </div>
                )}
              </div>
            </section>
          </div>
          <Registro filas={registro} error={lecturaRegistro?.estado === "error" && registro === null} />
        </>
      )}
      <p className="pantalla-nota">
        Cada archivo lleva la campaña, la fecha, las fuentes, el destinatario y la marca «uso interno», y queda en el registro
        con su huella (RT-08).
      </p>
    </section>
  )
}

/**
 * Captura del discurso (UI-11 en la SPA; E10, sesión 2; diseño aceptado el 9 nov 2026; rediseño C-50). Primero los
 * lotes por leer, como tarjetas con su avance, y «Armar lotes con lo nuevo»; al abrir un lote, el texto numerado del documento a la izquierda y
 * el formulario a la derecha (en el teléfono, el texto ocupa la pantalla y el formulario sale en una hoja
 * inferior). La captura es humana (R7): el operador elige de listas cerradas; VETA valida la cita y propone lo
 * que está fuera de catálogo (RF-G-05).
 */
import { type ChangeEvent, useCallback, useEffect, useMemo, useRef, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { plural } from "../discurso/Piezas"
import { acciones, type DocumentoLote, ESTADO_DOCUMENTO, ESTADO_LOTE, type LoteResumen, TIPO_LOTE, useLote, useLotes, useOpciones } from "./datos"
import { DocumentoCaptura } from "./Documento"
import { resumenSubida, type ResultadoSubida, rutaExportar, subirExtraccion } from "./extraccion"
import { FranjaRecoleccion } from "./Recoleccion"
import "./captura.css"

type Api = ReturnType<typeof crearCliente>

/** Lotes que aún se leen: los demás se consideran terminados. */
const EN_CURSO = new Set(["pendiente", "en_captura"])

function porcentajeLeido(leidos: number, total: number): number {
  return total > 0 ? Math.round((leidos / total) * 100) : 0
}

function Avance({ leidos, total, grande = false }: { leidos: number; total: number; grande?: boolean }) {
  const pct = porcentajeLeido(leidos, total)
  return (
    <span className="cap-avance" data-grande={grande ? "si" : "no"}>
      <span className="cap-avance-texto">
        <span>
          {leidos} de {plural(total, "documento leído", "documentos leídos")}
        </span>
        <span className="cap-avance-pct">{pct} %</span>
      </span>
      <span className="cap-barra" role="progressbar" aria-label="Documentos leídos" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
        <span style={{ inlineSize: `${pct}%` }} />
      </span>
    </span>
  )
}

function Flecha({ atras = false }: { atras?: boolean }) {
  return (
    <svg
      className="cap-flecha"
      aria-hidden="true"
      focusable="false"
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={atras ? "M19 12H5M11 6l-6 6 6 6" : "M5 12h14M13 6l6 6-6 6"} />
    </svg>
  )
}

function loteDeLaUrl(): string | null {
  return new URLSearchParams(window.location.search).get("lote")
}

export function Captura({ api, navegar }: { api: Api; navegar: (ruta: string) => void }) {
  const [loteId, setLoteId] = useState<string | null>(loteDeLaUrl)
  useEffect(() => {
    const alVolver = () => setLoteId(loteDeLaUrl())
    window.addEventListener("popstate", alVolver)
    return () => window.removeEventListener("popstate", alVolver)
  }, [])
  const abrir = (id: string | null) => {
    setLoteId(id)
    navegar(id ? `/captura?lote=${encodeURIComponent(id)}` : "/captura")
  }
  return (
    <section className="cap" aria-label="Captura del discurso">
      {loteId ? <VistaLote key={loteId} api={api} loteId={loteId} volver={() => abrir(null)} /> : <ListaLotes api={api} abrir={abrir} />}
    </section>
  )
}

function ListaLotes({ api, abrir }: { api: Api; abrir: (id: string) => void }) {
  const [version, setVersion] = useState(0)
  const [armando, setArmando] = useState(false)
  const [mensaje, setMensaje] = useState<{ texto: string; avisos: string[]; error: boolean } | null>(null)
  const lectura = useLotes(api, version)
  const [nuevos, setNuevos] = useState<ReadonlySet<string>>(new Set())
  // C-36: al terminar una búsqueda se vuelven a leer los lotes y se marcan los nuevos.
  const alTerminar = useCallback((lotes: string[]) => {
    setNuevos(new Set(lotes))
    setVersion((v) => v + 1)
  }, [])

  const armar = async () => {
    setArmando(true)
    const r = await acciones(api).armar()
    setArmando(false)
    if (!r.ok) {
      setMensaje({ texto: r.mensaje, avisos: r.errores, error: true })
      return
    }
    const n = r.datos.lotes.length
    setMensaje({
      texto: n === 0 ? "No hay notas nuevas para armar un lote." : `Se ${n === 1 ? "armó" : "armaron"} ${plural(n, "lote", "lotes")}: ${r.datos.lotes.join(", ")}.`,
      avisos: r.datos.avisos,
      error: false,
    })
    setVersion((v) => v + 1)
  }

  return (
    <>
      <div className="cap-armar">
        <h2 className="cap-titulo">Lotes por leer</h2>
        <button type="button" className="dis-boton" onClick={armar} disabled={armando}>
          {armando ? "Armando…" : "Armar lotes con lo nuevo"}
        </button>
      </div>
      <p className="cap-ayuda">Cada lote junta las notas nuevas para que las leas y captures lo que dicen.</p>
      <details className="cap-como">
        <summary>¿Cómo funciona?</summary>
        <p className="cap-ayuda">
          Cada lote junta notas completas (unas 9,000 palabras) que todavía no se han leído. La captura es humana: tú eliges de
          listas cerradas y VETA valida la cita contra su párrafo.
        </p>
      </details>
      <FranjaRecoleccion api={api} alTerminar={alTerminar} />
      {mensaje && (
        <div className={`aviso ${mensaje.error ? "aviso-critico" : "aviso-ambar"} cap-aviso`} role="status">
          <div>
            <p>{mensaje.texto}</p>
            {mensaje.avisos.length > 0 && (
              <ul>
                {mensaje.avisos.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
      {lectura.estado === "cargando" && (
        <p className="texto-2" role="status">
          Leyendo los lotes…
        </p>
      )}
      {lectura.estado === "error" && <p className="aviso aviso-critico cap-aviso">No se pudieron leer los lotes.</p>}
      {lectura.estado === "listo" && lectura.datos.length === 0 && <p className="texto-2">Todavía no hay lotes de captura.</p>}
      {lectura.estado === "listo" && lectura.datos.length > 0 && <GruposDeLotes lotes={lectura.datos} abrir={abrir} nuevos={nuevos} />}
    </>
  )
}

function GruposDeLotes({ lotes, abrir, nuevos }: { lotes: LoteResumen[]; abrir: (id: string) => void; nuevos: ReadonlySet<string> }) {
  const enCurso = lotes.filter((l) => EN_CURSO.has(l.estado))
  const terminados = lotes.filter((l) => !EN_CURSO.has(l.estado))
  const terminadosLista = (
    <ListaTarjetas lotes={terminados} abrir={abrir} nuevos={nuevos} etiqueta={enCurso.length > 0 ? "Lotes terminados" : "Lotes de captura"} />
  )
  return (
    <>
      {enCurso.length > 0 && (
        <section className="cap-grupo" aria-labelledby="cap-en-curso">
          <h3 id="cap-en-curso">En curso</h3>
          <ListaTarjetas lotes={enCurso} abrir={abrir} nuevos={nuevos} etiqueta="Lotes de captura" />
        </section>
      )}
      {terminados.length > 0 &&
        (enCurso.length > 0 ? (
          <details className="cap-grupo cap-terminados">
            <summary>Terminados ({terminados.length})</summary>
            {terminadosLista}
          </details>
        ) : (
          <section className="cap-grupo" aria-labelledby="cap-terminados">
            <h3 id="cap-terminados">Terminados</h3>
            {terminadosLista}
          </section>
        ))}
    </>
  )
}

function Mini({ n, singular, plurales }: { n: number; singular: string; plurales: string }) {
  return (
    <span className="cap-mini">
      <span className="cap-mini-num">{new Intl.NumberFormat("es-MX").format(n)}</span>
      <span className="cap-mini-rotulo">{n === 1 ? singular : plurales}</span>
    </span>
  )
}

function ListaTarjetas({
  lotes,
  abrir,
  nuevos,
  etiqueta,
}: {
  lotes: LoteResumen[]
  abrir: (id: string) => void
  nuevos: ReadonlySet<string>
  etiqueta: string
}) {
  return (
    <ul className="cap-lotes" aria-label={etiqueta}>
      {lotes.map((l) => (
        <li key={l.lote_id}>
          <button type="button" className="cap-lote" onClick={() => abrir(l.lote_id)}>
            <span className="cap-lote-id">{l.lote_id}</span>
            <span className="cap-chips">
              <span className="dis-insignia">{TIPO_LOTE[l.tipo] ?? l.tipo}</span>
              <span className="dis-insignia cap-estado" data-estado={l.estado}>
                {ESTADO_LOTE[l.estado] ?? l.estado}
              </span>
              {nuevos.has(l.lote_id) && <span className="dis-insignia cap-lote-nuevo">Nuevo</span>}
            </span>
            <Avance leidos={l.documentos - l.pendientes} total={l.documentos} />
            <span className="cap-minis">
              <Mini n={l.afirmaciones} singular="afirmación" plurales="afirmaciones" />
              <Mini n={l.senales} singular="señal" plurales="señales" />
              <Mini n={l.palabras} singular="palabra" plurales="palabras" />
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

/**
 * C-61: extracción por archivo. «Exportar lote» baja el ZIP para extraer (texto, instrucciones y plantilla) y
 * «Subir extracción» importa la carpeta «paquete» llena; si la carga queda completa, el lote se termina solo.
 */
function ExtraccionPorArchivo({ loteId, alSubir }: { loteId: string; alSubir: () => void }) {
  const entrada = useRef<HTMLInputElement>(null)
  const [subiendo, setSubiendo] = useState(false)
  const [resultado, setResultado] = useState<ResultadoSubida | null>(null)

  const elegir = async (e: ChangeEvent<HTMLInputElement>) => {
    const archivo = e.target.files?.[0]
    e.target.value = ""
    if (!archivo) return
    setSubiendo(true)
    const r = await subirExtraccion(loteId, archivo)
    setSubiendo(false)
    setResultado(r)
    if (r.ok) alSubir()
  }

  return (
    <section className="cap-extraccion" aria-label="Extracción por archivo">
      <a className="dis-boton dis-boton-suave" href={rutaExportar(loteId)} download>
        Exportar lote
      </a>
      <button type="button" className="dis-boton dis-boton-suave" onClick={() => entrada.current?.click()} disabled={subiendo}>
        {subiendo ? "Subiendo…" : "Subir extracción"}
      </button>
      <input ref={entrada} type="file" accept=".zip,application/zip" hidden onChange={(e) => void elegir(e)} />
      <p className="cap-ayuda">
        Exporta el lote, extrae con las instrucciones del ZIP y sube la carpeta «paquete» comprimida. Si la carga queda completa, el
        lote se termina solo.
      </p>
      {resultado &&
        (resultado.ok ? (
          <div className="aviso cap-aviso" role="status">
            <p>{resumenSubida(resultado.datos)}</p>
            {resultado.datos.avisos.map((a) => (
              <p key={a}>{a}</p>
            ))}
          </div>
        ) : (
          <div className="aviso aviso-critico cap-aviso" role="alert">
            <p>{resultado.mensaje}</p>
            {resultado.errores.length > 0 && (
              <ul>
                {resultado.errores.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            )}
          </div>
        ))}
    </section>
  )
}

function VistaLote({ api, loteId, volver }: { api: Api; loteId: string; volver: () => void }) {
  const [version, setVersion] = useState(0)
  const lectura = useLote(api, loteId, version)
  const opciones = useOpciones(api)
  const [actualizados, setActualizados] = useState<Record<string, DocumentoLote>>({})
  const [indice, setIndice] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [terminando, setTerminando] = useState(false)

  const documentos = useMemo(
    () => (lectura.estado === "listo" ? lectura.datos.documentos.map((d) => actualizados[d.doc_id] ?? d) : []),
    [lectura, actualizados],
  )

  if (lectura.estado === "cargando" || opciones.estado === "cargando") {
    return (
      <p className="texto-2" role="status">
        Abriendo el lote…
      </p>
    )
  }
  if (lectura.estado === "error" || opciones.estado === "error") {
    return (
      <>
        <button type="button" className="hal-enlace" onClick={volver}>
          <Flecha atras /> Lotes
        </button>
        <p className="aviso aviso-critico cap-aviso">No se pudo abrir el lote {loteId}.</p>
      </>
    )
  }
  const lote = lectura.datos.lote
  const abierto = lote.estado === "pendiente" || lote.estado === "en_captura"
  const conTexto = documentos.filter((d) => !d.solo_titular)
  const pendientes = conTexto.filter((d) => d.estado === "pendiente").length
  const actual = documentos[Math.min(indice, documentos.length - 1)]

  const terminar = async () => {
    setTerminando(true)
    const r = await acciones(api).terminar(loteId)
    setTerminando(false)
    if (!r.ok) {
      setError(r.mensaje)
      return
    }
    setError(null)
    setActualizados({})
    setVersion((v) => v + 1)
  }

  return (
    <>
      <button type="button" className="hal-enlace" onClick={volver}>
        <Flecha atras /> Lotes
      </button>
      <div className="cap-encabezado">
        <div>
          <p className="cap-chips">
            <span className="dis-insignia">{TIPO_LOTE[lote.tipo] ?? lote.tipo}</span>
            <span className="dis-insignia cap-estado" data-estado={lote.estado}>
              {ESTADO_LOTE[lote.estado] ?? lote.estado}
            </span>
          </p>
          <h2 className="cap-lote-clave">{lote.lote_id}</h2>
          <Avance leidos={conTexto.length - pendientes} total={conTexto.length} grande />
        </div>
        {abierto && (
          <div className="cap-terminar">
            <button type="button" className="dis-boton" onClick={terminar} disabled={pendientes > 0 || terminando}>
              Terminar lote
            </button>
            <p className="cap-ayuda">
              {pendientes > 0
                ? `Faltan ${plural(pendientes, "documento", "documentos")} por capturar o marcar como leídos sin afirmaciones.`
                : "Al terminar, las reglas de hallazgos del discurso corren en tus campañas activas."}
            </p>
          </div>
        )}
      </div>
      <ExtraccionPorArchivo
        loteId={loteId}
        alSubir={() => {
          setActualizados({})
          setVersion((v) => v + 1)
        }}
      />
      {error && (
        <p className="aviso aviso-critico cap-aviso" role="alert">
          {error}
        </p>
      )}

      {documentos.length > 0 && actual && (
        <>
          <nav className="cap-navegacion" aria-label="Documentos del lote">
            <button type="button" className="dis-boton dis-boton-suave" disabled={indice === 0} onClick={() => setIndice(indice - 1)}>
              <Flecha atras /> Anterior
            </button>
            <label className="cap-selector">
              <span className="sr-only">Documento</span>
              <select value={actual.doc_id} onChange={(e) => setIndice(documentos.findIndex((d) => d.doc_id === e.target.value))}>
                {documentos.map((d, i) => (
                  <option key={d.doc_id} value={d.doc_id}>
                    {i + 1} de {documentos.length}, {ESTADO_DOCUMENTO[d.estado] ?? d.estado}
                    {d.solo_titular ? ", solo titular" : ""}, {d.titulo}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="dis-boton dis-boton-suave"
              disabled={indice >= documentos.length - 1}
              onClick={() => setIndice(indice + 1)}
            >
              Siguiente <Flecha />
            </button>
          </nav>
          <DocumentoCaptura
            key={actual.doc_id}
            api={api}
            loteId={loteId}
            documento={actual}
            opciones={opciones.datos}
            abierto={abierto}
            actualizar={(d) => setActualizados((previos) => ({ ...previos, [d.doc_id]: d }))}
            siguiente={indice < documentos.length - 1 ? () => setIndice(indice + 1) : null}
          />
        </>
      )}
    </>
  )
}

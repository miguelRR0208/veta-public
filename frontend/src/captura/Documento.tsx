/**
 * Un documento del lote: su texto numerado y el formulario de captura (E10, sesión 2).
 *
 * - Al seleccionar texto dentro de un párrafo se llenan la cita y su localizador; también se elige de una lista.
 * - La coincidencia de una cita directa se ve mientras se escribe; por debajo del umbral se guarda por verificar.
 * - Tema, blancos y actores mencionados aceptan «Proponer otro»: la afirmación se guarda «por clasificar».
 * - Los nombres que marcó el detector se resuelven antes de capturar (ADR-033).
 * - La señal ciudadana va aparte de la afirmación: tipo, tema, asunto, municipios y quién la formula, nunca nombres (R5).
 * - La percepción (C-62) también va aparte: qué se dice de un actor o un gobierno, con su tono, quién lo dice por
 *   categoría y la frase del fragmento en que se basa (se compara con él, como la cita de una afirmación).
 */
import { Tabs } from "radix-ui"
import { type FormEvent, type ReactNode, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { formatearFecha, MedioPropio, plural } from "../discurso/Piezas"
import { rotuloFormulaSenal, rotuloTipoAfirmacion, rotuloTipoDocumento, rotuloTipoSenal, rotuloVerificacion } from "../discurso/rotulos"
import { asuntosDelTema, LARGO_ASUNTO } from "./asuntos"
import { coberturaDeCita, porcentaje } from "./coincidencia"
import { acciones, type DocumentoLote, type Marca, type Opcion, type Opciones, type Resultado } from "./datos"

type Api = ReturnType<typeof crearCliente>
type Cifra = { indicador: string; valor: string; valor_maximo: string | null; unidad: string; periodo: string }
const OTRO = "__otro"
const DOCUMENTO_COMPLETO = ""
const ESTATAL = ""

interface Props {
  api: Api
  loteId: string
  documento: DocumentoLote
  opciones: Opciones
  abierto: boolean
  actualizar: (d: DocumentoLote) => void
  siguiente: (() => void) | null
}

/** Errores del servidor: el mensaje y, debajo, cada campo (todos juntos). */
function Errores({ r }: { r: Resultado<unknown> | null }) {
  if (!r || r.ok) return null
  return (
    <div className="aviso aviso-critico cap-aviso" role="alert">
      <div>
        <p>{r.mensaje}</p>
        {r.errores.length > 0 && (
          <ul>
            {r.errores.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

/** Texto corto con las sugerencias de los asuntos ya usados (`<datalist>`). */
function CampoAsunto({
  id,
  valor,
  cambiar,
  sugerencias,
}: {
  id: string
  valor: string
  cambiar: (v: string) => void
  sugerencias: string[]
}) {
  return (
    <label>
      Asunto
      <input
        type="text"
        required
        maxLength={LARGO_ASUNTO}
        list={id}
        value={valor}
        onChange={(e) => cambiar(e.target.value)}
        autoComplete="off"
      />
      <datalist id={id}>
        {sugerencias.map((a) => (
          <option key={a} value={a} />
        ))}
      </datalist>
      <span className="cap-ayuda">De qué se queja la gente o qué se dice, en pocas palabras y sin nombres de particulares.</span>
    </label>
  )
}

/** Varios valores de una lista cerrada; si se permite, también «Proponer otro» (RF-G-05). */
function Varios({
  etiqueta,
  opciones,
  valores,
  cambiar,
  proponer = false,
}: {
  etiqueta: string
  opciones: Opcion[]
  valores: string[]
  cambiar: (v: string[]) => void
  proponer?: boolean
}) {
  const [nuevo, setNuevo] = useState("")
  const nombre = (v: string) => opciones.find((o) => o.clave === v)?.nombre
  const id = `cap-${etiqueta.toLowerCase().replaceAll(" ", "-")}`
  return (
    <fieldset className="cap-varios">
      <legend>{etiqueta}</legend>
      {valores.length > 0 && (
        <ul className="cap-fichas">
          {valores.map((v) => (
            <li key={v} className={nombre(v) ? "cap-ficha" : "cap-ficha cap-ficha-propuesta"}>
              {nombre(v) ?? `${v} (propuesto)`}
              <button type="button" aria-label={`Quitar ${nombre(v) ?? v}`} onClick={() => cambiar(valores.filter((x) => x !== v))}>
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <label htmlFor={id} className="sr-only">
        Agregar a {etiqueta}
      </label>
      <select
        id={id}
        value=""
        onChange={(e) => e.target.value && cambiar([...valores, e.target.value])}
      >
        <option value="">Agregar…</option>
        {opciones
          .filter((o) => !valores.includes(o.clave))
          .map((o) => (
            <option key={o.clave} value={o.clave}>
              {o.nombre}
            </option>
          ))}
      </select>
      {proponer && (
        <div className="cap-proponer">
          <label>
            <span className="sr-only">Proponer otro valor para {etiqueta}</span>
            <input value={nuevo} placeholder="Proponer otro…" onChange={(e) => setNuevo(e.target.value)} maxLength={120} />
          </label>
          <button
            type="button"
            className="dis-boton dis-boton-suave"
            disabled={!nuevo.trim()}
            onClick={() => {
              if (!valores.includes(nuevo.trim())) cambiar([...valores, nuevo.trim()])
              setNuevo("")
            }}
          >
            Proponer
          </button>
        </div>
      )}
    </fieldset>
  )
}

/** El texto de un fragmento con los tramos marcados por el detector resaltados (con texto, no solo color). */
function TextoConMarcas({ texto, marcas }: { texto: string; marcas: Marca[] }) {
  if (marcas.length === 0) return <>{texto}</>
  const partes: ReactNode[] = []
  let desde = 0
  for (const m of [...marcas].sort((a, b) => a.inicio - b.inicio)) {
    partes.push(texto.slice(desde, m.inicio))
    partes.push(
      <mark key={m.inicio} className="cap-nombre" title="Posible nombre de una persona del público: resuélvelo arriba">
        {texto.slice(m.inicio, m.fin)}
        <span className="sr-only"> (nombre marcado)</span>
      </mark>,
    )
    desde = m.fin
  }
  partes.push(texto.slice(desde))
  return <>{partes}</>
}

export function DocumentoCaptura({ api, loteId, documento: d, opciones, abierto, actualizar, siguiente }: Props) {
  const acc = acciones(api)
  const [pestana, setPestana] = useState<"afirmacion" | "senal" | "percepcion">("afirmacion")
  const [hoja, setHoja] = useState(false)
  const [resultado, setResultado] = useState<Resultado<unknown> | null>(null)
  const [avisos, setAvisos] = useState<string[]>([])
  const [ocupado, setOcupado] = useState(false)

  // --- afirmación
  const [actor, setActor] = useState("")
  const [localizador, setLocalizador] = useState("")
  const [forma, setForma] = useState("cita_directa")
  const [texto, setTexto] = useState("")
  const [tema, setTema] = useState("")
  const [temaNuevo, setTemaNuevo] = useState("")
  const [subtema, setSubtema] = useState("")
  const [tipo, setTipo] = useState("")
  const [concrecion, setConcrecion] = useState("")
  const [confianza, setConfianza] = useState("")
  const [municipios, setMunicipios] = useState<string[]>([])
  const [mencionados, setMencionados] = useState<string[]>([])
  const [blancos, setBlancos] = useState<string[]>([])
  const [sectores, setSectores] = useState<string[]>([])
  const [datosCitados, setDatosCitados] = useState("")
  const [notas, setNotas] = useState("")
  const [cifras, setCifras] = useState<Cifra[]>([])
  const [cifra, setCifra] = useState<Cifra>({ indicador: "", valor: "", valor_maximo: null, unidad: "", periodo: "" })
  // --- señal
  const [tipoSenal, setTipoSenal] = useState("")
  const [temaSenal, setTemaSenal] = useState("")
  const [municipiosSenal, setMunicipiosSenal] = useState<string[]>([])
  const [formulada, setFormulada] = useState("no_se_sabe")
  const [locSenal, setLocSenal] = useState(DOCUMENTO_COMPLETO)
  const [asuntoSenal, setAsuntoSenal] = useState("")
  // --- percepción
  const [locPerc, setLocPerc] = useState("")
  const [municipioPerc, setMunicipioPerc] = useState(ESTATAL)
  const [sobre, setSobre] = useState("")
  const [tono, setTono] = useState("")
  const [quien, setQuien] = useState("")
  const [temaPerc, setTemaPerc] = useState("")
  const [asuntoPerc, setAsuntoPerc] = useState("")
  const [citaPerc, setCitaPerc] = useState("")

  const esVideo = d.tipo === "video"
  const bloqueado = d.marcas.length > 0
  const fragmento = d.fragmentos.find((f) => f.localizador === localizador)
  const coincidencia = forma === "cita_directa" && fragmento && texto.trim() ? coberturaDeCita(texto, fragmento.texto) : null
  const fragmentoPerc = d.fragmentos.find((f) => f.localizador === locPerc)
  const coincidenciaPerc = fragmentoPerc && citaPerc.trim() ? coberturaDeCita(citaPerc, fragmentoPerc.texto) : null
  const asuntos = opciones.asuntos ?? []
  const tonos = opciones.tonos_percepcion ?? []
  const quienes = opciones.quien_percepcion ?? []
  const municipiosOpc: Opcion[] = opciones.municipios.map((m) => ({ clave: m.cvegeo, nombre: m.nombre, grupo: null }))
  const nombreMunicipio = (c: string) => opciones.municipios.find((m) => m.cvegeo === c)?.nombre ?? c
  const nombreActor = (c: string) => opciones.actores.find((a) => a.clave === c)?.nombre ?? c
  const nombreSobre = (c: string) => nombreActor(c) !== c ? nombreActor(c) : (opciones.blancos.find((b) => b.clave === c)?.nombre ?? c)
  const rotulo = (lista: Opcion[], c: string) => lista.find((o) => o.clave === c)?.nombre ?? c
  const nombreTema = (c: string) => opciones.temas.find((t) => t.clave === c)?.nombre ?? (c === "por_clasificar" ? "Por clasificar" : c)

  const elegir = (loc: string) => {
    setLocalizador(loc)
    setLocSenal(loc)
    setLocPerc(loc)
    setHoja(true)
  }
  const tomarSeleccion = (loc: string) => {
    const seleccion = window.getSelection()?.toString().trim() ?? ""
    if (!seleccion || !abierto) return
    elegir(loc)
    setPestana("afirmacion")
    setForma("cita_directa")
    setTexto(seleccion)
  }

  const correr = async <T,>(hacer: () => Promise<Resultado<T>>, alTerminar: (datos: T) => void) => {
    setOcupado(true)
    const r = await hacer()
    setOcupado(false)
    setResultado(r)
    if (r.ok) alTerminar(r.datos)
  }

  const guardarAfirmacion = (e: FormEvent) => {
    e.preventDefault()
    void correr(
      () =>
        acc.guardarAfirmacion(loteId, d.doc_id, {
          actor,
          localizador,
          forma,
          texto,
          tema: tema === OTRO ? temaNuevo : tema,
          subtema,
          tipo,
          concrecion,
          hablante_confianza: esVideo ? confianza || null : null,
          municipios,
          actores_mencionados: mencionados,
          blancos,
          sectores,
          datos_citados: datosCitados,
          notas,
          cifras,
        }),
      (datos) => {
        actualizar(datos.documento)
        setAvisos([`Guardada ${datos.afirmacion.afirmacion_id}.`, ...datos.afirmacion.avisos])
        setTexto("")
        setSubtema("")
        setDatosCitados("")
        setNotas("")
        setCifras([])
      },
    )
  }

  const guardarSenal = (e: FormEvent) => {
    e.preventDefault()
    void correr(
      () =>
        acc.guardarSenal(loteId, d.doc_id, {
          tipo: tipoSenal,
          tema: temaSenal,
          municipios: municipiosSenal,
          formulada_por: formulada,
          localizador: locSenal === DOCUMENTO_COMPLETO ? null : locSenal,
          asunto: asuntoSenal,
        }),
      (datos) => {
        actualizar(datos)
        setAvisos([`Señal guardada en ${plural(municipiosSenal.length, "municipio", "municipios")}.`])
        setAsuntoSenal("")
      },
    )
  }

  const guardarPercepcion = (e: FormEvent) => {
    e.preventDefault()
    void correr(
      () =>
        acc.guardarPercepcion(loteId, d.doc_id, {
          localizador: locPerc,
          municipio: municipioPerc === ESTATAL ? null : municipioPerc,
          sobre,
          tono,
          quien,
          tema: temaPerc,
          asunto: asuntoPerc,
          cita: citaPerc,
        }),
      (datos) => {
        actualizar(datos.documento)
        setAvisos(["Percepción guardada.", ...datos.avisos])
        setCitaPerc("")
        setAsuntoPerc("")
      },
    )
  }

  const percepciones = d.percepciones ?? []
  const capturas = d.afirmaciones.length + d.senales.length + percepciones.length
  const porLocalizador = (loc: string) =>
    d.afirmaciones.filter((a) => a.localizador === loc).length +
    d.senales.filter((s) => s.localizador === loc).length +
    percepciones.filter((p) => p.localizador === loc).length

  return (
    <div className="cap-cuerpo" data-hoja={hoja ? "si" : "no"}>
      <article className="cap-texto" aria-label="Texto del documento">
        <header>
          <p className="cap-chips">
            <span className="dis-insignia">{rotuloTipoDocumento(d.tipo)}</span>
            <span className="dis-insignia">{plural(d.palabras, "palabra", "palabras")}</span>
          </p>
          <h2>{d.titulo}</h2>
          <p className="dis-fuente">
            {d.medio} {d.medio_propio && <MedioPropio />}. Fecha de publicación: {formatearFecha(d.fecha)}
            {d.fecha_dudosa && " (fecha dudosa)"}
            {d.url && (
              <>
                {". "}
                <a href={d.url} target="_blank" rel="noreferrer noopener">
                  Abrir el original
                </a>
              </>
            )}
          </p>
          <p className="dis-insignia">{d.solo_titular ? "Solo titular (sin texto)" : `Estado: ${d.estado === "pendiente" ? "Pendiente" : d.estado === "capturado" ? "Capturado" : "Leído sin afirmaciones"}`}</p>
        </header>

        {bloqueado && (
          <section className="aviso aviso-ambar cap-marcas" aria-label="Nombres marcados por el detector">
            <div>
              <p>
                <strong>El detector marcó {plural(d.marcas.length, "posible nombre", "posibles nombres")}.</strong> Decide cada uno antes de
                capturar: si es una persona del público, se reemplaza por «[persona del público]».
              </p>
              <ul>
                {d.marcas.map((m) => {
                  const f = d.fragmentos.find((x) => x.localizador === m.localizador)
                  const nombre = f ? f.texto.slice(m.inicio, m.fin) : ""
                  return (
                    <li key={`${m.localizador}-${m.inicio}`}>
                      <span className="vis-loc">{m.localizador}</span> «{nombre}»
                      {abierto && (
                        <span className="cap-decisiones">
                          {(
                            [
                              ["persona", "Persona del público"],
                              ["publico", "Actor público"],
                              ["no_nombre", "No es nombre"],
                            ] as const
                          ).map(([decision, rotulo]) => (
                            <button
                              key={decision}
                              type="button"
                              className="dis-boton dis-boton-suave"
                              disabled={ocupado}
                              onClick={() => void correr(() => acc.resolverMarca(loteId, d.doc_id, m, decision), actualizar)}
                            >
                              {rotulo}
                            </button>
                          ))}
                        </span>
                      )}
                    </li>
                  )
                })}
              </ul>
            </div>
          </section>
        )}

        <ol className="cap-fragmentos">
          {d.fragmentos.map((f) => {
            const n = porLocalizador(f.localizador)
            return (
              <li key={f.localizador} className="cap-fragmento" data-activo={f.localizador === localizador ? "si" : "no"}>
                <button type="button" className="cap-loc" onClick={() => elegir(f.localizador)} aria-label={`Capturar en ${f.localizador}`}>
                  {f.localizador}
                </button>
                <p onMouseUp={() => tomarSeleccion(f.localizador)} onTouchEnd={() => tomarSeleccion(f.localizador)}>
                  <TextoConMarcas texto={f.texto} marcas={d.marcas.filter((m) => m.localizador === f.localizador)} />
                  {f.dudoso && <span className="dis-insignia"> ⟨?⟩ dudoso</span>}
                </p>
                {n > 0 && <span className="cap-cuenta">{plural(n, "captura", "capturas")}</span>}
              </li>
            )
          })}
        </ol>
      </article>

      <button type="button" className="dis-boton cap-abrir-hoja" onClick={() => setHoja(!hoja)} aria-expanded={hoja}>
        {hoja ? "Cerrar formulario" : "Capturar"}
      </button>

      <aside className="cap-formulario" aria-label="Formulario de captura">
        {!abierto && <p className="texto-2">El lote ya se terminó: solo se puede consultar.</p>}
        {abierto && bloqueado && <p className="aviso aviso-ambar cap-aviso">Resuelve primero los nombres marcados.</p>}
        {abierto && !bloqueado && !d.solo_titular && (
          <Tabs.Root value={pestana} onValueChange={(v) => setPestana(v as "afirmacion" | "senal" | "percepcion")}>
            <Tabs.List className="terr-pestanas" aria-label="Qué capturar">
              <Tabs.Trigger value="afirmacion">Afirmación</Tabs.Trigger>
              <Tabs.Trigger value="senal">Señal ciudadana</Tabs.Trigger>
              <Tabs.Trigger value="percepcion">Percepción</Tabs.Trigger>
            </Tabs.List>

            <Tabs.Content value="afirmacion">
              <form className="hal-formulario" onSubmit={guardarAfirmacion}>
                <label>
                  Actor que lo dice
                  <select required value={actor} onChange={(e) => setActor(e.target.value)}>
                    <option value="">Elige…</option>
                    {opciones.actores.map((a) => (
                      <option key={a.clave} value={a.clave}>
                        {a.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Fragmento
                  <select required value={localizador} onChange={(e) => setLocalizador(e.target.value)}>
                    <option value="">Elige…</option>
                    {d.fragmentos.map((f) => (
                      <option key={f.localizador} value={f.localizador}>
                        {f.localizador} · {f.texto.slice(0, 60)}
                      </option>
                    ))}
                  </select>
                </label>
                <fieldset className="cap-varios">
                  <legend>Forma</legend>
                  {opciones.formas.map((o) => (
                    <label key={o.clave} className="cap-opcion">
                      <input type="radio" name="forma" value={o.clave} checked={forma === o.clave} onChange={() => setForma(o.clave)} />
                      {o.nombre}
                    </label>
                  ))}
                </fieldset>
                <label>
                  {forma === "cita_directa" ? "Cita (textual; puedes recortar con «…»)" : "Paráfrasis (resumen fiel en tercera persona)"}
                  <textarea required rows={3} value={texto} onChange={(e) => setTexto(e.target.value)} maxLength={4000} />
                </label>
                {coincidencia !== null && (
                  <p className={coincidencia >= opciones.umbral_cita ? "cap-coincide" : "aviso aviso-ambar cap-aviso"} role="status">
                    {coincidencia >= opciones.umbral_cita
                      ? `✓ Coincide ${porcentaje(coincidencia)} % con ${localizador}.`
                      : `● Coincide ${porcentaje(coincidencia)} % con ${localizador}: se guardará por verificar.`}
                  </p>
                )}
                <label>
                  Tema
                  <select required value={tema} onChange={(e) => setTema(e.target.value)}>
                    <option value="">Elige…</option>
                    {opciones.temas.map((t) => (
                      <option key={t.clave} value={t.clave}>
                        {t.nombre}
                      </option>
                    ))}
                    <option value={OTRO}>Otro (proponer un tema nuevo)…</option>
                  </select>
                </label>
                {tema === OTRO && (
                  <label>
                    Tema nuevo (queda por clasificar)
                    <input required value={temaNuevo} onChange={(e) => setTemaNuevo(e.target.value)} maxLength={120} />
                  </label>
                )}
                <label>
                  Subtema (opcional)
                  <input value={subtema} onChange={(e) => setSubtema(e.target.value)} maxLength={200} />
                </label>
                <label>
                  Tipo
                  <select required value={tipo} onChange={(e) => setTipo(e.target.value)}>
                    <option value="">Elige…</option>
                    {opciones.tipos.map((o) => (
                      <option key={o.clave} value={o.clave}>
                        {o.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Concreción
                  <select required value={concrecion} onChange={(e) => setConcrecion(e.target.value)}>
                    <option value="">Elige…</option>
                    {opciones.concreciones.map((o) => (
                      <option key={o.clave} value={o.clave}>
                        {o.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                {esVideo && (
                  <label>
                    ¿Es seguro que habla el actor?
                    <select required value={confianza} onChange={(e) => setConfianza(e.target.value)}>
                      <option value="">Elige…</option>
                      {opciones.confianzas
                        .filter((o) => o.clave !== "na")
                        .map((o) => (
                          <option key={o.clave} value={o.clave}>
                            {o.nombre}
                          </option>
                        ))}
                    </select>
                  </label>
                )}
                <Varios etiqueta="Municipios" opciones={municipiosOpc} valores={municipios} cambiar={setMunicipios} />
                <Varios
                  etiqueta="Actores mencionados"
                  opciones={opciones.actores}
                  valores={mencionados}
                  cambiar={setMencionados}
                  proponer
                />
                <Varios
                  etiqueta={tipo === "ataque" || tipo === "defensa" ? "A quién va dirigido (obligatorio)" : "A quién va dirigido"}
                  opciones={opciones.blancos}
                  valores={blancos}
                  cambiar={setBlancos}
                  proponer
                />
                <Varios
                  etiqueta="Sectores a los que se dirige (opcional)"
                  opciones={opciones.sectores}
                  valores={sectores}
                  cambiar={setSectores}
                />
                <label>
                  Datos citados (opcional)
                  <textarea rows={2} value={datosCitados} onChange={(e) => setDatosCitados(e.target.value)} maxLength={2000} />
                </label>
                <fieldset className="cap-varios">
                  <legend>Cifras citadas (opcional; entran por verificar)</legend>
                  {cifras.length > 0 && (
                    <ul className="cap-fichas">
                      {cifras.map((c, i) => (
                        <li key={`${c.indicador}-${i}`} className="cap-ficha">
                          {c.indicador}: {c.valor}
                          {c.valor_maximo ? `–${c.valor_maximo}` : ""} {c.unidad}
                          {c.periodo && ` (${c.periodo})`}
                          <button type="button" aria-label={`Quitar la cifra ${c.indicador}`} onClick={() => setCifras(cifras.filter((_, j) => j !== i))}>
                            ×
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                  <div className="cap-cifra">
                    <label>
                      Indicador
                      <input value={cifra.indicador} onChange={(e) => setCifra({ ...cifra, indicador: e.target.value })} maxLength={300} />
                    </label>
                    <label>
                      Valor
                      <input inputMode="decimal" value={cifra.valor} onChange={(e) => setCifra({ ...cifra, valor: e.target.value })} />
                    </label>
                    <label>
                      Hasta (si es rango)
                      <input
                        inputMode="decimal"
                        value={cifra.valor_maximo ?? ""}
                        onChange={(e) => setCifra({ ...cifra, valor_maximo: e.target.value || null })}
                      />
                    </label>
                    <label>
                      Unidad
                      <input value={cifra.unidad} onChange={(e) => setCifra({ ...cifra, unidad: e.target.value })} maxLength={60} />
                    </label>
                    <label>
                      Periodo (opcional)
                      <input value={cifra.periodo} onChange={(e) => setCifra({ ...cifra, periodo: e.target.value })} maxLength={60} />
                    </label>
                  </div>
                  <button
                    type="button"
                    className="dis-boton dis-boton-suave"
                    disabled={!cifra.indicador.trim() || !cifra.unidad.trim() || !/^-?\d+(\.\d+)?$/.test(cifra.valor.trim())}
                    onClick={() => {
                      setCifras([...cifras, { ...cifra, valor: cifra.valor.trim(), valor_maximo: cifra.valor_maximo?.trim() || null }])
                      setCifra({ indicador: "", valor: "", valor_maximo: null, unidad: "", periodo: "" })
                    }}
                  >
                    Agregar cifra
                  </button>
                </fieldset>
                <label>
                  Notas (opcional; sin datos de personas)
                  <textarea rows={2} value={notas} onChange={(e) => setNotas(e.target.value)} maxLength={2000} />
                </label>
                <button type="submit" className="dis-boton" disabled={ocupado}>
                  Guardar afirmación
                </button>
              </form>
            </Tabs.Content>

            <Tabs.Content value="senal">
              <form className="hal-formulario" onSubmit={guardarSenal}>
                <p className="cap-ayuda">
                  Una queja, petición o problema que reporta la nota. Se cuenta por municipio y tema; nunca se guarda quién es la persona.
                </p>
                <fieldset className="cap-varios">
                  <legend>Tipo de señal</legend>
                  {opciones.tipos_senal.map((o) => (
                    <label key={o.clave} className="cap-opcion">
                      <input
                        type="radio"
                        name="tipo-senal"
                        required
                        value={o.clave}
                        checked={tipoSenal === o.clave}
                        onChange={() => setTipoSenal(o.clave)}
                      />
                      {o.nombre}
                    </label>
                  ))}
                </fieldset>
                <label>
                  Tema
                  <select required value={temaSenal} onChange={(e) => setTemaSenal(e.target.value)}>
                    <option value="">Elige…</option>
                    {opciones.temas.map((t) => (
                      <option key={t.clave} value={t.clave}>
                        {t.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                <CampoAsunto id="cap-asuntos-senal" valor={asuntoSenal} cambiar={setAsuntoSenal} sugerencias={asuntosDelTema(asuntos, temaSenal)} />
                <Varios etiqueta="Municipios de la señal" opciones={municipiosOpc} valores={municipiosSenal} cambiar={setMunicipiosSenal} />
                <label>
                  Quién la formula
                  <select value={formulada} onChange={(e) => setFormulada(e.target.value)}>
                    {opciones.formulada_por.map((o) => (
                      <option key={o.clave} value={o.clave}>
                        {o.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Fragmento
                  <select value={locSenal} onChange={(e) => setLocSenal(e.target.value)}>
                    <option value={DOCUMENTO_COMPLETO}>Documento completo</option>
                    {d.fragmentos.map((f) => (
                      <option key={f.localizador} value={f.localizador}>
                        {f.localizador} · {f.texto.slice(0, 60)}
                      </option>
                    ))}
                  </select>
                </label>
                <button type="submit" className="dis-boton" disabled={ocupado || municipiosSenal.length === 0}>
                  Guardar señal
                </button>
              </form>
            </Tabs.Content>

            <Tabs.Content value="percepcion">
              <form className="hal-formulario" onSubmit={guardarPercepcion}>
                <p className="cap-ayuda">
                  Lo que se dice de un actor, un partido o un gobierno, con su tono y quién lo dice por categoría. Se cuenta agregado;
                  nunca se guarda quién es la persona.
                </p>
                <label>
                  Sobre quién o qué
                  <select required value={sobre} onChange={(e) => setSobre(e.target.value)}>
                    <option value="">Elige…</option>
                    <optgroup label="Actores">
                      {opciones.actores.map((a) => (
                        <option key={a.clave} value={a.clave}>
                          {a.nombre}
                        </option>
                      ))}
                    </optgroup>
                    <optgroup label="Gobiernos, partidos y otros">
                      {opciones.blancos.map((b) => (
                        <option key={b.clave} value={b.clave}>
                          {b.nombre}
                        </option>
                      ))}
                    </optgroup>
                  </select>
                </label>
                <fieldset className="cap-varios">
                  <legend>Tono</legend>
                  {tonos.map((o) => (
                    <label key={o.clave} className="cap-opcion">
                      <input type="radio" name="tono-percepcion" required value={o.clave} checked={tono === o.clave} onChange={() => setTono(o.clave)} />
                      {o.nombre}
                    </label>
                  ))}
                </fieldset>
                <label>
                  Quién lo dice
                  <select required value={quien} onChange={(e) => setQuien(e.target.value)}>
                    <option value="">Elige…</option>
                    {quienes.map((o) => (
                      <option key={o.clave} value={o.clave}>
                        {o.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Tema
                  <select required value={temaPerc} onChange={(e) => setTemaPerc(e.target.value)}>
                    <option value="">Elige…</option>
                    {opciones.temas.map((t) => (
                      <option key={t.clave} value={t.clave}>
                        {t.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                <CampoAsunto id="cap-asuntos-percepcion" valor={asuntoPerc} cambiar={setAsuntoPerc} sugerencias={asuntosDelTema(asuntos, temaPerc)} />
                <label>
                  Municipio
                  <select value={municipioPerc} onChange={(e) => setMunicipioPerc(e.target.value)}>
                    <option value={ESTATAL}>Estatal (sin municipio)</option>
                    {opciones.municipios.map((m) => (
                      <option key={m.cvegeo} value={m.cvegeo}>
                        {m.nombre}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Fragmento
                  <select required value={locPerc} onChange={(e) => setLocPerc(e.target.value)}>
                    <option value="">Elige…</option>
                    {d.fragmentos.map((f) => (
                      <option key={f.localizador} value={f.localizador}>
                        {f.localizador} · {f.texto.slice(0, 60)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Cita del fragmento
                  <textarea required rows={3} maxLength={400} value={citaPerc} onChange={(e) => setCitaPerc(e.target.value)} />
                </label>
                {coincidenciaPerc !== null && (
                  <p className={coincidenciaPerc >= opciones.umbral_cita ? "cap-coincide" : "aviso aviso-ambar cap-aviso"} role="status">
                    {coincidenciaPerc >= opciones.umbral_cita
                      ? `✓ Coincide ${porcentaje(coincidenciaPerc)} % con ${locPerc}.`
                      : `● Coincide ${porcentaje(coincidenciaPerc)} % con ${locPerc}: se guardará por verificar.`}
                  </p>
                )}
                <button type="submit" className="dis-boton" disabled={ocupado}>
                  Guardar percepción
                </button>
              </form>
            </Tabs.Content>
          </Tabs.Root>
        )}

        <Errores r={resultado} />
        {resultado?.ok && avisos.length > 0 && (
          <div className="cap-guardado" role="status">
            {avisos.map((a) => (
              <p key={a}>{a}</p>
            ))}
          </div>
        )}

        <section className="hal-seccion" aria-label="Capturado en este documento">
          <h3>Capturado en este documento</h3>
          {capturas === 0 && <p className="texto-2">Nada todavía.</p>}
          <ul className="dis-lista">
            {d.afirmaciones.map((a) => (
              <li key={a.afirmacion_id} className="cap-capturada">
                <p className="dis-fuente">
                  {a.afirmacion_id}, {a.localizador}, {nombreActor(a.actor)}, {rotuloTipoAfirmacion(a.tipo)}, {nombreTema(a.tema)}
                </p>
                <blockquote>{a.texto}</blockquote>
                <p className="dis-fuente">
                  {rotuloVerificacion(a.estado_verificacion)}
                  {a.coincidencia !== null && `, coincide ${porcentaje(a.coincidencia)} %`}
                  {a.cifras > 0 && `, ${plural(a.cifras, "cifra", "cifras")} por verificar`}
                  {a.municipios.length > 0 && `, ${a.municipios.map(nombreMunicipio).join(", ")}`}
                </p>
                {a.propuestos.length > 0 && (
                  <p className="dis-insignia cap-por-clasificar">
                    ● Por clasificar: {a.propuestos.map(([campo = "", valor = ""]) => `${campo.replace("_", " ")} «${valor}»`).join(", ")}
                  </p>
                )}
                {a.avisos.map((x) => (
                  <p key={x} className="cap-ayuda">
                    {x}
                  </p>
                ))}
                {abierto && (
                  <button
                    type="button"
                    className="hal-enlace"
                    disabled={ocupado}
                    onClick={() => void correr(() => acc.quitarAfirmacion(a.afirmacion_id), actualizar)}
                  >
                    Quitar {a.afirmacion_id}
                  </button>
                )}
              </li>
            ))}
            {d.senales.map((s) => (
              <li key={s.senal_id} className="cap-capturada">
                <p className="dis-fuente">
                  {rotuloTipoSenal(s.tipo)}, {nombreTema(s.tema)}, {nombreMunicipio(s.cvegeo)}. La formula: {rotuloFormulaSenal(s.formulada_por)}
                  {s.localizador ? `, ${s.localizador}` : ", documento completo"}
                </p>
                {s.asunto && <p className="dis-fuente">Asunto: {s.asunto}</p>}
                {abierto && (
                  <button
                    type="button"
                    className="hal-enlace"
                    disabled={ocupado}
                    onClick={() => void correr(() => acc.quitarSenal(s.senal_id), actualizar)}
                  >
                    Quitar señal
                  </button>
                )}
              </li>
            ))}
            {percepciones.map((p) => (
              <li key={`p${p.percepcion_id}`} className="cap-capturada">
                <p className="dis-fuente">
                  Percepción sobre {nombreSobre(p.sobre)}: {rotulo(tonos, p.tono).toLowerCase()}, la dice {rotulo(quienes, p.quien).toLowerCase()},{" "}
                  {nombreTema(p.tema)}, {p.cvegeo ? nombreMunicipio(p.cvegeo) : "estatal"}
                  {p.localizador ? `, ${p.localizador}` : ""}
                </p>
                <p className="dis-fuente">Asunto: {p.asunto}</p>
                {p.cita && <blockquote>{p.cita}</blockquote>}
                {!p.cita_coincide && <p className="cap-ayuda">La cita no coincide con el fragmento: queda por verificar.</p>}
                {abierto && (
                  <button
                    type="button"
                    className="hal-enlace"
                    disabled={ocupado}
                    onClick={() => void correr(() => acc.quitarPercepcion(p.percepcion_id), actualizar)}
                  >
                    Quitar percepción
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>

        {abierto && (
          <div className="hal-acciones">
            {d.estado === "pendiente" && capturas === 0 && !bloqueado && (
              <button
                type="button"
                className="dis-boton dis-boton-suave"
                disabled={ocupado}
                onClick={() => void correr(() => acc.marcar(loteId, d.doc_id, "sin_afirmaciones"), actualizar)}
              >
                Leído sin afirmaciones
              </button>
            )}
            {d.estado === "sin_afirmaciones" && (
              <button
                type="button"
                className="dis-boton dis-boton-suave"
                disabled={ocupado}
                onClick={() => void correr(() => acc.marcar(loteId, d.doc_id, "pendiente"), actualizar)}
              >
                Volver a abrir
              </button>
            )}
            {siguiente && (
              <button type="button" className="dis-boton" onClick={siguiente}>
                Ir al siguiente documento
              </button>
            )}
          </div>
        )}
      </aside>
    </div>
  )
}

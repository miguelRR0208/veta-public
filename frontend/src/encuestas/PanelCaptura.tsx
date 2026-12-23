/**
 * Panel lateral de captura de una encuesta (UI-09; guía de diseño, 10 nov): ficha → resultados → revisar.
 * Las propuestas automáticas (de la nota, del estudio o de una imagen) llegan agrupadas por bloque con su
 * origen, lugar y contexto; el operador elige el escenario de cada bloque y acepta, corrige o descarta (R7).
 * Nada se guarda hasta «Guardar». Si propuso una IA, su decisión se anota en `operacion.uso_ia` (RT-12).
 */
import { Dialog } from "radix-ui"
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { acciones, type EntradaEncuesta, type Ficha, nombreDe, type Opciones, type Propuesta, type Propuestas } from "./datos"
import { ORIGEN_PROPUESTA } from "./rotulos"

type Api = ReturnType<typeof crearCliente>

export interface Inicio {
  /** Encuesta capturada en VETA que se corrige. */
  ficha?: Ficha
  /** Nota del detector («Capturar» en posibles encuestas). */
  docId?: string
  posibleId?: number
  casa?: string
}

interface Fila {
  id: number
  escenario: string
  actor: string
  metrica: string
  valor: string
  pagina: string
  nota: string
  /** Partido o coalición con que la encuesta plantea al candidato (sesión 9); vacío si no lo dice. */
  postulado: string
  /** Lo que propuso la IA, para saber al guardar si se aceptó tal cual o se corrigió. */
  ia?: { actor: string; metrica: string; valor: string }
}

interface Props {
  api: Api
  opciones: Opciones
  inicio: Inicio
  cerrar: () => void
  guardado: (clave: string, avisos: string[]) => void
}

const PASOS = ["Ficha técnica", "Resultados", "Revisar y guardar"] as const

let siguiente = 1
const nuevaFila = (extra: Partial<Fila> = {}): Fila => ({
  id: siguiente++,
  escenario: "",
  actor: "",
  metrica: "",
  valor: "",
  pagina: "",
  nota: "",
  postulado: "",
  ...extra,
})

function fichaInicial(i: Inicio) {
  const f = i.ficha
  return {
    casa: f?.casa ?? i.casa ?? "",
    cliente: f?.cliente ?? "",
    levantamiento_inicio: f?.levantamiento_inicio ?? "",
    levantamiento_fin: f?.levantamiento_fin ?? "",
    muestra: f?.muestra?.toString() ?? "",
    metodo: f?.metodo ?? "",
    margen_error: f?.margen_error ?? "",
    registrada_ante: f?.registrada_ante ?? "por_verificar",
    registro_evidencia: f?.registro_evidencia ?? "",
    metodologia_publica: f?.metodologia_publica ?? false,
    fuente_primaria_url: f?.fuente_primaria_url ?? "",
    documento: f?.doc_id ?? i.docId ?? "",
    coincide_medio: f?.coincide_medio ?? "por_verificar",
    notas: f?.notas ?? "",
  }
}

function PropuestasPorBloque({
  propuestas,
  opciones,
  escenarios,
  aceptar,
}: {
  propuestas: Propuestas
  opciones: Opciones
  escenarios: { clave: string; nombre: string }[]
  aceptar: (p: Propuesta, escenario: string) => void
}) {
  const [descartadas, setDescartadas] = useState<Set<number>>(new Set())
  const [escenarioDe, setEscenarioDe] = useState<Record<string, string>>({})
  const bloques = new Map<string, { p: Propuesta; i: number }[]>()
  propuestas.propuestas.forEach((p, i) => bloques.set(p.bloque, [...(bloques.get(p.bloque) ?? []), { p, i }]))
  return (
    <div className="enc-propuestas">
      {propuestas.avisos.map((a) => (
        <p key={a} className="enc-ambar">
          ⚠ {a}
        </p>
      ))}
      {propuestas.propuestas.length === 0 && <p className="texto-2">No salió ninguna propuesta: captura los números a mano.</p>}
      {[...bloques.entries()].map(([bloque, filas]) => (
        <section key={bloque} className="enc-bloque-propuesta" aria-label={`Bloque ${bloque}`}>
          <label className="enc-campo">
            Escenario de este bloque ({bloque})
            <select value={escenarioDe[bloque] ?? ""} onChange={(e) => setEscenarioDe({ ...escenarioDe, [bloque]: e.target.value })}>
              <option value="">Elige el escenario…</option>
              {escenarios.map((e) => (
                <option key={e.clave} value={e.clave}>
                  {e.nombre}
                </option>
              ))}
            </select>
          </label>
          <ul>
            {filas
              .filter(({ i }) => !descartadas.has(i))
              .map(({ p, i }) => (
                <li key={i} className="enc-propuesta" data-origen={p.origen}>
                  <p>
                    <strong>{p.actor ? nombreDe(opciones.actores, p.actor) : `«${p.etiqueta}» (no está en el catálogo)`}</strong> ·{" "}
                    {p.metrica ? nombreDe(opciones.metricas, p.metrica) : "métrica por elegir"} · <strong>{Number(p.valor)}</strong>
                  </p>
                  <p className="enc-sub">
                    {ORIGEN_PROPUESTA[p.origen] ?? p.origen}
                    {p.modelo && ` · ${p.modelo}`} · {p.referencia}
                  </p>
                  <p className="enc-contexto">«{p.contexto}»</p>
                  <div className="hal-acciones">
                    <button
                      type="button"
                      className="dis-boton"
                      disabled={!escenarioDe[bloque]}
                      onClick={() => {
                        aceptar(p, escenarioDe[bloque] ?? "")
                        setDescartadas(new Set([...descartadas, i]))
                      }}
                    >
                      Aceptar
                    </button>
                    <button type="button" className="dis-boton dis-boton-suave" onClick={() => setDescartadas(new Set([...descartadas, i]))}>
                      Descartar
                    </button>
                  </div>
                </li>
              ))}
          </ul>
          {!escenarioDe[bloque] && <p className="terr-nota">Elige el escenario para aceptar; lo aceptado se corrige en la tabla.</p>}
        </section>
      ))}
    </div>
  )
}

export function PanelCaptura({ api, opciones, inicio, cerrar, guardado }: Props) {
  const corrigiendo = inicio.ficha !== undefined
  const [paso, setPaso] = useState(0)
  const [ficha, setFicha] = useState(() => fichaInicial(inicio))
  const [filas, setFilas] = useState<Fila[]>(() =>
    (inicio.ficha?.resultados ?? []).map((r) =>
      nuevaFila({
        escenario: r.escenario,
        actor: r.actor,
        metrica: r.metrica,
        valor: String(Number(r.valor)),
        pagina: r.pagina?.toString() ?? "",
        nota: r.nota ?? "",
        postulado: r.postulado_por ?? "",
      }),
    ),
  )
  const [nuevos, setNuevos] = useState<{ clave: string; nombre: string }[]>([])
  const [escNuevo, setEscNuevo] = useState({ clave: "", nombre: "" })
  const [propuestas, setPropuestas] = useState<Propuestas | null>(null)
  const [usoIa, setUsoIa] = useState<number | null>(null)
  const [leyendo, setLeyendo] = useState<string | null>(null)
  const [errores, setErrores] = useState<string[]>([])
  const [ocupado, setOcupado] = useState(false)

  const escenarios = [...opciones.escenarios.map((e) => ({ clave: e.clave, nombre: e.nombre })), ...nuevos]
  const partidos = opciones.actores.filter((a) => a.grupo === "partido_coalicion")
  const esCandidato = (metrica: string) => opciones.metricas.find((m) => m.clave === metrica)?.grupo === "candidato"
  const cambiar = (k: keyof typeof ficha, v: string | boolean) => setFicha({ ...ficha, [k]: v })
  const cambiarFila = (id: number, k: keyof Fila, v: string) => setFilas(filas.map((f) => (f.id === id ? { ...f, [k]: v } : f)))

  const recibir = (r: Awaited<ReturnType<ReturnType<typeof acciones>["propuestasDeNota"]>>) => {
    setLeyendo(null)
    if (!r.ok) {
      setErrores([r.mensaje, ...r.errores])
      return
    }
    setPropuestas(r.datos)
    if (r.datos.uso_ia !== null && r.datos.uso_ia !== undefined) setUsoIa(r.datos.uso_ia)
  }
  const deNota = async () => {
    setLeyendo("Buscando números en la nota…")
    recibir(await acciones(api).propuestasDeNota(ficha.documento.trim()))
  }
  const deEstudio = async () => {
    if (!inicio.ficha) return
    setLeyendo("Leyendo el estudio (tablas, texto y OCR)…")
    recibir(await acciones(api).propuestasDeEstudio(inicio.ficha.encuesta_id))
  }
  const deImagen = async (archivo: File | undefined) => {
    if (!archivo) return
    setLeyendo("Leyendo la imagen con OCR…")
    recibir(await acciones(api).propuestasDeImagen(archivo))
  }
  const aceptar = (p: Propuesta, escenario: string) => {
    const valor = String(Number(p.valor))
    setFilas((actuales) => [
      ...actuales,
      nuevaFila({
        escenario,
        actor: p.actor ?? "",
        metrica: p.metrica ?? "",
        valor,
        pagina: p.pagina?.toString() ?? "",
        ...(p.origen === "ia" ? { ia: { actor: p.actor ?? "", metrica: p.metrica ?? "", valor } } : {}),
      }),
    ])
  }

  const cuerpo = (): EntradaEncuesta => ({
    casa: ficha.casa,
    cliente: ficha.cliente.trim() || null,
    levantamiento_inicio: ficha.levantamiento_inicio || null,
    levantamiento_fin: ficha.levantamiento_fin || null,
    muestra: ficha.muestra ? Number(ficha.muestra) : null,
    metodo: ficha.metodo || null,
    margen_error: ficha.margen_error === "" ? null : String(ficha.margen_error),
    registrada_ante: ficha.registrada_ante,
    registro_evidencia: ficha.registro_evidencia,
    metodologia_publica: ficha.metodologia_publica,
    fuente_primaria_url: ficha.fuente_primaria_url,
    documento: ficha.documento.trim() || null,
    coincide_medio: ficha.coincide_medio,
    notas: ficha.notas,
    resultados: filas.map((f) => ({
      escenario: f.escenario,
      actor: f.actor,
      metrica: f.metrica,
      valor: f.valor,
      pagina: f.pagina ? Number(f.pagina) : null,
      nota: f.nota,
      postulado_por: esCandidato(f.metrica) && f.postulado ? f.postulado : null,
    })),
    escenarios_nuevos: nuevos.filter((n) => filas.some((f) => f.escenario === n.clave)),
    posible_id: inicio.posibleId ?? null,
  })

  const guardar = async () => {
    setOcupado(true)
    setErrores([])
    const a = acciones(api)
    const r = inicio.ficha ? await a.corregir(inicio.ficha.encuesta_id, cuerpo()) : await a.registrar(cuerpo())
    if (!r.ok) {
      setOcupado(false)
      setErrores([r.mensaje, ...r.errores])
      return
    }
    if (usoIa !== null) {
      const deIa = filas.filter((f) => f.ia)
      const decision =
        deIa.length === 0
          ? "rechazado"
          : deIa.every((f) => f.ia?.actor === f.actor && f.ia.metrica === f.metrica && f.ia.valor === f.valor)
            ? "aceptado"
            : "corregido"
      await a.decidirUsoIa(usoIa, decision)
    }
    setOcupado(false)
    guardado(r.datos.encuesta_id, r.datos.avisos)
  }

  const fichaLista = ficha.casa !== ""
  const filasListas = filas.length > 0 && filas.every((f) => f.escenario && f.actor && f.metrica && f.valor !== "")

  return (
    <Dialog.Root open onOpenChange={(abierto) => !abierto && cerrar()}>
      <Dialog.Portal>
        <Dialog.Overlay className="vis-fondo" />
        <Dialog.Content className="vis-panel enc-panel" aria-describedby={undefined}>
          {/* El cuerpo se desplaza solo; la navegación queda fuera para no tapar ningún control (WCAG 2.5.8). */}
          <div className="enc-panel-cuerpo">
          <p className="terr-ventana-ceja">{corrigiendo ? `Corregir ${inicio.ficha?.encuesta_id ?? ""}` : "Capturar encuesta"}</p>
          <Dialog.Title className="vis-clave">{PASOS[paso]}</Dialog.Title>
          <ol className="enc-pasos" aria-label="Pasos">
            {PASOS.map((p, i) => (
              <li key={p} aria-current={i === paso ? "step" : undefined}>
                {i + 1}. {p}
              </li>
            ))}
          </ol>

          {paso === 0 && (
            <div className="enc-formulario">
              <label className="enc-campo">
                Casa encuestadora
                <select value={ficha.casa} onChange={(e) => cambiar("casa", e.target.value)} required>
                  <option value="">Elige la casa…</option>
                  {opciones.casas.map((c) => (
                    <option key={c.clave} value={c.clave}>
                      {c.nombre}
                    </option>
                  ))}
                </select>
              </label>
              <label className="enc-campo">
                Cliente (quién la pagó)
                <input value={ficha.cliente} onChange={(e) => cambiar("cliente", e.target.value)} />
              </label>
              <div className="enc-par">
                <label className="enc-campo">
                  Inicio del levantamiento
                  <input type="date" value={ficha.levantamiento_inicio} onChange={(e) => cambiar("levantamiento_inicio", e.target.value)} />
                </label>
                <label className="enc-campo">
                  Fin del levantamiento
                  <input type="date" value={ficha.levantamiento_fin} onChange={(e) => cambiar("levantamiento_fin", e.target.value)} />
                </label>
              </div>
              <div className="enc-par">
                <label className="enc-campo">
                  Muestra
                  <input type="number" min={1} inputMode="numeric" value={ficha.muestra} onChange={(e) => cambiar("muestra", e.target.value)} />
                </label>
                <label className="enc-campo">
                  Margen de error (±, puntos)
                  <input type="number" min={0} step="0.1" inputMode="decimal" value={ficha.margen_error} onChange={(e) => cambiar("margen_error", e.target.value)} />
                </label>
              </div>
              <p className="terr-nota">Si la casa no publicó margen, déjalo vacío: la gráfica dirá «sin margen publicado».</p>
              <label className="enc-campo">
                Método
                <select value={ficha.metodo} onChange={(e) => cambiar("metodo", e.target.value)}>
                  <option value="">No publicado</option>
                  {opciones.metodos.map((m) => (
                    <option key={m.clave} value={m.clave}>
                      {m.nombre}
                    </option>
                  ))}
                </select>
              </label>
              <label className="enc-campo">
                Registro ante la autoridad electoral
                <select value={ficha.registrada_ante} onChange={(e) => cambiar("registrada_ante", e.target.value)}>
                  {opciones.registros.map((m) => (
                    <option key={m.clave} value={m.clave}>
                      {m.nombre}
                    </option>
                  ))}
                </select>
              </label>
              {ficha.registrada_ante !== "por_verificar" && (
                <label className="enc-campo">
                  Evidencia del registro
                  <textarea rows={2} value={ficha.registro_evidencia} onChange={(e) => cambiar("registro_evidencia", e.target.value)} />
                </label>
              )}
              <label className="enc-casilla">
                <input type="checkbox" checked={ficha.metodologia_publica} onChange={(e) => cambiar("metodologia_publica", e.target.checked)} /> Publica
                su metodología completa
              </label>
              <label className="enc-campo">
                Liga de la fuente primaria
                <input type="url" value={ficha.fuente_primaria_url} onChange={(e) => cambiar("fuente_primaria_url", e.target.value)} />
              </label>
              <label className="enc-campo">
                Nota que la difundió (clave del documento)
                <input value={ficha.documento} onChange={(e) => cambiar("documento", e.target.value)} />
              </label>
              <label className="enc-campo">
                ¿El medio coincide con la fuente primaria?
                <select value={ficha.coincide_medio} onChange={(e) => cambiar("coincide_medio", e.target.value)}>
                  {opciones.coincidencias.map((m) => (
                    <option key={m.clave} value={m.clave}>
                      {m.nombre}
                    </option>
                  ))}
                </select>
              </label>
              <label className="enc-campo">
                Notas
                <textarea rows={2} value={ficha.notas} onChange={(e) => cambiar("notas", e.target.value)} />
              </label>
            </div>
          )}

          {paso === 1 && (
            <div className="enc-formulario">
              <h3>Propuestas automáticas</h3>
              <p className="terr-nota">Salen de reglas, tablas del estudio, OCR o una IA marcada. Ninguna se guarda sin tu revisión (R7).</p>
              <div className="hal-acciones">
                <button type="button" className="dis-boton dis-boton-suave" disabled={!ficha.documento.trim() || leyendo !== null} onClick={() => void deNota()}>
                  De la nota
                </button>
                {corrigiendo && inicio.ficha?.estudio && (
                  <button type="button" className="dis-boton dis-boton-suave" disabled={leyendo !== null} onClick={() => void deEstudio()}>
                    Del estudio
                  </button>
                )}
                <label className="dis-boton dis-boton-suave enc-boton-archivo">
                  De una imagen
                  <input type="file" accept="image/png,image/jpeg" className="sr-only" onChange={(e) => void deImagen(e.target.files?.[0])} />
                </label>
              </div>
              {leyendo && (
                <p className="texto-2" role="status">
                  {leyendo}
                </p>
              )}
              {propuestas && <PropuestasPorBloque propuestas={propuestas} opciones={opciones} escenarios={escenarios} aceptar={aceptar} />}

              <h3>Resultados ({filas.length})</h3>
              {filas.map((f, n) => (
                <fieldset key={f.id} className="enc-fila">
                  <legend>
                    Resultado {n + 1}
                    {f.ia && <span className="dis-insignia">Propuesto por IA</span>}
                  </legend>
                  <label className="enc-campo">
                    Escenario
                    <select value={f.escenario} onChange={(e) => cambiarFila(f.id, "escenario", e.target.value)}>
                      <option value="">Elige…</option>
                      {escenarios.map((e) => (
                        <option key={e.clave} value={e.clave}>
                          {e.nombre}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="enc-campo">
                    Actor o partido
                    <select value={f.actor} onChange={(e) => cambiarFila(f.id, "actor", e.target.value)}>
                      <option value="">Elige…</option>
                      {opciones.actores.map((a) => (
                        <option key={a.clave} value={a.clave}>
                          {a.nombre}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="enc-campo">
                    Métrica
                    <select value={f.metrica} onChange={(e) => cambiarFila(f.id, "metrica", e.target.value)}>
                      <option value="">Elige…</option>
                      {opciones.metricas.map((m) => (
                        <option key={m.clave} value={m.clave}>
                          {m.nombre}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="enc-par">
                    <label className="enc-campo">
                      Valor (%)
                      <input type="number" step="0.1" inputMode="decimal" value={f.valor} onChange={(e) => cambiarFila(f.id, "valor", e.target.value)} />
                    </label>
                    <label className="enc-campo">
                      Página del estudio
                      <input type="number" min={1} inputMode="numeric" value={f.pagina} onChange={(e) => cambiarFila(f.id, "pagina", e.target.value)} />
                    </label>
                  </div>
                  {esCandidato(f.metrica) && (
                    <label className="enc-campo">
                      Postulado por (solo si la encuesta lo dice)
                      <select value={f.postulado} onChange={(e) => cambiarFila(f.id, "postulado", e.target.value)}>
                        <option value="">La encuesta no lo dice: se compara con su partido</option>
                        {partidos.map((a) => (
                          <option key={a.clave} value={a.clave}>
                            {a.nombre}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  <button type="button" className="dis-boton dis-boton-suave" onClick={() => setFilas(filas.filter((x) => x.id !== f.id))}>
                    Quitar
                  </button>
                </fieldset>
              ))}
              <button type="button" className="dis-boton dis-boton-suave" onClick={() => setFilas([...filas, nuevaFila()])}>
                Agregar resultado
              </button>
              <details className="enc-escenario-nuevo">
                <summary>¿Falta el escenario? Agrega uno nuevo</summary>
                <div className="enc-par">
                  <label className="enc-campo">
                    Clave
                    <input value={escNuevo.clave} pattern="[a-z][a-z0-9_]*" onChange={(e) => setEscNuevo({ ...escNuevo, clave: e.target.value })} />
                  </label>
                  <label className="enc-campo">
                    Nombre
                    <input value={escNuevo.nombre} onChange={(e) => setEscNuevo({ ...escNuevo, nombre: e.target.value })} />
                  </label>
                </div>
                <button
                  type="button"
                  className="dis-boton dis-boton-suave"
                  disabled={!/^[a-z][a-z0-9_]*$/.test(escNuevo.clave) || !escNuevo.nombre.trim() || escenarios.some((e) => e.clave === escNuevo.clave)}
                  onClick={() => {
                    setNuevos([...nuevos, { clave: escNuevo.clave, nombre: escNuevo.nombre.trim() }])
                    setEscNuevo({ clave: "", nombre: "" })
                  }}
                >
                  Agregar escenario
                </button>
              </details>
            </div>
          )}

          {paso === 2 && (
            <div className="enc-formulario">
              <dl className="enc-hechos">
                <dt>Casa</dt>
                <dd>{nombreDe(opciones.casas, ficha.casa)}</dd>
                <dt>Levantamiento</dt>
                <dd>
                  {ficha.levantamiento_inicio || "—"} a {ficha.levantamiento_fin || "—"}
                </dd>
                <dt>Margen</dt>
                <dd>{ficha.margen_error === "" ? <span className="enc-ambar">Sin margen publicado</span> : `± ${ficha.margen_error}`}</dd>
                <dt>Resultados</dt>
                <dd>{filas.length}</dd>
              </dl>
              <p className="terr-nota">
                Cada guardado es una versión de «Captura de encuestas». La validación junta todos los errores; los avisos (por ejemplo, sumas
                por encima de 100) no detienen el guardado.
              </p>
            </div>
          )}

          {errores.length > 0 && (
            <ul className="aviso aviso-critico enc-errores" role="alert">
              {errores.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          )}

          <Dialog.Close className="terr-ventana-cerrar" aria-label="Cerrar">
            ✕
          </Dialog.Close>
          </div>

          <div className="hal-acciones enc-navegacion">
            {paso > 0 && (
              <button type="button" className="dis-boton dis-boton-suave" onClick={() => setPaso(paso - 1)}>
                Anterior
              </button>
            )}
            {paso < 2 ? (
              <button type="button" className="dis-boton" disabled={paso === 0 ? !fichaLista : !filasListas} onClick={() => setPaso(paso + 1)}>
                Siguiente
              </button>
            ) : (
              <button type="button" className="dis-boton" disabled={ocupado || !fichaLista || !filasListas} onClick={() => void guardar()}>
                {corrigiendo ? "Guardar la corrección" : "Guardar la encuesta"}
              </button>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

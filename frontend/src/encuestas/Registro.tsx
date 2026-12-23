/**
 * Pestaña «Encuestas» de UI-09: una tarjeta desplegable por encuesta con los hechos de su ficha y los avisos de
 * lo que falta. No se califica la confiabilidad (decisión del 9 nov): el lector juzga con los hechos. De las que
 * llegaron en el paquete solo se anota lo que el paquete no trae; lo capturado en VETA se corrige y se retira.
 */
import { AlertDialog } from "radix-ui"
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { MedioPropio } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import { acciones, type Estudio, type Ficha, nombreDe, type Opciones } from "./datos"
import { formatoPct, nombreMes } from "./graficas"

type Api = ReturnType<typeof crearCliente>

interface Props {
  api: Api
  fichas: Ficha[]
  opciones: Opciones | null
  corregir: (f: Ficha) => void
  cambio: () => void
}

function Hecho({ nombre, children }: { nombre: string; children: React.ReactNode }) {
  return (
    <>
      <dt>{nombre}</dt>
      <dd>{children}</dd>
    </>
  )
}

const falta = <span className="enc-ambar">No publicado</span>

function Anotar({ api, f, opciones, cambio }: { api: Api; f: Ficha; opciones: Opciones | null; cambio: () => void }) {
  const [registro, setRegistro] = useState(f.registrada_ante)
  const [evidencia, setEvidencia] = useState(f.registro_evidencia)
  const [coincide, setCoincide] = useState(f.coincide_medio)
  const [mensaje, setMensaje] = useState<string | null>(null)
  const confirmado = registro !== "por_verificar"
  const guardar = async () => {
    const r = await acciones(api).anotar(f.encuesta_id, {
      coincide_medio: coincide,
      ...(registro !== f.registrada_ante || evidencia !== f.registro_evidencia ? { registrada_ante: registro, registro_evidencia: evidencia } : {}),
    })
    setMensaje(r.ok ? "Anotación guardada." : [r.mensaje, ...r.errores].join(" "))
    if (r.ok) cambio()
  }
  return (
    <form
      className="enc-anotar"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <label>
        Registro ante la autoridad electoral
        <select value={registro} onChange={(e) => setRegistro(e.target.value)}>
          {(opciones?.registros ?? []).map((o) => (
            <option key={o.clave} value={o.clave}>
              {o.nombre}
            </option>
          ))}
        </select>
      </label>
      {confirmado && (
        <label>
          Evidencia del registro (oficio, liga o lista del IEEZ o del INE)
          <textarea value={evidencia} onChange={(e) => setEvidencia(e.target.value)} rows={2} required />
        </label>
      )}
      <label>
        ¿Lo que publicó el medio coincide con la fuente primaria?
        <select value={coincide} onChange={(e) => setCoincide(e.target.value)}>
          {(opciones?.coincidencias ?? []).map((o) => (
            <option key={o.clave} value={o.clave}>
              {o.nombre}
            </option>
          ))}
        </select>
      </label>
      <button type="submit" className="dis-boton dis-boton-suave" disabled={confirmado && evidencia.trim() === ""}>
        Guardar anotación
      </button>
      {mensaje && (
        <p className="terr-nota" role="status">
          {mensaje}
        </p>
      )}
    </form>
  )
}

function EstudioPdf({ api, f, cambio }: { api: Api; f: Ficha; cambio: () => void }) {
  const [mensaje, setMensaje] = useState<string | null>(null)
  const [texto, setTexto] = useState<Estudio | null>(null)
  const subir = async (archivo: File | undefined) => {
    if (!archivo) return
    setMensaje("Subiendo el estudio…")
    const r = await acciones(api).adjuntarEstudio(f.encuesta_id, archivo)
    setMensaje(r.ok ? `Estudio guardado: ${r.datos.paginas} páginas.` : [r.mensaje, ...r.errores].join(" "))
    if (r.ok) cambio()
  }
  const leer = async () => {
    const r = await acciones(api).leerEstudio(f.encuesta_id)
    if (r.ok) setTexto(r.datos)
    else setMensaje(r.mensaje)
  }
  return (
    <div className="enc-estudio">
      {f.estudio ? (
        <p>
          Estudio en PDF: <strong>{f.estudio}</strong>{" "}
          <button type="button" className="dis-boton dis-boton-suave" onClick={() => void leer()}>
            Ver su texto por página
          </button>
        </p>
      ) : (
        <label className="enc-archivo">
          Adjuntar el estudio en PDF (se guarda en bronce; se transcribe a mano)
          <input type="file" accept="application/pdf" onChange={(e) => void subir(e.target.files?.[0])} />
        </label>
      )}
      {mensaje && (
        <p className="terr-nota" role="status">
          {mensaje}
        </p>
      )}
      {texto && (
        <div className="enc-paginas">
          {texto.sin_texto.length > 0 && (
            <p className="enc-ambar">Páginas sin texto (escaneadas): {texto.sin_texto.join(", ")}. Se transcriben viendo el PDF.</p>
          )}
          {texto.texto.map((p) => (
            <details key={p.numero}>
              <summary>Página {p.numero}</summary>
              <pre>{p.texto}</pre>
            </details>
          ))}
        </div>
      )}
    </div>
  )
}

function Retirar({ api, f, cambio }: { api: Api; f: Ficha; cambio: () => void }) {
  const [abierto, setAbierto] = useState(false)
  const [motivo, setMotivo] = useState("")
  const [error, setError] = useState<string | null>(null)
  const retirar = async () => {
    const r = await acciones(api).retirar(f.encuesta_id, motivo.trim())
    if (r.ok) {
      setAbierto(false)
      cambio()
    } else setError(r.mensaje)
  }
  return (
    <AlertDialog.Root open={abierto} onOpenChange={setAbierto}>
      <AlertDialog.Trigger className="dis-boton dis-boton-suave">Retirar</AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="vis-fondo" />
        <AlertDialog.Content className="hal-confirmar">
          <AlertDialog.Title>¿Retirar esta encuesta?</AlertDialog.Title>
          <AlertDialog.Description className="texto-2">
            Deja de contar en la tendencia y en los hallazgos. Queda en la bitácora como una versión de la captura.
          </AlertDialog.Description>
          <label className="enc-campo">
            Motivo
            <textarea value={motivo} onChange={(e) => setMotivo(e.target.value)} rows={2} />
          </label>
          {error && <p className="aviso aviso-critico">{error}</p>}
          <div className="hal-acciones">
            <button type="button" className="dis-boton" disabled={motivo.trim() === ""} onClick={() => void retirar()}>
              Retirar
            </button>
            <AlertDialog.Cancel className="dis-boton dis-boton-suave">Cancelar</AlertDialog.Cancel>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}

function Celda({ nombre, children }: { nombre: string; children: React.ReactNode }) {
  return (
    <div className="enct-celda">
      <dt>{nombre}</dt>
      <dd>{children}</dd>
    </div>
  )
}

/** Ficha de una sola encuesta: casa y fecha grandes, resultados en barras, ficha técnica en celdas y las acciones de siempre. */
function Ficha_({ api, f, opciones, corregir, cambio }: Omit<Props, "fichas"> & { f: Ficha }) {
  const nombre = (lista: keyof Opciones, clave: string | null | undefined) => nombreDe(opciones?.[lista], clave)
  const otras = new Set(f.fuera_de_tendencia.map((r) => `${r.escenario}|${r.actor}|${r.metrica}`))
  const enTendencia = f.resultados.filter((r) => !otras.has(`${r.escenario}|${r.actor}|${r.metrica}`))
  const porEscenario = new Map<string, typeof enTendencia>()
  for (const r of enTendencia) porEscenario.set(r.escenario, [...(porEscenario.get(r.escenario) ?? []), r])
  const margen = f.margen_error ? Number(f.margen_error) : null
  return (
    <article className="enct-ficha" aria-label={`Ficha de ${nombre("casas", f.casa)}`}>
      <header className="enct-ficha-cabecera">
        <h3>{nombre("casas", f.casa)}</h3>
        <p className="enct-ficha-fecha">{f.fecha_serie ? formatearFecha(f.fecha_serie) : "sin fecha"}</p>
        <span className="enc-insignias">
          {f.medio && <span className="dis-insignia">{f.medio}</span>}
          {f.medio_propio && <MedioPropio />}
          {f.origen === "veta" && <span className="dis-insignia">Capturada en VETA</span>}
        </span>
      </header>
      {f.avisos.length > 0 && (
        <ul className="enc-avisos">
          {f.avisos.map((a) => (
            <li key={a.clave}>
              {a.texto}
            </li>
          ))}
        </ul>
      )}

      <h4 className="enct-sub">Resultados</h4>
      {[...porEscenario.entries()].map(([esc, filas]) => {
        const escala = Math.max(10, Math.ceil(Math.max(0, ...filas.map((r) => Number(r.valor))) / 10) * 10)
        return (
          <div key={esc} className="enct-resultados">
            <p className="enct-escenario">{nombre("escenarios", esc)}</p>
            <ul className="enct-barras">
              {filas.map((r) => {
                const v = Number(r.valor)
                return (
                  <li key={`${r.actor}|${r.metrica}`} className="enct-barra-fila">
                    <span className="enct-barra-nombre">
                      {nombre("actores", r.actor)}
                      <span className="enc-sub">{nombre("metricas", r.metrica)}</span>
                    </span>
                    <span className="enct-pista" aria-hidden="true">
                      <span className="enct-barra enct-barra-verde" style={{ width: `${Math.min(100, Math.max(0, (v / escala) * 100))}%` }} />
                    </span>
                    <span className="enct-barra-valor">
                      {formatoPct(v)}
                      {r.pagina !== null && r.pagina !== undefined && <small> p. {r.pagina}</small>}
                    </span>
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })}
      {porEscenario.size > 0 && (
        <details className="enc-tabla-plegable">
          <summary>Ver los valores</summary>
          {[...porEscenario.entries()].map(([esc, filas]) => (
            <div key={esc} className="enc-tabla-marco">
              <table className="enc-tabla">
                <caption>{nombre("escenarios", esc)}</caption>
                <thead>
                  <tr>
                    <th scope="col">Actor o partido</th>
                    <th scope="col">Métrica</th>
                    <th scope="col">Valor</th>
                  </tr>
                </thead>
                <tbody>
                  {filas.map((r) => (
                    <tr key={`${r.actor}|${r.metrica}`}>
                      <td>{nombre("actores", r.actor)}</td>
                      <td>{nombre("metricas", r.metrica)}</td>
                      <td>{formatoPct(Number(r.valor))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </details>
      )}
      {f.fuera_de_tendencia.length > 0 && (
        <>
          <h4 className="enct-sub">Otras preguntas (fuera de la tendencia)</h4>
          <ul className="enc-otras">
            {f.fuera_de_tendencia.map((r) => (
              <li key={`${r.escenario}|${r.actor}|${r.metrica}`}>
                {nombre("metricas", r.metrica)}, {nombre("actores", r.actor)}: {formatoPct(Number(r.valor))}
              </li>
            ))}
          </ul>
        </>
      )}

      <h4 className="enct-sub">Ficha técnica</h4>
      <dl className="enct-celdas">
        <Celda nombre="Muestra">{f.muestra?.toLocaleString("es-MX") ?? falta}</Celda>
        <Celda nombre="Margen de error">{margen !== null ? `± ${formatoPct(margen)}` : <span className="enc-ambar">Sin margen publicado</span>}</Celda>
        <Celda nombre="Método">{f.metodo ? nombre("metodos", f.metodo) : falta}</Celda>
        <Celda nombre="Medio">
          {f.medio ?? falta}
          {f.medio_propio && <span className="enc-sub">Medio propio</span>}
        </Celda>
        <Celda nombre="Cliente">{f.cliente ?? falta}</Celda>
        <Celda nombre="Levantamiento">
          {f.levantamiento_inicio || f.levantamiento_fin
            ? `${formatearFecha(f.levantamiento_inicio)} a ${formatearFecha(f.levantamiento_fin)}`
            : falta}
        </Celda>
      </dl>
      <details className="enc-tabla-plegable">
        <summary>Más datos de la ficha</summary>
        <dl className="enc-hechos">
          <Hecho nombre="Clave">{f.encuesta_id}</Hecho>
          <Hecho nombre="Publicación de la nota">{formatearFecha(f.fecha_publicacion)}</Hecho>
          <Hecho nombre="Registro ante la autoridad">
            {nombre("registros", f.registrada_ante)}
            {f.registro_evidencia && <span className="enc-sub">Evidencia: {f.registro_evidencia}</span>}
          </Hecho>
          <Hecho nombre="Metodología pública">{f.metodologia_publica ? "Sí" : "No"}</Hecho>
          <Hecho nombre="Medio contra fuente primaria">{nombre("coincidencias", f.coincide_medio)}</Hecho>
          <Hecho nombre="Nota">
            {f.url_nota ? (
              <a href={f.url_nota} target="_blank" rel="noreferrer" className="enc-enlace">
                Abrir la nota
              </a>
            ) : (
              "—"
            )}
          </Hecho>
          <Hecho nombre="Fuente primaria">
            {f.fuente_primaria_url ? (
              <a href={f.fuente_primaria_url} target="_blank" rel="noreferrer" className="enc-enlace">
                Abrir la fuente primaria
              </a>
            ) : (
              falta
            )}
          </Hecho>
        </dl>
      </details>
      {f.notas && <p className="terr-nota">{f.notas}</p>}

      <h4 className="enct-sub">Anotaciones</h4>
      <Anotar api={api} f={f} opciones={opciones} cambio={cambio} />
      <EstudioPdf api={api} f={f} cambio={cambio} />
      {f.origen === "veta" ? (
        <div className="hal-acciones">
          <button type="button" className="dis-boton" onClick={() => corregir(f)}>
            Corregir
          </button>
          <Retirar api={api} f={f} cambio={cambio} />
        </div>
      ) : (
        <p className="terr-nota">Llegó en el paquete del discurso: sus hechos no se corrigen en VETA, solo se anotan.</p>
      )}
    </article>
  )
}

const mesDe = (f: Ficha) => (f.fecha_serie ?? "").slice(0, 7)

/** Una encuesta a la vez: lista compacta con filtros por casa y por mes, y la ficha elegida al lado. */
export function Registro({ fichas, ...resto }: Props) {
  const [casa, setCasa] = useState("")
  const [mes, setMes] = useState("")
  const [elegida, setElegida] = useState<string | null>(null)
  const ordenadas = [...fichas].sort((a, b) => (b.fecha_serie ?? "").localeCompare(a.fecha_serie ?? ""))
  if (ordenadas.length === 0) return <p className="texto-2">Todavía no hay encuestas registradas.</p>
  const casas = [...new Set(ordenadas.map((f) => f.casa))].sort((a, b) =>
    nombreDe(resto.opciones?.casas, a).localeCompare(nombreDe(resto.opciones?.casas, b), "es"),
  )
  const meses = [...new Set(ordenadas.map(mesDe))].sort().reverse()
  const visibles = ordenadas.filter((f) => (casa === "" || f.casa === casa) && (mes === "" || mesDe(f) === mes))
  const actual = visibles.find((f) => f.encuesta_id === elegida) ?? visibles[0]
  return (
    <div className="enct-registro">
      <p className="enct-nota">
        {ordenadas.length} encuestas publicadas por terceros. La ficha muestra hechos y avisos de lo que falta; VETA no califica su
        confiabilidad ni hace encuestas propias (R10).
      </p>
      <div className="enct-registro-cuerpo">
        <div className="enct-lista-marco">
          <div className="enct-filtros">
            <label>
              Casa
              <select value={casa} onChange={(e) => setCasa(e.target.value)}>
                <option value="">Todas</option>
                {casas.map((c) => (
                  <option key={c} value={c}>
                    {nombreDe(resto.opciones?.casas, c)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Mes
              <select value={mes} onChange={(e) => setMes(e.target.value)}>
                <option value="">Todos</option>
                {meses.map((m) => (
                  <option key={m} value={m}>
                    {nombreMes(m)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="enct-conteo" role="status">
            {visibles.length} de {ordenadas.length}
          </p>
          {visibles.length === 0 ? (
            <p className="texto-2">Ninguna encuesta con ese filtro.</p>
          ) : (
            <ul className="enct-lista" aria-label="Encuestas registradas">
              {visibles.map((f) => (
                <li key={f.encuesta_id}>
                  <button
                    type="button"
                    className="enct-item"
                    aria-current={actual?.encuesta_id === f.encuesta_id ? "true" : undefined}
                    onClick={() => setElegida(f.encuesta_id)}
                  >
                    <span className="enct-item-casa">{nombreDe(resto.opciones?.casas, f.casa)}</span>
                    <span className="enct-item-fecha">{f.fecha_serie ? formatearFecha(f.fecha_serie) : "sin fecha"}</span>
                    {f.avisos.length > 0 && <span className="enct-item-aviso">{f.avisos.length} avisos</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {actual && <Ficha_ key={actual.encuesta_id} f={actual} {...resto} />}
      </div>
    </div>
  )
}

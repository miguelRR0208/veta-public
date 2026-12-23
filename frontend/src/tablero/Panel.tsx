/**
 * Panel izquierdo del tablero (oscuro, para que contraste con las gráficas; decisión del 7 dic 2026): los
 * indicadores agrupados por ámbito y tema, con buscador. Cada ámbito y cada tema se pliega y se despliega.
 *
 * - `varios`: casillas, «Ninguno», «1 por tema» y el botón «Ver gráficas (n)»; nada se dibuja hasta pulsarlo y
 *   no pasa de `TOPE_GRAFICAS`. Si ya hay gráficas y la selección cambió, dice «Actualizar gráficas (n)».
 * - `uno`: opción única; elegir dibuja enseguida (una sola gráfica).
 *
 * En el teléfono es un cajón que se abre con «Indicadores (n)» y se cierra con la X, con Escape o tocando el velo.
 */
import { useEffect, useId, useMemo, useRef, useState } from "react"

import { type AmbitoPanel, filtrarPanel, mismaSeleccion, TOPE_GRAFICAS, unoPorTema } from "./datos"

interface Comunes {
  titulo: string
  subtitulo: string
  ambitos: AmbitoPanel[]
  /** `true`: un ámbito sin encabezado (sus temas son los grupos). */
  soloTemas?: boolean
  abierto: boolean
  cerrar: () => void
}

type Props =
  | (Comunes & {
      tipo: "varios"
      seleccion: string[]
      cambiar: (seleccion: string[]) => void
      dibujados: string[] | null
      ver: () => void
    })
  | (Comunes & { tipo: "uno"; seleccion: string | null; cambiar: (clave: string) => void })

function Flecha({ abierto }: { abierto: boolean }) {
  return <span className="tab-flecha" data-abierto={abierto ? "si" : "no"} aria-hidden="true" />
}

export function textoBoton(n: number, dibujados: string[] | null, seleccion: string[]): string {
  return dibujados !== null && !mismaSeleccion(dibujados, seleccion) ? `Actualizar gráficas (${n})` : `Ver gráficas (${n})`
}

export function Panel(props: Props) {
  const { titulo, subtitulo, ambitos, soloTemas = false, abierto, cerrar } = props
  const id = useId()
  const [busqueda, setBusqueda] = useState("")
  // `null` mientras el usuario no ha abierto ni cerrado ningún ámbito: entonces se ven abiertos los que tienen lo
  // elegido. Al primer clic, ese estado inicial se vuelve explícito y cada ámbito se abre o se cierra libremente
  // (todos pueden quedar cerrados).
  const [ambitosAbiertos, setAmbitosAbiertos] = useState<Set<string> | null>(null)
  const [temasCerrados, setTemasCerrados] = useState<Set<string>>(() => new Set())
  const buscador = useRef<HTMLInputElement>(null)
  const buscando = busqueda.trim() !== ""
  const visibles = useMemo(() => filtrarPanel(ambitos, busqueda), [ambitos, busqueda])
  const elegidos = props.tipo === "varios" ? new Set(props.seleccion) : new Set(props.seleccion ? [props.seleccion] : [])

  // Al abrir el cajón (teléfono), el foco va al buscador; Escape lo cierra.
  useEffect(() => {
    if (!abierto) return
    buscador.current?.focus()
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && cerrar()
    window.addEventListener("keydown", tecla)
    return () => window.removeEventListener("keydown", tecla)
  }, [abierto, cerrar])

  const alternar = (conjunto: Set<string>, clave: string) => {
    const nuevo = new Set(conjunto)
    if (nuevo.has(clave)) nuevo.delete(clave)
    else nuevo.add(clave)
    return nuevo
  }
  // Un ámbito se ve abierto si se buscó algo, si el panel es de un solo ámbito, si el usuario lo dejó abierto o,
  // antes del primer clic, si tiene lo elegido (para que se vea qué está marcado).
  const conElegidos = (a: AmbitoPanel) => a.temas.some((t) => t.indicadores.some((i) => elegidos.has(i.clave)))
  const ambitoAbierto = (a: AmbitoPanel) => soloTemas || buscando || (ambitosAbiertos ? ambitosAbiertos.has(a.clave) : conElegidos(a))
  const temaAbierto = (a: AmbitoPanel, tema: string) => buscando || !temasCerrados.has(`${a.clave}/${tema}`)

  const marcar = (clave: string) => {
    if (props.tipo === "uno") {
      props.cambiar(clave)
      return
    }
    props.cambiar(elegidos.has(clave) ? props.seleccion.filter((c) => c !== clave) : [...props.seleccion, clave])
  }

  const n = props.tipo === "varios" ? props.seleccion.length : 0
  const sobra = n - TOPE_GRAFICAS
  // «1 por tema» actúa sobre los ámbitos a la vista (abiertos o con coincidencias); si no hay ninguno, sobre todos.
  const alcance = visibles.filter((a) => ambitoAbierto(a))
  const listaPrincipal = (
    <div className="tab-panel-lista" tabIndex={-1}>
      {visibles.length === 0 && <p className="tab-sin-res">Ningún indicador coincide con «{busqueda.trim()}».</p>}
      {visibles.map((a) => {
        const abiertoA = ambitoAbierto(a)
        const nElegidos = a.temas.reduce((m, t) => m + t.indicadores.filter((i) => elegidos.has(i.clave)).length, 0)
        const idA = `${id}-a-${a.clave}`
        const temas = (
          <div id={idA}>
            {a.temas.map((t) => {
              const abiertoT = temaAbierto(a, t.clave)
              const idT = `${id}-t-${a.clave}-${t.clave}`
              return (
                <div key={t.clave} className="tab-tema">
                  <button
                    type="button"
                    className="tab-tema-t"
                    aria-expanded={abiertoT}
                    aria-controls={idT}
                    onClick={() => setTemasCerrados((s) => alternar(s, `${a.clave}/${t.clave}`))}
                  >
                    <span>{t.nombre}</span>
                    <span className="tab-cnt">{t.indicadores.length}</span>
                    <Flecha abierto={abiertoT} />
                  </button>
                  {abiertoT && (
                    <ul id={idT} className="tab-its" role="list">
                      {t.indicadores.map((i) => (
                        <li key={i.clave}>
                          <label className="tab-it">
                            <input
                              type={props.tipo === "uno" ? "radio" : "checkbox"}
                              name={props.tipo === "uno" ? `${id}-uno` : undefined}
                              checked={elegidos.has(i.clave)}
                              onChange={() => marcar(i.clave)}
                            />
                            <span>{i.nombre}</span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )
            })}
          </div>
        )
        if (soloTemas) return <div key={a.clave}>{temas}</div>
        return (
          <section key={a.clave} className="tab-acc" data-ambito={a.clave} aria-label={a.nombre}>
            <button
              type="button"
              className="tab-acc-t"
              aria-expanded={abiertoA}
              aria-controls={idA}
              onClick={() => setAmbitosAbiertos((s) => alternar(s ?? new Set(ambitos.filter(conElegidos).map((x) => x.clave)), a.clave))}
              disabled={buscando}
            >
              <span className="tab-acc-marca" aria-hidden="true" />
              <span>{a.nombre}</span>
              <span className="tab-cnt">{nElegidos > 0 ? `${nElegidos} elegido${nElegidos === 1 ? "" : "s"}` : ""}</span>
              <Flecha abierto={abiertoA} />
            </button>
            {abiertoA && temas}
          </section>
        )
      })}
    </div>
  )

  return (
    <>
      <aside className="tab-panel" data-abierto={abierto ? "si" : "no"} aria-label="Indicadores" id={`${id}-panel`}>
        <div className="tab-panel-cab">
          <div className="tab-panel-fila">
            <h3 className="tab-panel-tit">{titulo}</h3>
            <button type="button" className="tab-cerrar" onClick={cerrar} aria-label="Cerrar el panel de indicadores">
              ×
            </button>
          </div>
          <p className="tab-panel-sub">{subtitulo}</p>
          <div className="tab-buscar" role="search">
            <input
              ref={buscador}
              type="search"
              aria-label="Buscar indicador"
              placeholder="Buscar indicador"
              autoComplete="off"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape" && busqueda) {
                  e.stopPropagation()
                  setBusqueda("")
                }
              }}
            />
          </div>
          {props.tipo === "varios" && (
            <div className="tab-mini-btns">
              <button type="button" className="tab-btn-osc" onClick={() => props.cambiar([])}>
                Ninguno
              </button>
              <button type="button" className="tab-btn-osc" onClick={() => props.cambiar(unoPorTema(alcance.length ? alcance : visibles))}>
                1 por tema
              </button>
            </div>
          )}
        </div>
        {listaPrincipal}
        {props.tipo === "varios" && (
          <div className="tab-panel-pie">
            <p className="tab-tope" role="status">
              {sobra > 0 ? `Máximo ${TOPE_GRAFICAS} a la vez; quita ${sobra}.` : n === 0 ? "Elige al menos un indicador." : ""}
            </p>
            <button
              type="button"
              className="tab-primario"
              disabled={n === 0 || sobra > 0 || (props.dibujados !== null && mismaSeleccion(props.dibujados, props.seleccion))}
              onClick={() => {
                props.ver()
                cerrar()
              }}
            >
              {textoBoton(n, props.dibujados, props.seleccion)}
            </button>
          </div>
        )}
      </aside>
      {abierto && <div className="tab-velo" onClick={cerrar} aria-hidden="true" />}
    </>
  )
}

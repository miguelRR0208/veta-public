/**
 * Comparador de municipios (UI-05, RF-M1-05): de 2 a 4 territorios, o un municipio contra el estado.
 * Rediseño C-44: una matriz de indicadores por territorios con la primera columna fija (escritorio) y una
 * tarjeta por indicador con los territorios como filas (teléfono, 390 px, RT-17). Lo estatal se muestra
 * como dato estatal, nunca como municipal (Q10); cada cifra lleva su fuente y su fecha de corte (R11).
 * Dice «más alto» y «más bajo», nunca «mejor» o «peor»: el dato no trae su sentido en esta vista.
 */
import { useId, useMemo, useState, useSyncExternalStore } from "react"

import type { crearCliente } from "../api/cliente"
import "./comparador.css"
import { useBusqueda, useComparar, useIndicadores, type AmbitoMenu, type TerritorioEncontrado } from "./datos"
import { formatearFecha, formatearValor } from "./formato"
import { Icono } from "./Icono"
import {
  agruparPorAmbito,
  construirCsv,
  descargarCsv,
  etiquetaMarca,
  etiquetaPresentacion,
  extremosFila,
  LETRAS_TERRITORIO,
  MAX_TERRITORIOS,
  nombreArchivoCsv,
  origenDeFila,
  proporcionBarra,
  validarTerritorios,
  valorNumerico,
  type Comparacion,
  type FilaComparada,
  type ValorComparado,
} from "./comparar"

type Api = ReturnType<typeof crearCliente>

const NIVEL = (nivel: string) => (nivel === "entidad" ? "Entidad" : nivel === "municipio" ? "Municipio" : nivel)

const CONSULTA_TELEFONO = "(max-width: 767px)"

/** Cierto en el teléfono. Sin `matchMedia` (pruebas de unidad) se asume el escritorio. */
function useTelefono(): boolean {
  return useSyncExternalStore(
    (aviso) => {
      const m = window.matchMedia?.(CONSULTA_TELEFONO)
      m?.addEventListener("change", aviso)
      return () => m?.removeEventListener("change", aviso)
    },
    () => window.matchMedia?.(CONSULTA_TELEFONO).matches ?? false,
    () => false,
  )
}

/** Letra de identidad (A a D) de un territorio; el color es de apoyo, la letra siempre va escrita. */
function Letra({ indice }: { indice: number }) {
  const letra = LETRAS_TERRITORIO[indice] ?? "?"
  return (
    <span className="cmp-letra" data-id={indice} aria-hidden="true">
      {letra}
    </span>
  )
}

type Contexto = {
  comparacion: Comparacion
  /** Posición (0 a 3) de cada territorio, para su letra y su color. */
  posicion: (cvegeo: string) => number
}

function Insignia({ valor }: { valor: ValorComparado }) {
  return (
    <span className="cmp-insignia" data-presentacion={valor.presentacion}>
      {etiquetaPresentacion(valor.presentacion)}
    </span>
  )
}

/** Lo que va bajo la cifra de una celda: insignia, marcas, motivo y, si difieren, fuente y corte. */
function Detalle({ fila, valor }: { fila: FilaComparada; valor: ValorComparado }) {
  const origen = origenDeFila(fila)
  const marcas = valor.marcas ?? []
  const motivo = valor.motivo ?? fila.motivo
  const sinDato = valor.presentacion === "sin_dato"
  const fuente = valor.fuente ?? fila.fuente
  return (
    <div className="cmp-detalle">
      <Insignia valor={valor} />
      {marcas.length > 0 && <p>Marcas: {marcas.map(etiquetaMarca).join(", ")}</p>}
      {motivo && motivo !== etiquetaPresentacion(valor.presentacion) && <p>{motivo}</p>}
      {!sinDato && !origen.fuenteComun && fuente && <p>Fuente: {fuente}</p>}
      {!sinDato && !origen.corteComun && valor.fecha_corte && <p>Corte: {formatearFecha(valor.fecha_corte)}</p>}
    </div>
  )
}

/** La cifra grande, la barra proporcional al máximo de la fila y la marca de «más alto» o «más bajo». */
function Cifra({
  fila,
  valor,
  extremo,
  indice,
}: {
  fila: FilaComparada
  valor: ValorComparado
  extremo: "alto" | "bajo" | null
  indice: number
}) {
  const sinDato = valor.presentacion === "sin_dato" || valorNumerico(valor) === null
  return (
    <div className="cmp-cifra">
      <p className="cmp-valor" data-vacio={sinDato || undefined}>
        {sinDato ? "Sin dato" : formatearValor(valor.valor, fila.unidad ?? "promedio")}
      </p>
      <span className="cmp-barra" aria-hidden="true">
        <span data-id={indice} style={{ width: `${sinDato ? 0 : proporcionBarra(fila, valor)}%` }} />
      </span>
      {extremo && (
        <span className="cmp-extremo" data-extremo={extremo}>
          {extremo === "alto" ? "Más alto" : "Más bajo"}
        </span>
      )}
    </div>
  )
}

function Origen({ fila }: { fila: FilaComparada }) {
  const origen = origenDeFila(fila)
  return (
    <>
      {origen.fuente && origen.fuenteComun && (
        <p className="cmp-origen">
          Fuente: {origen.fuente}
          {origen.corte && origen.corteComun ? `, corte ${formatearFecha(origen.corte)}` : ""}
        </p>
      )}
      {!origen.fuente && origen.fuenteComun && origen.corte && origen.corteComun && (
        <p className="cmp-origen">Corte {formatearFecha(origen.corte)}</p>
      )}
      {!origen.fuenteComun && <p className="cmp-origen">La fuente cambia por territorio: se indica en cada celda.</p>}
      {fila.es_estatal && <p className="cmp-origen">Es el dato de Zacatecas, igual para todos</p>}
    </>
  )
}

function valorDe(fila: FilaComparada, cvegeo: string): ValorComparado | undefined {
  return fila.valores.find((v) => v.territorio === cvegeo)
}

type Grupos = ReturnType<typeof agruparPorAmbito>

/** Grupos desplegables: cuáles están abiertos y cómo abrir o cerrar uno. */
type Despliegue = { abierto: (ambito: string) => boolean; alternar: (ambito: string) => void }

const idGrupo = (prefijo: string, ambito: string) => `${prefijo}-${ambito.normalize("NFD").replace(/[^A-Za-z0-9]+/g, "-").toLowerCase()}`

/** Botón de un grupo: flecha que gira, el ámbito y cuántos indicadores trae. */
function CabezaGrupo({ ambito, n, abierto, controla, alternar }: { ambito: string; n: number; abierto: boolean; controla: string; alternar: () => void }) {
  return (
    <button type="button" className="cmp-grupo-boton" aria-expanded={abierto} aria-controls={controla} onClick={alternar}>
      <svg className="cmp-grupo-flecha" aria-hidden="true" focusable="false" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
        <path d="M9 6l6 6-6 6" />
      </svg>
      <span className="cmp-grupo-nombre">{ambito}</span>
      <span className="cmp-grupo-n">
        {n} {n === 1 ? "indicador" : "indicadores"}
      </span>
    </button>
  )
}

function Matriz({ contexto, grupos, despliegue }: { contexto: Contexto; grupos: Grupos; despliegue: Despliegue }) {
  const { comparacion, posicion } = contexto
  const columnas = comparacion.territorios.length
  return (
    <div className="cmp-caja" role="region" tabIndex={0} aria-label="Matriz de comparación: indicadores por territorio">
      <table className="cmp-tabla">
        <caption className="sr-only">Indicadores por territorio, con su periodo, fuente y fecha de corte</caption>
        <thead>
          <tr>
            <th scope="col" className="cmp-esquina">
              Indicador
            </th>
            {comparacion.territorios.map((t) => (
              <th key={t.cvegeo} scope="col" className="cmp-territorio">
                <Letra indice={posicion(t.cvegeo)} />
                <span className="sr-only">{LETRAS_TERRITORIO[posicion(t.cvegeo)]}: </span>{" "}
                <span>{t.nombre}</span>{" "}
                <small>{NIVEL(t.nivel)}</small>
              </th>
            ))}
          </tr>
        </thead>
        {grupos.flatMap((grupo) => {
          const abierto = despliegue.abierto(grupo.ambito)
          const id = idGrupo("cmp-m", grupo.ambito)
          return [
          <tbody key={`${grupo.ambito}-cabeza`}>
            <tr className="cmp-grupo">
              <th scope="colgroup" colSpan={columnas + 1}>
                <CabezaGrupo ambito={grupo.ambito} n={grupo.filas.length} abierto={abierto} controla={id} alternar={() => despliegue.alternar(grupo.ambito)} />
              </th>
            </tr>
          </tbody>,
          <tbody key={grupo.ambito} id={id} hidden={!abierto}>
            {abierto && grupo.filas.map((fila) => {
              const { altos, bajos } = extremosFila(fila)
              return (
                <tr key={fila.indicador}>
                  <th scope="row" className="cmp-indicador">
                    <span className="cmp-nombre">{fila.nombre}</span>{" "}
                    {fila.periodo && <span className="cmp-periodo">Periodo {fila.periodo}</span>}
                    <Origen fila={fila} />
                  </th>
                  {comparacion.territorios.map((t) => {
                    const valor = valorDe(fila, t.cvegeo)
                    if (!valor) return <td key={t.cvegeo} />
                    return (
                      <td key={t.cvegeo}>
                        <Cifra
                          fila={fila}
                          valor={valor}
                          indice={posicion(t.cvegeo)}
                          extremo={altos.includes(t.cvegeo) ? "alto" : bajos.includes(t.cvegeo) ? "bajo" : null}
                        />
                        <Detalle fila={fila} valor={valor} />
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>,
          ]
        })}
      </table>
    </div>
  )
}

/** Teléfono: una tarjeta por indicador, con los territorios como filas (sin desplazamiento a lo ancho). */
function Tarjetas({ contexto, grupos, despliegue }: { contexto: Contexto; grupos: Grupos; despliegue: Despliegue }) {
  const { comparacion, posicion } = contexto
  return (
    <div className="cmp-tarjetas">
      {grupos.map((grupo) => {
        const abierto = despliegue.abierto(grupo.ambito)
        const id = idGrupo("cmp-t", grupo.ambito)
        return (
        <section key={grupo.ambito} aria-label={grupo.ambito}>
          <h3 className="cmp-grupo-titulo">
            <CabezaGrupo ambito={grupo.ambito} n={grupo.filas.length} abierto={abierto} controla={id} alternar={() => despliegue.alternar(grupo.ambito)} />
          </h3>
          <div id={id} hidden={!abierto}>
          {abierto && grupo.filas.map((fila) => {
            const { altos, bajos } = extremosFila(fila)
            return (
              <article key={fila.indicador} className="cmp-tarjeta" aria-label={fila.nombre}>
                <header>
                  <h4>{fila.nombre}</h4>
                  {fila.periodo && <p className="cmp-periodo">Periodo {fila.periodo}</p>}
                  <Origen fila={fila} />
                </header>
                <ul>
                  {comparacion.territorios.map((t) => {
                    const valor = valorDe(fila, t.cvegeo)
                    if (!valor) return null
                    return (
                      <li key={t.cvegeo}>
                        <p className="cmp-quien">
                          <Letra indice={posicion(t.cvegeo)} />
                          <span className="sr-only">{LETRAS_TERRITORIO[posicion(t.cvegeo)]}: </span>{" "}
                          {t.nombre}
                        </p>
                        <Cifra
                          fila={fila}
                          valor={valor}
                          indice={posicion(t.cvegeo)}
                          extremo={altos.includes(t.cvegeo) ? "alto" : bajos.includes(t.cvegeo) ? "bajo" : null}
                        />
                        <Detalle fila={fila} valor={valor} />
                      </li>
                    )
                  })}
                </ul>
              </article>
            )
          })}
          </div>
        </section>
        )
      })}
    </div>
  )
}

/** Esquema del estado vacío: cómo se verá la matriz (decorativo; la frase de arriba lo dice con palabras). */
function Esquema() {
  return (
    <div className="cmp-esquema" aria-hidden="true">
      <div className="cmp-esquema-cabeza">
        <span />
        {[0, 1, 2].map((i) => (
          <span key={i}>
            <Letra indice={i} />
          </span>
        ))}
      </div>
      {[
        [80, 45, 62],
        [30, 72, 51],
      ].map((barras, f) => (
        <div key={f} className="cmp-esquema-fila">
          <span className="cmp-esquema-rotulo" />
          {barras.map((ancho, i) => (
            <span key={i} className="cmp-esquema-celda">
              <i />
              <b data-id={i} style={{ width: `${ancho}%` }} />
            </span>
          ))}
        </div>
      ))}
    </div>
  )
}

function SelectorIndicadores({
  ambitos,
  elegidas,
  total,
  alternar,
  fijar,
}: {
  ambitos: ReturnType<typeof useIndicadores>
  elegidas: string[]
  total: number
  alternar: (clave: string) => void
  fijar: (claves: string[], activar: boolean) => void
}) {
  const [abierto, setAbierto] = useState(false)
  const [filtro, setFiltro] = useState("")
  const idPanel = useId()
  const buscado = filtro.trim().toLowerCase()
  const grupos = useMemo(() => {
    if (ambitos.estado !== "listo") return []
    return ambitos.datos
      .map((a: AmbitoMenu) => ({
        clave: a.clave,
        nombre: a.nombre,
        indicadores: a.temas
          .flatMap((t) => t.indicadores)
          .filter((i) => buscado === "" || i.nombre.toLowerCase().includes(buscado)),
      }))
      .filter((a) => a.indicadores.length > 0)
  }, [ambitos, buscado])

  return (
    <div className="cmp-selector">
      <button
        type="button"
        className="cmp-boton"
        aria-expanded={abierto}
        aria-controls={idPanel}
        onClick={() => setAbierto(!abierto)}
      >
        <span>Indicadores</span>
        <span className="cmp-conteo">
          {elegidas.length} de {total}
        </span>
        <Icono nombre="abajo" tamano={16} />
      </button>
      {abierto && (
        <div id={idPanel} className="cmp-panel" role="group" aria-label="Elegir indicadores">
          {ambitos.estado === "error" && <p className="aviso aviso-critico">No se pudieron leer los indicadores.</p>}
          {ambitos.estado === "cargando" && <p className="cmp-nota">Cargando indicadores…</p>}
          {ambitos.estado === "listo" && (
            <>
              <div className="cmp-buscar-indicador">
                <Icono nombre="buscar" />
                <input
                  type="search"
                  aria-label="Buscar un indicador"
                  placeholder="Buscar un indicador…"
                  autoComplete="off"
                  value={filtro}
                  onChange={(e) => setFiltro(e.target.value)}
                />
              </div>
              {grupos.length === 0 && <p className="cmp-nota">Ningún indicador coincide.</p>}
              {grupos.map((a) => {
                const claves = a.indicadores.map((i) => i.clave)
                return (
                  <fieldset key={a.clave}>
                    <legend>
                      <span>{a.nombre}</span>
                      <span className="cmp-todos">
                        <button type="button" aria-label={`Todos los de ${a.nombre}`} onClick={() => fijar(claves, true)}>
                          Todos
                        </button>
                        <button type="button" aria-label={`Ninguno de ${a.nombre}`} onClick={() => fijar(claves, false)}>
                          Ninguno
                        </button>
                      </span>
                    </legend>
                    {a.indicadores.map((i) => (
                      <label key={i.clave} className="cmp-opcion" title={i.definicion}>
                        <input type="checkbox" checked={elegidas.includes(i.clave)} onChange={() => alternar(i.clave)} />
                        <span>{i.nombre}</span>
                        {!i.con_datos && <small>sin datos</small>}
                      </label>
                    ))}
                  </fieldset>
                )
              })}
            </>
          )}
        </div>
      )}
    </div>
  )
}

export function Comparador({ api }: { api: Api }) {
  const [elegidos, setElegidos] = useState<TerritorioEncontrado[]>([])
  const [texto, setTexto] = useState("")
  const [buscando, setBuscando] = useState(false)
  const resultados = useBusqueda(api, buscando ? texto : "")
  const ambitos = useIndicadores(api, null)
  const [indicadores, setIndicadores] = useState<string[] | null>(null)
  const [ambitoElegido, setAmbitoElegido] = useState<string | null>(null)
  const [abiertos, setAbiertos] = useState<Set<string> | null>(null)
  const telefono = useTelefono()

  const claves = elegidos.map((t) => t.cvegeo)
  const errorTerritorios = validarTerritorios(claves)
  const lectura = useComparar(api, errorTerritorios === null ? claves : [], indicadores)
  const comparacion = lectura?.estado === "listo" ? lectura.datos : null

  const todasLasClaves = useMemo(
    () =>
      ambitos.estado === "listo"
        ? ambitos.datos.flatMap((a) => a.temas.flatMap((t) => t.indicadores.map((i) => i.clave)))
        : [],
    [ambitos],
  )
  const ambitoDe = useMemo(
    () =>
      new Map(
        ambitos.estado === "listo"
          ? ambitos.datos.flatMap((a) => a.temas.flatMap((t) => t.indicadores.map((i) => [i.clave, a.nombre] as const)))
          : [],
      ),
    [ambitos],
  )
  const elegidas = indicadores ?? todasLasClaves

  const agregar = (t: TerritorioEncontrado) => {
    if (elegidos.length >= MAX_TERRITORIOS) return
    if (elegidos.some((e) => e.cvegeo === t.cvegeo)) return
    // La búsqueda queda abierta para agregar otro territorio sin volver a escribir.
    setElegidos([...elegidos, t])
  }

  const alternarIndicador = (clave: string) => {
    const base = indicadores ?? todasLasClaves
    setIndicadores(base.includes(clave) ? base.filter((c) => c !== clave) : [...base, clave])
  }
  const fijarIndicadores = (lista: string[], activar: boolean) => {
    const base = indicadores ?? todasLasClaves
    const resto = base.filter((c) => !lista.includes(c))
    setIndicadores(activar ? [...resto, ...lista] : resto)
  }

  const contexto: Contexto | null = comparacion
    ? { comparacion, posicion: (cvegeo) => Math.max(0, claves.indexOf(cvegeo)) }
    : null
  const grupos = comparacion ? agruparPorAmbito(comparacion.filas, ambitoDe) : []
  const lleno = elegidos.length >= MAX_TERRITORIOS

  // Ámbito a la vista (null = todos) y grupos desplegados. De entrada solo se abre el primero, para no soltar
  // todo de un tirón; al elegir un ámbito, ese se abre.
  const ambitoActivo = ambitoElegido !== null && grupos.some((g) => g.ambito === ambitoElegido) ? ambitoElegido : null
  const visibles = ambitoActivo === null ? grupos : grupos.filter((g) => g.ambito === ambitoActivo)
  const primero = grupos[0]?.ambito ?? null
  const abierto = (ambito: string) => (abiertos === null ? ambito === primero || ambito === ambitoActivo : abiertos.has(ambito))
  const despliegue: Despliegue = {
    abierto,
    alternar: (ambito) => {
      const base = new Set(grupos.filter((g) => abierto(g.ambito)).map((g) => g.ambito))
      if (base.has(ambito)) base.delete(ambito)
      else base.add(ambito)
      setAbiertos(base)
    },
  }
  const elegirAmbito = (ambito: string | null) => {
    setAmbitoElegido(ambito)
    if (ambito !== null) setAbiertos(new Set([...grupos.filter((g) => abierto(g.ambito)).map((g) => g.ambito), ambito]))
  }
  const todosAbiertos = visibles.every((g) => abierto(g.ambito))

  return (
    <div className="cmp">
      <section className="cmp-cabeza" aria-label="Elegir territorios">
        <ul className="cmp-elegidos" aria-label="Territorios elegidos">
          {elegidos.map((t, i) => (
            <li key={t.cvegeo} className="cmp-chip" data-id={i}>
              <Letra indice={i} />
              <span className="cmp-chip-texto">
                <span className="sr-only">{LETRAS_TERRITORIO[i]}: </span>{" "}
                <strong>{t.nombre}</strong>{" "}
                <small>{NIVEL(t.nivel)}</small>
              </span>
              <button
                type="button"
                aria-label={`Quitar ${t.nombre}`}
                onClick={() => setElegidos(elegidos.filter((e) => e.cvegeo !== t.cvegeo))}
              >
                <Icono nombre="cerrar" tamano={16} />
              </button>
            </li>
          ))}
          <li className="cmp-agregar">
            <Icono nombre="buscar" />
            <input
              id="comp-buscar"
              type="search"
              autoComplete="off"
              aria-label="Buscar un territorio"
              placeholder={lleno ? "Máximo 4 territorios" : "+ Agregar territorio"}
              value={texto}
              disabled={lleno}
              onChange={(e) => {
                setTexto(e.target.value)
                setBuscando(true)
              }}
              onKeyDown={(e) => e.key === "Escape" && setBuscando(false)}
            />
          </li>
        </ul>
        {buscando && texto.trim() !== "" && !lleno && (
          <ul className="cmp-resultados">
            {resultados.length === 0 && <li className="cmp-nota">Sin coincidencias.</li>}
            {resultados.map((t) => (
              <li key={t.cvegeo}>
                <button type="button" onClick={() => agregar(t)} disabled={elegidos.some((e) => e.cvegeo === t.cvegeo)}>
                  {t.nombre} <small>({NIVEL(t.nivel)})</small>
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="cmp-regla" role="status">
          {errorTerritorios ? `${errorTerritorios}. ` : ""}De 2 a 4 municipios, o un municipio contra el estado.
        </p>
      </section>

      <div className="cmp-barra-herramientas">
        <SelectorIndicadores
          ambitos={ambitos}
          elegidas={elegidas}
          total={todasLasClaves.length}
          alternar={alternarIndicador}
          fijar={fijarIndicadores}
        />
        <button
          type="button"
          className="cmp-exportar"
          disabled={!comparacion}
          onClick={() => comparacion && descargarCsv(nombreArchivoCsv(), construirCsv(comparacion))}
        >
          Exportar a CSV
        </button>
      </div>

      {errorTerritorios !== null && elegidos.length < 2 && (
        <section className="cmp-vacio" aria-label="Cómo funciona el comparador">
          <h2>Compara territorios lado a lado</h2>
          <p>Pon 2 a 4 municipios lado a lado y ve en qué se parecen y en qué no.</p>
          <Esquema />
        </section>
      )}

      {lectura?.estado === "error" && (
        <p className="aviso aviso-critico" role="alert">
          No se pudo leer la comparación.
        </p>
      )}
      {lectura?.estado === "cargando" && (
        <p className="cmp-nota" role="status">
          Comparando…
        </p>
      )}
      {contexto && (
        <section className="cmp-resultado" aria-label="Comparación">
          <h2>¿En qué se parecen y en qué no?</h2>
          {grupos.length > 1 && (
            <div className="cmp-ambitos-barra">
              <div className="cmp-ambitos" role="group" aria-label="Ámbito">
                <span className="cmp-ambitos-etiqueta" aria-hidden="true">
                  Ámbito
                </span>
                <button type="button" aria-pressed={ambitoActivo === null} onClick={() => elegirAmbito(null)}>
                  Todos <span className="cmp-ambitos-n">({comparacion?.filas.length ?? 0})</span>
                </button>
                {grupos.map((g) => (
                  <button key={g.ambito} type="button" aria-pressed={ambitoActivo === g.ambito} onClick={() => elegirAmbito(g.ambito)}>
                    {g.ambito} <span className="cmp-ambitos-n">({g.filas.length})</span>
                  </button>
                ))}
              </div>
              {visibles.length > 1 && (
                <button
                  type="button"
                  className="cmp-desplegar"
                  onClick={() => setAbiertos(todosAbiertos ? new Set() : new Set(grupos.map((g) => g.ambito)))}
                >
                  {todosAbiertos ? "Plegar todos" : "Desplegar todos"}
                </button>
              )}
            </div>
          )}
          {grupos.length === 0 ? (
            <p className="cmp-nota">Sin indicadores para comparar.</p>
          ) : telefono ? (
            <Tarjetas contexto={contexto} grupos={visibles} despliegue={despliegue} />
          ) : (
            <Matriz contexto={contexto} grupos={visibles} despliegue={despliegue} />
          )}
        </section>
      )}
    </div>
  )
}
